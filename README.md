# HomeBase NYC

> AI-powered neighborhood scoring & property comparison tool built on NYC Open Data

## Tech Stack

- **Database:** PostgreSQL 16 + PostGIS 3.4
- **Backend:** FastAPI + SQLAlchemy + GeoAlchemy2
- **Frontend:** Next.js 15 + MapLibre GL JS
- **AI:** OpenAI API (GPT-4o)

## Quick Start

### Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) installed and running

### Run the full stack

```bash
# Clone and enter the project
cd web-mapping

# Start all services (PostGIS + FastAPI + Next.js)
docker-compose up --build

# Services will be available at:
# - Frontend:  http://localhost:3000
# - API:       http://localhost:8000
# - API Docs:  http://localhost:8000/docs
# - Database:  localhost:5432
```

### Development (without Docker)

```bash
# Backend
cd backend
python -m venv venv
source venv/bin/activate  # or venv\Scripts\activate on Windows
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# Frontend
cd frontend
npm install
npm run dev
```

## Project Structure

```
web-mapping/
├── frontend/           # Next.js app
│   └── src/
│       ├── app/        # Pages (App Router)
│       └── components/ # React components
├── backend/            # FastAPI app
│   └── app/
│       ├── main.py     # Entrypoint
│       ├── config.py   # Settings
│       ├── database.py # SQLAlchemy setup
│       ├── models/     # Database models
│       ├── routers/    # API routes
│       ├── schemas/    # Pydantic schemas
│       └── services/   # Business logic
├── database/
│   └── init/           # SQL init scripts
├── docs/               # Documentation
├── docker-compose.yml
└── .env
```

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/health` | Health check |

_More endpoints coming in Phase 3._
