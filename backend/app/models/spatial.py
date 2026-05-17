"""SQLAlchemy models for all NYC Open Data spatial layers."""

from sqlalchemy import (
    Column, Integer, String, Float, DateTime, Boolean, Text
)
from geoalchemy2 import Geometry

from app.database import Base


class NTABoundary(Base):
    """Neighborhood Tabulation Areas (2020) — scoring zones."""
    __tablename__ = "nta_boundaries"

    gid = Column(Integer, primary_key=True, autoincrement=True)
    nta_code = Column(String(10), unique=True, nullable=False, index=True)
    nta_name = Column(String(100), nullable=False)
    nta_abbrev = Column(String(20))
    borough = Column(String(20))
    borough_code = Column(String(2))
    county_fips = Column(String(5))
    shape_area = Column(Float)
    shape_length = Column(Float)
    geom = Column(Geometry("MULTIPOLYGON", srid=4326), nullable=False)


class SubwayStation(Base):
    """MTA Subway station entrances."""
    __tablename__ = "subway_stations"

    gid = Column(Integer, primary_key=True, autoincrement=True)
    station_name = Column(String(200))
    line = Column(String(100))
    division = Column(String(10))
    routes = Column(String(50))
    borough = Column(String(2))
    complex_id = Column(String(10))
    geom = Column(Geometry("POINT", srid=4326), nullable=False)


class Restaurant(Base):
    """DOHMH restaurant inspections — active restaurants with grades."""
    __tablename__ = "restaurants"

    gid = Column(Integer, primary_key=True, autoincrement=True)
    camis = Column(String(20), index=True)
    name = Column(String(200))
    borough = Column(String(20))
    cuisine = Column(String(100))
    grade = Column(String(2))
    score = Column(Integer)
    address = Column(String(200))
    zipcode = Column(String(10))
    inspection_date = Column(DateTime)
    nta = Column(String(10))
    geom = Column(Geometry("POINT", srid=4326), nullable=False)


class Bar(Base):
    """NY State Liquor Authority active on-premise licenses (bars)."""
    __tablename__ = "bars"

    gid = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(200))
    license_type = Column(String(100))
    premises_name = Column(String(200))
    address = Column(String(200))
    county = Column(String(50))
    geom = Column(Geometry("POINT", srid=4326), nullable=False)


class School(Base):
    """NYC school locations."""
    __tablename__ = "schools"

    gid = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(200))
    address = Column(String(200))
    grades = Column(String(50))
    borough = Column(String(20))
    geom = Column(Geometry("POINT", srid=4326), nullable=False)


class Park(Base):
    """DPR Parks Properties — park boundaries."""
    __tablename__ = "parks"

    gid = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(200))
    park_type = Column(String(50))
    subcategory = Column(String(50))
    acres = Column(Float)
    borough = Column(String(2))
    address = Column(String(300))
    waterfront = Column(Boolean)
    geom = Column(Geometry("MULTIPOLYGON", srid=4326), nullable=False)


class Library(Base):
    """Public library branch locations."""
    __tablename__ = "libraries"

    gid = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(200))
    system = Column(String(10))  # BPL, NYPL, QPL
    address = Column(String(200))
    borough = Column(String(20))
    geom = Column(Geometry("POINT", srid=4326), nullable=False)


class Complaint311(Base):
    """311 Service Requests — noise, rodents, sanitation (last 12 months)."""
    __tablename__ = "complaints_311"

    gid = Column(Integer, primary_key=True, autoincrement=True)
    unique_key = Column(String(20), index=True)
    complaint_type = Column(String(100), index=True)
    descriptor = Column(String(200))
    borough = Column(String(20))
    created_date = Column(DateTime, index=True)
    status = Column(String(20))
    geom = Column(Geometry("POINT", srid=4326), nullable=False)


class StreetTree(Base):
    """NYC Street Tree Census — all mapped street trees."""
    __tablename__ = "street_trees"

    gid = Column(Integer, primary_key=True, autoincrement=True)
    tree_id = Column(String(20))
    species_common = Column(String(100))
    species_latin = Column(String(100))
    diameter = Column(Integer)
    health = Column(String(20))
    status = Column(String(20))
    borough = Column(String(20))
    nta = Column(String(10))
    zipcode = Column(String(10))
    geom = Column(Geometry("POINT", srid=4326), nullable=False)
