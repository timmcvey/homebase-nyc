"""
Supplementary data seed for datasets not easily available via Socrata API.

Seeds: Schools, Libraries, Bars
These use either NYC Facilities DB or curated GeoJSON sources.

Run inside the API container: docker exec homebase-api python -m scripts.seed_supplementary
"""

import asyncio
import time
import httpx
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

DATABASE_URL = "postgresql+asyncpg://homebase:homebase_dev@db:5432/homebase_nyc"


def log(msg: str, level: str = "INFO"):
    timestamp = time.strftime("%H:%M:%S")
    symbol = {"INFO": "ℹ", "OK": "✓", "WARN": "⚠", "ERR": "✗", "LOAD": "↓"}.get(level, " ")
    print(f"  [{timestamp}] {symbol} {msg}")


async def seed_schools(session: AsyncSession, client: httpx.AsyncClient):
    """Seed schools from NYC DOE school directory."""
    print(f"\n{'='*60}")
    print(f"  🏫 Schools")
    print(f"{'='*60}")

    # Use the DOE school directory which has lat/lon
    url = "https://data.cityofnewyork.us/resource/27rd-3rns.json"
    all_records = []
    offset = 0

    while True:
        params = {
            "$limit": 5000,
            "$offset": offset,
            "$where": "latitude IS NOT NULL",
        }
        resp = await client.get(url, params=params, timeout=120)
        if resp.status_code != 200:
            log(f"Failed to fetch schools: {resp.status_code}, trying fallback...", "WARN")
            # Fallback: try another dataset
            url = "https://data.cityofnewyork.us/resource/mdnf-gwbz.json"
            resp = await client.get(url, params=params, timeout=120)
            if resp.status_code != 200:
                log(f"Fallback also failed: {resp.status_code}", "ERR")
                return

        page = resp.json()
        if not page:
            break

        all_records.extend(page)
        offset += 5000
        log(f"  Downloaded {len(all_records):,} records...", "LOAD")

        if len(page) < 5000:
            break

    log(f"Downloaded {len(all_records):,} schools total", "OK")

    await session.execute(text("TRUNCATE TABLE schools RESTART IDENTITY"))
    await session.commit()

    inserted = 0
    for record in all_records:
        lat = record.get("latitude")
        lon = record.get("longitude")
        if not lat or not lon:
            continue
        try:
            lat, lon = float(lat), float(lon)
            if lat == 0 or lon == 0:
                continue
        except (ValueError, TypeError):
            continue

        name = record.get("school_name") or record.get("name") or record.get("location_name", "Unknown")
        address = record.get("primary_address_line_1") or record.get("address", "")
        grades = record.get("grades_final_text") or record.get("grades", "")
        borough_map = {"M": "Manhattan", "X": "Bronx", "K": "Brooklyn", "Q": "Queens", "R": "Staten Island"}
        borough = borough_map.get(record.get("boro", ""), record.get("boro", ""))

        sql = text("""
            INSERT INTO schools (name, address, grades, borough, geom)
            VALUES (:name, :address, :grades, :borough, ST_SetSRID(ST_MakePoint(:lon, :lat), 4326))
        """)
        await session.execute(sql, {"name": name, "address": address, "grades": grades,
                                     "borough": borough, "lon": lon, "lat": lat})
        inserted += 1

    await session.commit()
    log(f"Inserted {inserted:,} schools", "OK")


async def seed_libraries(session: AsyncSession, client: httpx.AsyncClient):
    """Seed libraries from NYC facilities data."""
    print(f"\n{'='*60}")
    print(f"  📚 Libraries")
    print(f"{'='*60}")

    # Known NYC library locations (BPL, NYPL, QPL) — using a curated list
    library_sources = [
        # NYPL branches
        ("https://data.cityofnewyork.us/resource/b67a-vkqb.json", "NYPL"),
        # BPL branches
        ("https://data.cityofnewyork.us/resource/mgzr-atpn.json", "BPL"),
    ]

    await session.execute(text("TRUNCATE TABLE libraries RESTART IDENTITY"))
    await session.commit()

    total_inserted = 0

    for url, system in library_sources:
        try:
            resp = await client.get(url, params={"$limit": 500}, timeout=60)
            if resp.status_code != 200:
                log(f"Failed to fetch {system} libraries: {resp.status_code}", "WARN")
                continue

            records = resp.json()
            inserted = 0

            for record in records:
                # Try various lat/lon field names
                lat = record.get("latitude") or record.get("lat")
                lon = record.get("longitude") or record.get("lon") or record.get("long")

                # Try location field
                if not lat or not lon:
                    loc = record.get("location") or record.get("the_geom") or record.get("location_1")
                    if isinstance(loc, dict):
                        coords = loc.get("coordinates", [])
                        if len(coords) >= 2:
                            lon, lat = coords[0], coords[1]

                if not lat or not lon:
                    continue

                try:
                    lat, lon = float(lat), float(lon)
                    if lat == 0 or lon == 0:
                        continue
                except (ValueError, TypeError):
                    continue

                name = record.get("name") or record.get("title") or record.get("branch", "Unknown")
                address = record.get("address") or record.get("street_address", "")
                borough = record.get("borough") or record.get("boro", "")

                sql = text("""
                    INSERT INTO libraries (name, system, address, borough, geom)
                    VALUES (:name, :system, :address, :borough, ST_SetSRID(ST_MakePoint(:lon, :lat), 4326))
                """)
                await session.execute(sql, {"name": name, "system": system, "address": address,
                                             "borough": borough, "lon": lon, "lat": lat})
                inserted += 1

            await session.commit()
            total_inserted += inserted
            log(f"Inserted {inserted} {system} branches", "OK")

        except Exception as e:
            log(f"Error fetching {system}: {e}", "ERR")

    log(f"Total libraries: {total_inserted}", "OK")


async def seed_bars(session: AsyncSession, client: httpx.AsyncClient):
    """Seed bars from NY State Liquor Authority data."""
    print(f"\n{'='*60}")
    print(f"  🍺 Bars")
    print(f"{'='*60}")

    # NY State Liquor Authority — filter for NYC on-premise licenses
    url = "https://data.ny.gov/resource/hrvs-fxs2.json"
    nyc_counties = ["NEW YORK", "KINGS", "QUEENS", "BRONX", "RICHMOND"]

    await session.execute(text("TRUNCATE TABLE bars RESTART IDENTITY"))
    await session.commit()

    total_inserted = 0

    for county in nyc_counties:
        offset = 0
        county_records = []

        while True:
            params = {
                "$limit": 10000,
                "$offset": offset,
                "$where": f"premisescounty='{county}' AND license_category_name='On-Premises Liquor'",
            }

            try:
                resp = await client.get(url, params=params, timeout=120)
                if resp.status_code != 200:
                    log(f"Failed for {county}: {resp.status_code}", "WARN")
                    break

                page = resp.json()
                if not page:
                    break

                county_records.extend(page)
                offset += 10000

                if len(page) < 10000:
                    break
            except Exception as e:
                log(f"Error fetching {county}: {e}", "WARN")
                break

        inserted = 0
        for record in county_records:
            geom = record.get("georeference") or record.get("location")
            lat = lon = None

            if isinstance(geom, dict):
                coords = geom.get("coordinates", [])
                if len(coords) >= 2:
                    lon, lat = coords[0], coords[1]

            if not lat or not lon:
                lat = record.get("latitude")
                lon = record.get("longitude")

            if not lat or not lon:
                continue

            try:
                lat, lon = float(lat), float(lon)
                if lat == 0 or lon == 0:
                    continue
            except (ValueError, TypeError):
                continue

            name = record.get("premisesname") or record.get("premises_name", "Unknown")
            license_type = record.get("license_category_name") or record.get("license_type_name", "")
            premises_name = record.get("doing_business_as_dba") or name
            address = f"{record.get('premisesaddress', '')} {record.get('premisescity', '')}".strip()

            sql = text("""
                INSERT INTO bars (name, license_type, premises_name, address, county, geom)
                VALUES (:name, :license_type, :premises_name, :address, :county,
                        ST_SetSRID(ST_MakePoint(:lon, :lat), 4326))
            """)
            await session.execute(sql, {
                "name": name, "license_type": license_type,
                "premises_name": premises_name, "address": address,
                "county": county, "lon": lon, "lat": lat
            })
            inserted += 1

        await session.commit()
        total_inserted += inserted
        log(f"{county}: {inserted:,} bars", "OK")

    log(f"Total bars: {total_inserted:,}", "OK")


async def main():
    print("\n" + "=" * 60)
    print("  🏠 HomeBase NYC — Supplementary Data Seed")
    print("=" * 60)

    engine = create_async_engine(DATABASE_URL, echo=False, pool_size=5)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with httpx.AsyncClient() as client:
        async with session_factory() as session:
            for seed_fn in [seed_schools, seed_libraries, seed_bars]:
                try:
                    await seed_fn(session, client)
                except Exception as e:
                    log(f"FAILED: {e}", "ERR")
                    import traceback
                    traceback.print_exc()

    await engine.dispose()
    print(f"\n  ✅ Supplementary seed complete!\n")


if __name__ == "__main__":
    asyncio.run(main())
