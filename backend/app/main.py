from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from sqlalchemy import text

from app.config import settings
from app.database import engine
from app.routers import health


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup and shutdown events."""
    # Startup: verify database connection
    async with engine.begin() as conn:
        result = await conn.execute(text("SELECT PostGIS_version()"))
        version = result.scalar()
        print(f"✓ Connected to PostGIS: {version}")
    yield
    # Shutdown: dispose engine
    await engine.dispose()
    print("✓ Database connections closed")


app = FastAPI(
    title="HomeBase NYC",
    description="AI-powered neighborhood scoring & property comparison tool",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS middleware for Next.js frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register routers
app.include_router(health.router)
