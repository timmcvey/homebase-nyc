"""Quick script to load NTA boundaries and Parks specifically, with better error handling."""
import asyncio
import json
import time
import httpx
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

DATABASE_URL = "postgresql+asyncpg://homebase:homebase_dev@db:5432/homebase_nyc"


async def main():
    engine = create_async_engine(DATABASE_URL, echo=False)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with httpx.AsyncClient() as client:
        async with session_factory() as session:
            # --- NTA Boundaries ---
            print("Loading NTA Boundaries...")
            resp = await client.get(
                "https://data.cityofnewyork.us/resource/9nt8-h7nd.geojson",
                params={"$limit": 50000},
                timeout=120,
            )
            data = resp.json()
            features = data.get("features", [])
            print(f"  Downloaded {len(features)} NTA features")

            await session.execute(text("TRUNCATE TABLE nta_boundaries RESTART IDENTITY"))
            await session.commit()

            inserted = 0
            for f in features:
                props = f.get("properties", {})
                geom = f.get("geometry")
                if not geom:
                    continue

                nta_code = props.get("nta2020", "")
                # Skip non-neighborhood NTAs (parks, airports, cemeteries)
                nta_type = props.get("ntatype", "0")

                sql = text("""
                    INSERT INTO nta_boundaries (nta_code, nta_name, nta_abbrev, borough, borough_code, county_fips, shape_area, shape_length, geom)
                    VALUES (:nta_code, :nta_name, :nta_abbrev, :borough, :borough_code, :county_fips, :shape_area, :shape_length,
                            ST_SetSRID(ST_GeomFromGeoJSON(:geom), 4326))
                """)
                try:
                    await session.execute(sql, {
                        "nta_code": nta_code,
                        "nta_name": props.get("ntaname", ""),
                        "nta_abbrev": props.get("ntaabbrev", ""),
                        "borough": props.get("boroname", ""),
                        "borough_code": props.get("borocode", ""),
                        "county_fips": props.get("countyfips", ""),
                        "shape_area": float(props.get("shape_area", 0)),
                        "shape_length": float(props.get("shape_leng", 0)),
                        "geom": json.dumps(geom),
                    })
                    inserted += 1
                except Exception as e:
                    print(f"  Error on {nta_code}: {e}")

            await session.commit()
            print(f"  Inserted {inserted} NTA boundaries")

            # --- Parks ---
            print("\nLoading Parks...")
            resp = await client.get(
                "https://data.cityofnewyork.us/resource/enfh-gkve.geojson",
                params={"$limit": 50000},
                timeout=120,
            )
            data = resp.json()
            features = data.get("features", [])
            print(f"  Downloaded {len(features)} park features")

            await session.execute(text("TRUNCATE TABLE parks RESTART IDENTITY"))
            await session.commit()

            inserted = 0
            for f in features:
                props = f.get("properties", {})
                geom = f.get("geometry")
                if not geom:
                    continue

                acres = props.get("acres")
                try:
                    acres = float(acres) if acres else None
                except (ValueError, TypeError):
                    acres = None

                waterfront = props.get("waterfront")
                if isinstance(waterfront, str):
                    waterfront = waterfront.lower() == "true"
                elif not isinstance(waterfront, bool):
                    waterfront = False

                sql = text("""
                    INSERT INTO parks (name, park_type, subcategory, acres, borough, address, waterfront, geom)
                    VALUES (:name, :park_type, :subcategory, :acres, :borough, :address, :waterfront,
                            ST_SetSRID(ST_GeomFromGeoJSON(:geom), 4326))
                """)
                try:
                    await session.execute(sql, {
                        "name": props.get("signname", ""),
                        "park_type": props.get("typecategory", ""),
                        "subcategory": props.get("subcategory", ""),
                        "acres": acres,
                        "borough": props.get("borough", ""),
                        "address": (props.get("address") or "")[:300],
                        "waterfront": waterfront,
                        "geom": json.dumps(geom),
                    })
                    inserted += 1
                except Exception as e:
                    print(f"  Error on park: {e}")

            await session.commit()
            print(f"  Inserted {inserted} parks")

            # --- Refresh materialized views ---
            print("\nRefreshing materialized views...")
            views = [
                "mv_nta_restaurants", "mv_nta_subway", "mv_nta_parks",
                "mv_nta_complaints", "mv_nta_trees", "mv_nta_libraries",
                "mv_nta_schools", "mv_nta_bars",
            ]
            for v in views:
                start = time.time()
                await session.execute(text(f"REFRESH MATERIALIZED VIEW {v}"))
                await session.commit()
                elapsed = time.time() - start
                print(f"  Refreshed {v} ({elapsed:.1f}s)")

    await engine.dispose()
    print("\nDone!")


if __name__ == "__main__":
    asyncio.run(main())
