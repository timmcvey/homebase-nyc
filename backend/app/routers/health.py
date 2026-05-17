from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db

router = APIRouter(tags=["health"])


@router.get("/api/health")
async def health_check(db: AsyncSession = Depends(get_db)):
    """Health check endpoint — verifies API and database connectivity."""
    result = await db.execute(text("SELECT PostGIS_version()"))
    postgis_version = result.scalar()

    return {
        "status": "healthy",
        "service": "HomeBase NYC API",
        "postgis_version": postgis_version,
    }
