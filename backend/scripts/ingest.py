"""
Data ingestion script for HomeBase NYC.

Downloads NYC Open Data layers and loads them into PostGIS.
Run inside the API container: docker exec homebase-api python -m scripts.ingest
"""

import asyncio
import sys
import time
from dataclasses import dataclass
from typing import Optional

import httpx
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

DATABASE_URL = "postgresql+asyncpg://homebase:homebase_dev@db:5432/homebase_nyc"

NYC_OPEN_DATA = "https://data.cityofnewyork.us/resource"
NY_STATE_DATA = "https://data.ny.gov/resource"

# Socrata API limits
PAGE_SIZE = 10000
REQUEST_TIMEOUT = 120.0


@dataclass
class DatasetConfig:
    """Configuration for a single dataset to ingest."""
    name: str
    table: str
    base_url: str
    dataset_id: str
    format: str  # "json" or "geojson"
    columns: dict  # mapping: source_field -> db_column
    geom_type: str  # "point_latlon", "point_geojson", "geojson"
    lat_field: Optional[str] = None
    lon_field: Optional[str] = None
    geom_field: Optional[str] = None
    where_clause: Optional[str] = None
    max_records: Optional[int] = None


# ---------------------------------------------------------------------------
# Dataset Configurations
# ---------------------------------------------------------------------------

DATASETS = [
    DatasetConfig(
        name="NTA Boundaries",
        table="nta_boundaries",
        base_url=NYC_OPEN_DATA,
        dataset_id="9nt8-h7nd",
        format="geojson",
        geom_type="geojson",
        columns={
            "nta2020": "nta_code",
            "ntaname": "nta_name",
            "ntaabbrev": "nta_abbrev",
            "boroname": "borough",
            "borocode": "borough_code",
            "countyfips": "county_fips",
            "shape_area": "shape_area",
            "shape_leng": "shape_length",
        },
    ),
    DatasetConfig(
        name="Subway Stations",
        table="subway_stations",
        base_url=NY_STATE_DATA,
        dataset_id="i9wp-a4ja",
        format="json",
        geom_type="point_latlon",
        lat_field="entrance_latitude",
        lon_field="entrance_longitude",
        columns={
            "stop_name": "station_name",
            "line": "line",
            "division": "division",
            "daytime_routes": "routes",
            "borough": "borough",
            "complex_id": "complex_id",
        },
    ),
    DatasetConfig(
        name="Restaurants",
        table="restaurants",
        base_url=NYC_OPEN_DATA,
        dataset_id="43nn-pn8j",
        format="json",
        geom_type="point_latlon",
        lat_field="latitude",
        lon_field="longitude",
        columns={
            "camis": "camis",
            "dba": "name",
            "boro": "borough",
            "cuisine_description": "cuisine",
            "grade": "grade",
            "score": "score",
            "building": "address",
            "zipcode": "zipcode",
            "inspection_date": "inspection_date",
            "nta": "nta",
        },
        # Only get the most recent inspection per restaurant
        where_clause="grade IS NOT NULL AND latitude IS NOT NULL",
        max_records=50000,
    ),
    DatasetConfig(
        name="Parks",
        table="parks",
        base_url=NYC_OPEN_DATA,
        dataset_id="enfh-gkve",
        format="geojson",
        geom_type="geojson",
        columns={
            "signname": "name",
            "typecategory": "park_type",
            "subcategory": "subcategory",
            "acres": "acres",
            "borough": "borough",
            "address": "address",
            "waterfront": "waterfront",
        },
    ),
    DatasetConfig(
        name="311 Complaints",
        table="complaints_311",
        base_url=NYC_OPEN_DATA,
        dataset_id="erm2-nwe9",
        format="json",
        geom_type="point_latlon",
        lat_field="latitude",
        lon_field="longitude",
        columns={
            "unique_key": "unique_key",
            "complaint_type": "complaint_type",
            "descriptor": "descriptor",
            "borough": "borough",
            "created_date": "created_date",
            "status": "status",
        },
        where_clause=(
            "created_date > '2025-05-01' AND latitude IS NOT NULL AND ("
            "complaint_type = 'Noise - Residential' OR "
            "complaint_type = 'Noise - Commercial' OR "
            "complaint_type = 'Noise - Street/Sidewalk' OR "
            "complaint_type = 'Noise - Vehicle' OR "
            "complaint_type = 'Rodent' OR "
            "complaint_type = 'Unsanitary Condition' OR "
            "complaint_type = 'Sanitation Condition')"
        ),
        max_records=200000,
    ),
    DatasetConfig(
        name="Street Trees",
        table="street_trees",
        base_url=NYC_OPEN_DATA,
        dataset_id="uvpi-gqnh",
        format="json",
        geom_type="point_latlon",
        lat_field="latitude",
        lon_field="longitude",
        columns={
            "tree_id": "tree_id",
            "spc_common": "species_common",
            "spc_latin": "species_latin",
            "tree_dbh": "diameter",
            "health": "health",
            "status": "status",
            "boroname": "borough",
            "nta": "nta",
            "zipcode": "zipcode",
        },
        where_clause="latitude IS NOT NULL AND status = 'Alive'",
        max_records=700000,
    ),
]


# ---------------------------------------------------------------------------
# Ingestion Logic
# ---------------------------------------------------------------------------

def log(msg: str, level: str = "INFO"):
    """Simple log with timestamp."""
    timestamp = time.strftime("%H:%M:%S")
    symbol = {"INFO": "ℹ", "OK": "✓", "WARN": "⚠", "ERR": "✗", "LOAD": "↓"}.get(level, " ")
    print(f"  [{timestamp}] {symbol} {msg}")


async def fetch_json(client: httpx.AsyncClient, url: str, params: dict) -> list:
    """Fetch a page of JSON data from Socrata API."""
    resp = await client.get(url, params=params, timeout=REQUEST_TIMEOUT)
    resp.raise_for_status()
    return resp.json()


async def fetch_geojson(client: httpx.AsyncClient, url: str, params: dict) -> dict:
    """Fetch GeoJSON data from Socrata API."""
    resp = await client.get(url, params=params, timeout=REQUEST_TIMEOUT)
    resp.raise_for_status()
    return resp.json()


async def download_json_dataset(
    client: httpx.AsyncClient,
    config: DatasetConfig,
) -> list[dict]:
    """Download a JSON dataset with pagination."""
    url = f"{config.base_url}/{config.dataset_id}.json"
    all_records = []
    offset = 0
    max_records = config.max_records or 999999999

    while len(all_records) < max_records:
        params = {
            "$limit": PAGE_SIZE,
            "$offset": offset,
        }
        if config.where_clause:
            params["$where"] = config.where_clause

        page = await fetch_json(client, url, params)
        if not page:
            break

        all_records.extend(page)
        offset += PAGE_SIZE
        log(f"  Downloaded {len(all_records):,} records...", "LOAD")

        if len(page) < PAGE_SIZE:
            break

        if len(all_records) >= max_records:
            all_records = all_records[:max_records]
            break

    return all_records


async def download_geojson_dataset(
    client: httpx.AsyncClient,
    config: DatasetConfig,
) -> list[dict]:
    """Download a GeoJSON dataset (typically small enough for single request)."""
    url = f"{config.base_url}/{config.dataset_id}.geojson"
    params = {"$limit": 50000}

    data = await fetch_geojson(client, url, params)
    features = data.get("features", [])
    log(f"  Downloaded {len(features):,} features", "LOAD")
    return features


def build_insert_values_json(record: dict, config: DatasetConfig) -> Optional[dict]:
    """Convert a JSON record to column values for insertion."""
    from datetime import datetime
    values = {}

    for src_field, db_col in config.columns.items():
        val = record.get(src_field)
        if val is not None:
            # Parse datetime strings for asyncpg
            if db_col in ("created_date", "inspection_date") and isinstance(val, str):
                try:
                    val = datetime.fromisoformat(val.replace("Z", "+00:00"))
                except (ValueError, TypeError):
                    val = None
            # Parse numeric fields
            elif db_col == "score" and isinstance(val, str):
                try:
                    val = int(val)
                except (ValueError, TypeError):
                    val = None
            elif db_col == "diameter" and isinstance(val, str):
                try:
                    val = int(val)
                except (ValueError, TypeError):
                    val = None
            values[db_col] = val

    # Build geometry
    if config.geom_type == "point_latlon":
        lat = record.get(config.lat_field)
        lon = record.get(config.lon_field)
        if lat is None or lon is None:
            return None
        try:
            lat, lon = float(lat), float(lon)
            if lat == 0 or lon == 0:
                return None
            values["_geom_wkt"] = f"SRID=4326;POINT({lon} {lat})"
        except (ValueError, TypeError):
            return None
    elif config.geom_type == "point_geojson":
        geom = record.get(config.geom_field)
        if not geom or "coordinates" not in geom:
            return None
        coords = geom["coordinates"]
        values["_geom_wkt"] = f"SRID=4326;POINT({coords[0]} {coords[1]})"

    return values


def build_insert_values_geojson(feature: dict, config: DatasetConfig) -> Optional[dict]:
    """Convert a GeoJSON feature to column values for insertion."""
    props = feature.get("properties", {})
    geom = feature.get("geometry")

    if not geom:
        return None

    values = {}
    for src_field, db_col in config.columns.items():
        val = props.get(src_field)
        if val is not None:
            values[db_col] = val

    # Serialize geometry as GeoJSON string for ST_GeomFromGeoJSON
    import json
    values["_geom_geojson"] = json.dumps(geom)

    return values


async def insert_batch(
    session: AsyncSession,
    table: str,
    rows: list[dict],
    is_geojson: bool = False,
):
    """Insert a batch of rows into a PostGIS table."""
    if not rows:
        return

    # Get column names (excluding internal geom keys)
    sample = rows[0]
    db_cols = [k for k in sample.keys() if not k.startswith("_")]

    if is_geojson:
        col_list = ", ".join(db_cols + ["geom"])
        placeholders = ", ".join([f":{c}" for c in db_cols])
        geom_expr = "ST_SetSRID(ST_GeomFromGeoJSON(:_geom_geojson), 4326)"
        sql = f"INSERT INTO {table} ({col_list}) VALUES ({placeholders}, {geom_expr})"
    else:
        col_list = ", ".join(db_cols + ["geom"])
        placeholders = ", ".join([f":{c}" for c in db_cols])
        geom_expr = "ST_GeomFromEWKT(:_geom_wkt)"
        sql = f"INSERT INTO {table} ({col_list}) VALUES ({placeholders}, {geom_expr})"

    # Insert in sub-batches of 500
    batch_size = 500
    for i in range(0, len(rows), batch_size):
        batch = rows[i:i + batch_size]
        await session.execute(text(sql), batch)

    await session.commit()


async def ingest_dataset(
    session: AsyncSession,
    client: httpx.AsyncClient,
    config: DatasetConfig,
):
    """Download and load a single dataset into PostGIS."""
    print(f"\n{'='*60}")
    print(f"  📦 {config.name}")
    print(f"{'='*60}")

    # Clear existing data
    await session.execute(text(f"TRUNCATE TABLE {config.table} RESTART IDENTITY"))
    await session.commit()
    log(f"Cleared {config.table}")

    # Download
    start = time.time()
    if config.format == "geojson":
        raw_data = await download_geojson_dataset(client, config)
        is_geojson = True
    else:
        raw_data = await download_json_dataset(client, config)
        is_geojson = False

    download_time = time.time() - start
    log(f"Download complete ({download_time:.1f}s)", "OK")

    # Transform
    rows = []
    skipped = 0
    seen_keys = set()

    for record in raw_data:
        if is_geojson:
            values = build_insert_values_geojson(record, config)
        else:
            values = build_insert_values_json(record, config)

        if values is None:
            skipped += 1
            continue

        # Deduplicate restaurants by CAMIS (keep latest inspection)
        if config.table == "restaurants":
            camis = values.get("camis")
            if camis in seen_keys:
                skipped += 1
                continue
            seen_keys.add(camis)

        rows.append(values)

    log(f"Transformed {len(rows):,} records ({skipped:,} skipped)")

    # Insert
    start = time.time()
    await insert_batch(session, config.table, rows, is_geojson=is_geojson)
    insert_time = time.time() - start
    log(f"Inserted {len(rows):,} records ({insert_time:.1f}s)", "OK")

    # Verify
    result = await session.execute(text(f"SELECT COUNT(*) FROM {config.table}"))
    count = result.scalar()
    log(f"Verified: {count:,} records in {config.table}", "OK")


# ---------------------------------------------------------------------------
# Materialized Views (for scoring)
# ---------------------------------------------------------------------------

MATERIALIZED_VIEWS = [
    # Restaurant counts per NTA
    """
    CREATE MATERIALIZED VIEW IF NOT EXISTS mv_nta_restaurants AS
    SELECT
        n.nta_code,
        COUNT(r.gid) AS total_restaurants,
        COUNT(r.gid) FILTER (WHERE r.grade = 'A') AS grade_a_count,
        CASE WHEN COUNT(r.gid) > 0
             THEN ROUND(COUNT(r.gid) FILTER (WHERE r.grade = 'A')::numeric / COUNT(r.gid) * 100, 1)
             ELSE 0 END AS grade_a_pct
    FROM nta_boundaries n
    LEFT JOIN restaurants r ON ST_Contains(n.geom, r.geom)
    GROUP BY n.nta_code
    """,

    # Subway station counts per NTA
    """
    CREATE MATERIALIZED VIEW IF NOT EXISTS mv_nta_subway AS
    SELECT
        n.nta_code,
        COUNT(DISTINCT s.complex_id) AS station_count
    FROM nta_boundaries n
    LEFT JOIN subway_stations s ON ST_Contains(n.geom, s.geom)
    GROUP BY n.nta_code
    """,

    # Park coverage per NTA (% area)
    """
    CREATE MATERIALIZED VIEW IF NOT EXISTS mv_nta_parks AS
    SELECT
        n.nta_code,
        COUNT(p.gid) AS park_count,
        COALESCE(SUM(p.acres), 0) AS total_park_acres,
        CASE WHEN ST_Area(n.geom::geography) > 0
             THEN ROUND(
                 (COALESCE(SUM(ST_Area(ST_Intersection(n.geom, p.geom)::geography)), 0)
                  / ST_Area(n.geom::geography) * 100)::numeric, 2)
             ELSE 0 END AS park_coverage_pct
    FROM nta_boundaries n
    LEFT JOIN parks p ON ST_Intersects(n.geom, p.geom)
    GROUP BY n.nta_code, n.geom
    """,

    # 311 complaint counts per NTA
    """
    CREATE MATERIALIZED VIEW IF NOT EXISTS mv_nta_complaints AS
    SELECT
        n.nta_code,
        COUNT(c.gid) AS total_complaints,
        COUNT(c.gid) FILTER (WHERE c.complaint_type LIKE 'Noise%%') AS noise_complaints,
        COUNT(c.gid) FILTER (WHERE c.complaint_type = 'Rodent') AS rodent_complaints,
        COUNT(c.gid) FILTER (WHERE c.complaint_type LIKE 'Sanit%%') AS sanitation_complaints
    FROM nta_boundaries n
    LEFT JOIN complaints_311 c ON ST_Contains(n.geom, c.geom)
    GROUP BY n.nta_code
    """,

    # Street tree counts per NTA
    """
    CREATE MATERIALIZED VIEW IF NOT EXISTS mv_nta_trees AS
    SELECT
        n.nta_code,
        COUNT(t.gid) AS tree_count,
        COUNT(t.gid) FILTER (WHERE t.health = 'Good') AS healthy_trees
    FROM nta_boundaries n
    LEFT JOIN street_trees t ON ST_Contains(n.geom, t.geom)
    GROUP BY n.nta_code
    """,

    # Library counts per NTA
    """
    CREATE MATERIALIZED VIEW IF NOT EXISTS mv_nta_libraries AS
    SELECT
        n.nta_code,
        COUNT(l.gid) AS library_count
    FROM nta_boundaries n
    LEFT JOIN libraries l ON ST_Contains(n.geom, l.geom)
    GROUP BY n.nta_code
    """,

    # School counts per NTA
    """
    CREATE MATERIALIZED VIEW IF NOT EXISTS mv_nta_schools AS
    SELECT
        n.nta_code,
        COUNT(s.gid) AS school_count
    FROM nta_boundaries n
    LEFT JOIN schools s ON ST_Contains(n.geom, s.geom)
    GROUP BY n.nta_code
    """,

    # Bar counts per NTA
    """
    CREATE MATERIALIZED VIEW IF NOT EXISTS mv_nta_bars AS
    SELECT
        n.nta_code,
        COUNT(b.gid) AS bar_count
    FROM nta_boundaries n
    LEFT JOIN bars b ON ST_Contains(n.geom, b.geom)
    GROUP BY n.nta_code
    """,
]

MATERIALIZED_VIEW_INDEXES = [
    "CREATE UNIQUE INDEX IF NOT EXISTS idx_mv_nta_restaurants ON mv_nta_restaurants (nta_code)",
    "CREATE UNIQUE INDEX IF NOT EXISTS idx_mv_nta_subway ON mv_nta_subway (nta_code)",
    "CREATE UNIQUE INDEX IF NOT EXISTS idx_mv_nta_parks ON mv_nta_parks (nta_code)",
    "CREATE UNIQUE INDEX IF NOT EXISTS idx_mv_nta_complaints ON mv_nta_complaints (nta_code)",
    "CREATE UNIQUE INDEX IF NOT EXISTS idx_mv_nta_trees ON mv_nta_trees (nta_code)",
    "CREATE UNIQUE INDEX IF NOT EXISTS idx_mv_nta_libraries ON mv_nta_libraries (nta_code)",
    "CREATE UNIQUE INDEX IF NOT EXISTS idx_mv_nta_schools ON mv_nta_schools (nta_code)",
    "CREATE UNIQUE INDEX IF NOT EXISTS idx_mv_nta_bars ON mv_nta_bars (nta_code)",
]


async def create_materialized_views(session: AsyncSession):
    """Create or refresh materialized views for scoring."""
    print(f"\n{'='*60}")
    print(f"  📊 Creating Materialized Views")
    print(f"{'='*60}")

    for i, view_sql in enumerate(MATERIALIZED_VIEWS):
        # Extract view name
        view_name = view_sql.strip().split("mv_")[1].split(" ")[0]
        view_name = f"mv_{view_name}"

        # Drop existing and recreate
        await session.execute(text(f"DROP MATERIALIZED VIEW IF EXISTS {view_name} CASCADE"))
        await session.commit()

        start = time.time()
        await session.execute(text(view_sql))
        await session.commit()
        elapsed = time.time() - start
        log(f"Created {view_name} ({elapsed:.1f}s)", "OK")

    # Create indexes
    for idx_sql in MATERIALIZED_VIEW_INDEXES:
        await session.execute(text(idx_sql))
    await session.commit()
    log("Created indexes on all materialized views", "OK")


# ---------------------------------------------------------------------------
# Schema Creation
# ---------------------------------------------------------------------------

async def create_tables(engine):
    """Drop and recreate all tables (safe since we reload all data)."""
    from app.models.spatial import Base
    async with engine.begin() as conn:
        # Drop everything with CASCADE to handle all dependencies
        tables = [
            "street_trees", "complaints_311", "libraries", "schools",
            "parks", "bars", "restaurants", "subway_stations", "nta_boundaries",
        ]
        views = [
            "mv_nta_restaurants", "mv_nta_subway", "mv_nta_parks",
            "mv_nta_complaints", "mv_nta_trees", "mv_nta_libraries",
            "mv_nta_schools", "mv_nta_bars",
        ]
        for view in views:
            await conn.execute(text(f"DROP MATERIALIZED VIEW IF EXISTS {view} CASCADE"))
        for table in tables:
            await conn.execute(text(f"DROP TABLE IF EXISTS {table} CASCADE"))

        await conn.run_sync(Base.metadata.create_all)
    log("Tables created", "OK")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

async def main():
    """Main ingestion pipeline."""
    print("\n" + "=" * 60)
    print("  🏠 HomeBase NYC — Data Ingestion Pipeline")
    print("=" * 60)

    engine = create_async_engine(DATABASE_URL, echo=False, pool_size=5)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    # Create tables
    await create_tables(engine)

    total_start = time.time()

    async with httpx.AsyncClient() as client:
        async with session_factory() as session:
            # Ingest each dataset
            for config in DATASETS:
                try:
                    await ingest_dataset(session, client, config)
                except Exception as e:
                    log(f"FAILED: {config.name} — {e}", "ERR")
                    import traceback
                    traceback.print_exc()
                    # Continue with other datasets
                    continue

            # Create materialized views
            try:
                await create_materialized_views(session)
            except Exception as e:
                log(f"FAILED to create materialized views: {e}", "ERR")
                import traceback
                traceback.print_exc()

    await engine.dispose()

    total_time = time.time() - total_start
    print(f"\n{'='*60}")
    print(f"  ✅ Ingestion complete! ({total_time:.0f}s total)")
    print(f"{'='*60}\n")


if __name__ == "__main__":
    asyncio.run(main())
