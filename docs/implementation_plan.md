# HomeBase NYC — Implementation Plan

> AI-powered neighborhood scoring + property comparison tool built on NYC Open Data

## Architecture Overview

```mermaid
graph TB
    subgraph Frontend["Next.js Frontend"]
        MAP["MapLibre GL JS<br/>Interactive Map"]
        UI["Dashboard UI<br/>Sliders, Panels, Cards"]
        AI_CHAT["AI Property Advisor<br/>Comparison Reports"]
    end

    subgraph Backend["FastAPI Backend"]
        SCORE["Scoring Engine"]
        SPATIAL["Spatial Query API"]
        SCRAPER["Listing Scraper"]
        AI_SVC["AI Service<br/>OpenAI Integration"]
        AUTH["Auth & User Mgmt"]
    end

    subgraph Database["PostGIS Database"]
        NYC["NYC Open Data Layers"]
        USERS["User Profiles<br/>& Saved Searches"]
        SCORES["Cached Scores"]
    end

    MAP <--> SPATIAL
    UI <--> SCORE
    AI_CHAT <--> AI_SVC
    AI_SVC <--> SCRAPER
    SCORE <--> NYC
    SPATIAL <--> NYC
    AUTH <--> USERS
    SCORE <--> SCORES
```

## Tech Stack

| Layer | Technology | Purpose |
|-------|-----------|---------|
| Database | PostgreSQL 16 + PostGIS 3.4 | Spatial data storage, spatial queries |
| Backend | FastAPI + SQLAlchemy + GeoAlchemy2 | REST API, scoring engine, AI orchestration |
| Frontend | Next.js 15 (App Router) | UI framework, SSR, routing |
| Map | MapLibre GL JS | Interactive vector map rendering |
| AI | OpenAI API (GPT-4o) | Property comparison & recommendations |
| Auth | NextAuth.js + FastAPI JWT | User accounts, saved preferences |
| Deployment | Docker Compose (dev) → Cloud (prod) | Containerized full stack |

---

## Data Sources

All free from NYC Open Data unless noted.

| Dataset | Source ID | Geometry | Records (approx) | Use |
|---------|-----------|----------|-------------------|-----|
| NTA Boundaries | `9nt8-h7nd` | Polygon | ~260 | Scoring zones, choropleth |
| Subway Stations | `kk4q-3rt2` | Point | ~470 | Transit score |
| Restaurant Inspections | `43nn-pn8j` | Point | ~27k active | Restaurant density & quality |
| Liquor Authority (bars) | `r24u-kqnq` | Point | ~15k | Bar/nightlife density |
| Schools | `wg9x-pham` | Point | ~1,800 | School access score |
| Parks Properties | `enfk-uwl4` | Polygon | ~2,900 | Park access score |
| Libraries | `p4s7-9cg7` | Point | ~220 | Library access score |
| 311 Service Requests | `erm2-nwe9` | Point | Millions (filter) | Noise/quality-of-life score |
| Street Trees | `uvpi-gqnh` | Point | ~680k | Green canopy score |

> [!NOTE]
> Restaurant Inspections data includes violation grades (A/B/C) — we can use this for quality scoring, not just density. A neighborhood with 50 A-rated restaurants scores higher than one with 50 C-rated ones.

---

## Phase 1: Infrastructure & Project Setup
**Goal:** Dev environment running with all services containerized.

### Tasks

- [ ] **1.1** Initialize the monorepo structure
  ```
  web-mapping/
  ├── frontend/          # Next.js app
  ├── backend/           # FastAPI app
  ├── database/
  │   ├── init/          # SQL init scripts
  │   └── data/          # Downloaded datasets
  ├── docker-compose.yml
  ├── .env.example
  └── README.md
  ```

- [ ] **1.2** Create `docker-compose.yml` with three services:
  - `db` — PostGIS (postgis/postgis:16-3.4)
  - `api` — FastAPI (Python 3.12 slim)
  - `web` — Next.js dev server

- [ ] **1.3** Set up FastAPI project structure:
  ```
  backend/
  ├── app/
  │   ├── main.py
  │   ├── config.py          # Settings via pydantic-settings
  │   ├── database.py        # SQLAlchemy + async engine
  │   ├── models/             # SQLAlchemy/GeoAlchemy2 models
  │   ├── schemas/            # Pydantic response schemas
  │   ├── routers/            # API route modules
  │   ├── services/           # Business logic (scoring, AI)
  │   └── utils/              # Helpers
  ├── requirements.txt
  └── Dockerfile
  ```

- [ ] **1.4** Initialize Next.js app with TypeScript, App Router, ESLint

- [ ] **1.5** Verify all three services start and can communicate:
  - FastAPI can connect to PostGIS
  - Next.js can call FastAPI endpoints
  - PostGIS has PostGIS extension enabled (`CREATE EXTENSION postgis`)

### Deliverable
`docker-compose up` starts the full stack. FastAPI health check returns `200`. Next.js renders a blank page.

---

## Phase 2: Data Ingestion Pipeline
**Goal:** All NYC Open Data layers loaded into PostGIS, indexed, and queryable.

### Tasks

- [ ] **2.1** Write a Python data ingestion script (`backend/scripts/ingest.py`) that:
  - Downloads datasets from NYC Open Data Socrata API (GeoJSON format)
  - Loads them into PostGIS tables using `ogr2ogr` or GeoAlchemy2
  - Transforms all geometries to EPSG:4326 (WGS84) for web mapping
  - Handles large datasets (311) with pagination / chunked loading

- [ ] **2.2** Create PostGIS tables with proper schemas:

  | Table | Key Columns |
  |-------|------------|
  | `nta_boundaries` | `gid`, `nta_code`, `nta_name`, `borough`, `geom (MultiPolygon)` |
  | `subway_stations` | `gid`, `name`, `line`, `geom (Point)` |
  | `restaurants` | `gid`, `name`, `cuisine`, `grade`, `score`, `geom (Point)` |
  | `bars` | `gid`, `name`, `license_type`, `geom (Point)` |
  | `schools` | `gid`, `name`, `grades`, `type`, `geom (Point)` |
  | `parks` | `gid`, `name`, `typecategory`, `acres`, `geom (MultiPolygon)` |
  | `libraries` | `gid`, `name`, `system`, `geom (Point)` |
  | `complaints_311` | `gid`, `type`, `descriptor`, `created_date`, `geom (Point)` |
  | `street_trees` | `gid`, `species`, `diameter`, `health`, `geom (Point)` |

- [ ] **2.3** Create spatial indexes on all geometry columns:
  ```sql
  CREATE INDEX idx_restaurants_geom ON restaurants USING GIST (geom);
  ```

- [ ] **2.4** Pre-compute feature counts per NTA (materialized views):
  ```sql
  CREATE MATERIALIZED VIEW nta_restaurant_counts AS
  SELECT n.nta_code, COUNT(r.gid) AS total, 
         COUNT(r.gid) FILTER (WHERE r.grade = 'A') AS grade_a
  FROM nta_boundaries n
  LEFT JOIN restaurants r ON ST_Contains(n.geom, r.geom)
  GROUP BY n.nta_code;
  ```

- [ ] **2.5** Create similar materialized views for all scoring categories

- [ ] **2.6** Filter 311 data to relevant complaint types:
  - Noise (residential, commercial, vehicle)
  - Rodents
  - Sanitation
  - Last 12 months only (keep it manageable)

### Deliverable
All tables populated. `SELECT COUNT(*) FROM restaurants` returns data. Spatial queries work:
```sql
SELECT name FROM subway_stations 
WHERE ST_DWithin(geom, ST_SetSRID(ST_MakePoint(-73.99, 40.73), 4326), 0.005);
```

---

## Phase 3: Backend API — Spatial Queries
**Goal:** FastAPI endpoints serving GeoJSON for all layers + basic spatial queries.

### Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/api/health` | Health check |
| `GET` | `/api/layers/nta` | All NTA boundaries as GeoJSON |
| `GET` | `/api/layers/{layer_name}` | Any layer as GeoJSON (with bbox filter) |
| `GET` | `/api/layers/{layer_name}/within/{nta_code}` | Features within a specific NTA |
| `GET` | `/api/nta/{nta_code}` | Detail view for one NTA (all stats) |
| `POST` | `/api/score` | Score all NTAs with user-provided weights |
| `GET` | `/api/geocode?address=...` | Geocode an address (NYC geoclient API or Nominatim) |

### Tasks

- [ ] **3.1** Set up SQLAlchemy async engine + GeoAlchemy2 models for all tables
- [ ] **3.2** Create GeoJSON serialization utility:
  ```python
  def to_feature_collection(rows, geometry_col='geom'):
      """Convert SQLAlchemy rows to GeoJSON FeatureCollection"""
  ```
- [ ] **3.3** Implement `/api/layers/nta` — returns all NTA boundaries
- [ ] **3.4** Implement generic `/api/layers/{layer_name}` with optional `bbox` query param for viewport filtering
- [ ] **3.5** Implement `/api/nta/{nta_code}` returning summary stats (counts per category)
- [ ] **3.6** Add CORS middleware for Next.js dev server
- [ ] **3.7** Add response caching (short TTL) for expensive spatial queries

### Deliverable
`GET /api/layers/nta` returns valid GeoJSON. All layer endpoints work with bbox filtering.

---

## Phase 4: Frontend Foundation — Map + Layout
**Goal:** Next.js app with a working MapLibre map showing NTA boundaries.

### Page Structure

```
┌─────────────────────────────────────────────────────┐
│  Header / Nav Bar                              [👤]  │
├────────────────┬────────────────────────────────────┤
│                │                                    │
│   Sidebar      │         Map (MapLibre GL JS)       │
│                │                                    │
│  - Preference  │    NTA boundaries choropleth       │
│    Sliders     │    + point layers (toggleable)     │
│                │                                    │
│  - Layer       │    Click NTA → detail panel        │
│    Toggles     │                                    │
│                │                                    │
│  - Results     │                                    │
│    Panel       │                                    │
│                │                                    │
├────────────────┴────────────────────────────────────┤
│  (Optional) Bottom panel for AI comparison          │
└─────────────────────────────────────────────────────┘
```

### Tasks

- [ ] **4.1** Install and configure MapLibre GL JS in Next.js
- [ ] **4.2** Create base map component with a free basemap (e.g., MapTiler, Carto, or OSM style)
- [ ] **4.3** Fetch and display NTA boundaries from FastAPI as a GeoJSON source
- [ ] **4.4** Style NTAs with a default choropleth (e.g., by borough for now)
- [ ] **4.5** Add click interaction — click NTA → show popup with name and basic stats
- [ ] **4.6** Build sidebar layout with placeholder sections (preferences, layers, results)
- [ ] **4.7** Add responsive design — sidebar collapses on mobile
- [ ] **4.8** Set up global state management (Zustand or React Context) for:
  - User preference weights
  - Active layers
  - Selected NTA
  - Score results

### Deliverable
Map renders with all NTA boundaries. Click an NTA to see its name. Sidebar layout is in place.

---

## Phase 5: Scoring Engine
**Goal:** Users adjust preference sliders, neighborhoods re-score and re-color in real time.

### Scoring Categories

| Category | Data Source | Metric | Normalization |
|----------|-----------|--------|---------------|
| 🍽️ Restaurants | Restaurant inspections | Count + quality (% grade A) | Per sq mi, 0-100 |
| 🍺 Bars/Nightlife | Liquor licenses | Count | Per sq mi, 0-100 |
| 🚇 Transit | Subway stations | Count + avg distance to nearest | Inverse distance, 0-100 |
| 🏫 Schools | School locations | Count by type (elementary, middle, high) | Per capita proxy, 0-100 |
| 🌳 Parks | Parks polygons | % of NTA area covered by parks | Direct %, 0-100 |
| 📚 Libraries | Library locations | Count + distance to nearest | Inverse distance, 0-100 |
| 🤫 Quiet/Safety | 311 noise + rodent complaints | Complaint density | Inverse (fewer = better), 0-100 |
| 🌲 Tree Canopy | Street trees | Tree density | Per sq mi, 0-100 |

### Scoring Algorithm

```python
def compute_scores(weights: dict[str, float], nta_stats: list[NTAStats]) -> list[ScoredNTA]:
    """
    1. For each category, normalize raw metrics to 0-100 across all NTAs
    2. Apply user weights (0-10 slider value)
    3. Weighted average → final score per NTA
    4. Return sorted + colored GeoJSON
    """
```

### Tasks

- [ ] **5.1** Implement `POST /api/score` endpoint:
  - Accepts: `{ "restaurants": 8, "transit": 10, "parks": 5, ... }`
  - Returns: GeoJSON FeatureCollection with `score` property on each NTA feature
  - Uses pre-computed materialized views for speed

- [ ] **5.2** Build the slider UI component:
  - One slider per category (0-10 or off/low/medium/high)
  - Icon + label for each
  - "Reset" button

- [ ] **5.3** Connect sliders to API:
  - Debounce slider changes (300ms)
  - Call `/api/score` with current weights
  - Update choropleth colors using a diverging color ramp (red → yellow → green)

- [ ] **5.4** Add score legend to the map

- [ ] **5.5** Build NTA detail panel (shown on click):
  - Overall score + rank (e.g., "#3 of 260 neighborhoods")
  - Breakdown bar chart per category
  - Raw stats (e.g., "47 restaurants, 89% grade A")
  - Mini-map zoomed to that NTA

- [ ] **5.6** Add "Top 10" results list in the sidebar, sorted by score

- [ ] **5.7** Optimize: cache scoring results, consider computing client-side for instant feedback

### Deliverable
User adjusts sliders → map updates choropleth in < 500ms → click neighborhood for full breakdown.

---

## Phase 6: Property Listing Integration
**Goal:** Users can find and analyze real property listings in their top-scored neighborhoods.

### Approach: User-Pasted Listings

> [!IMPORTANT]
> Most real estate APIs (Zillow, StreetEasy) don't offer free public access. We'll start with a **paste-a-link** workflow and optionally add API integration later.

### Flow

```
User clicks top NTA → "Find Properties" button
    → Opens panel with two options:
       1. Paste a listing URL (Zillow, StreetEasy, Realtor.com)
       2. Browse nearby listings (if API available)
    → Listing details extracted and stored
    → Add to comparison board (up to 4 properties)
```

### Tasks

- [ ] **6.1** Build the listing input UI:
  - URL paste field with validation
  - Manual entry form (address, price, beds, baths, sqft, type, notes)
  - "Add to comparison" button

- [ ] **6.2** Implement listing scraper service (FastAPI):
  - Accept a URL → extract public listing data (price, beds, baths, sqft, description, images)
  - Use BeautifulSoup / httpx for HTML parsing
  - Geocode the address → associate with NTA
  - Store in `user_listings` PostGIS table

- [ ] **6.3** Create the comparison board UI:
  - Side-by-side cards (2-4 properties)
  - Key metrics comparison table
  - Map showing all compared properties as pins with the NTA scores as context

- [ ] **6.4** Add `user_listings` table:
  ```sql
  CREATE TABLE user_listings (
      id SERIAL PRIMARY KEY,
      user_id INT REFERENCES users(id),
      url TEXT,
      address TEXT,
      price NUMERIC,
      beds INT,
      baths NUMERIC,
      sqft INT,
      property_type TEXT,
      description TEXT,
      nta_code TEXT,
      geom GEOMETRY(Point, 4326),
      created_at TIMESTAMPTZ DEFAULT NOW()
  );
  ```

- [ ] **6.5** Show neighborhood context on each listing card:
  - NTA score + rank based on user's current preferences
  - Distance to nearest subway, park, etc.
  - Nearby complaint density

### Deliverable
User pastes a listing URL → data extracted → appears on comparison board with neighborhood context.

---

## Phase 7: AI Property Advisor
**Goal:** AI generates detailed comparison reports with recommendations and questions to ask.

### AI Report Contents

```markdown
## Property Comparison Report

### Executive Summary
Brief recommendation with confidence level.

### Property Breakdown
For each property:
- Neighborhood fit score (based on your preferences)
- Price analysis (relative to area median)
- Strengths & weaknesses
- Walkability / transit assessment

### Head-to-Head Comparison
Table comparing all properties across key dimensions.

### Questions to Ask
Tailored to each property:
- Co-op: Board approval process, maintenance trends, subletting policy
- Condo: Common charges history, upcoming assessments
- Rental: Lease terms, renewal history, rent stabilization status

### Red Flags
Things to investigate further based on the data.

### Recommendation
Final ranking with reasoning.
```

### Tasks

- [ ] **7.1** Set up OpenAI integration in FastAPI:
  - `backend/app/services/ai_service.py`
  - System prompt with NYC real estate expertise
  - Structured output parsing

- [ ] **7.2** Build the comparison prompt template:
  - Inject: listing details, NTA scores, nearby amenities, 311 data, user preferences
  - Request: structured comparison report

- [ ] **7.3** Implement `POST /api/compare` endpoint:
  - Accepts: list of listing IDs + user preference weights
  - Gathers all context (listing details + spatial data around each property)
  - Calls OpenAI API
  - Returns structured report

- [ ] **7.4** Build the AI report UI:
  - Rendered markdown report in a slide-out panel or modal
  - Sections collapsible
  - "Ask a follow-up" chat input for clarifying questions
  - Print / export to PDF option

- [ ] **7.5** Add streaming support:
  - Use SSE (Server-Sent Events) from FastAPI
  - Stream the AI report to the frontend in real time
  - Show typing indicator while generating

- [ ] **7.6** Store generated reports:
  ```sql
  CREATE TABLE comparison_reports (
      id SERIAL PRIMARY KEY,
      user_id INT REFERENCES users(id),
      listing_ids INT[],
      preferences JSONB,
      report_markdown TEXT,
      created_at TIMESTAMPTZ DEFAULT NOW()
  );
  ```

### Deliverable
User selects 2-4 properties → clicks "Compare with AI" → streaming report appears with recommendations + questions to ask.

---

## Phase 8: User Accounts & Persistence
**Goal:** Users can save preferences, listings, and reports.

### Tasks

- [ ] **8.1** Set up NextAuth.js with credentials provider (email/password) or OAuth (Google)

- [ ] **8.2** Create user tables in PostGIS:
  ```sql
  CREATE TABLE users (
      id SERIAL PRIMARY KEY,
      email TEXT UNIQUE NOT NULL,
      name TEXT,
      password_hash TEXT,
      created_at TIMESTAMPTZ DEFAULT NOW()
  );

  CREATE TABLE saved_preferences (
      id SERIAL PRIMARY KEY,
      user_id INT REFERENCES users(id),
      name TEXT,             -- "My search - May 2025"
      weights JSONB,         -- {"restaurants": 8, "transit": 10, ...}
      created_at TIMESTAMPTZ DEFAULT NOW()
  );

  CREATE TABLE saved_neighborhoods (
      id SERIAL PRIMARY KEY,
      user_id INT REFERENCES users(id),
      nta_code TEXT,
      notes TEXT,
      created_at TIMESTAMPTZ DEFAULT NOW()
  );
  ```

- [ ] **8.3** Add JWT auth to FastAPI endpoints

- [ ] **8.4** Build "My Dashboard" page:
  - Saved preference profiles (load/edit/delete)
  - Saved neighborhoods with notes
  - Saved listings and comparison reports
  - History of AI reports

- [ ] **8.5** Add "Save" buttons throughout the app:
  - Save current slider config
  - Bookmark a neighborhood
  - Save a comparison report

### Deliverable
User signs in → adjusts preferences → saves them → adds listings → generates AI report → returns later and everything is there.

---

## Phase 9: Polish & Deploy
**Goal:** Production-ready application.

### Tasks

- [ ] **9.1** Performance optimization:
  - Vector tiles for dense point layers (trees, 311) via `ST_AsMVT` or Martin
  - Frontend: lazy load sidebar panels, virtualize long lists
  - Backend: Redis caching for scored results

- [ ] **9.2** UX polish:
  - Loading skeletons during data fetches
  - Smooth choropleth transitions (MapLibre paint property transitions)
  - Mobile-responsive sidebar (bottom sheet on mobile)
  - Keyboard shortcuts (Esc to close panels, arrow keys for list navigation)

- [ ] **9.3** Error handling:
  - Graceful API failures with user-friendly messages
  - Retry logic for AI calls
  - Rate limiting on scraper endpoints

- [ ] **9.4** Testing:
  - Backend: pytest for scoring engine + spatial queries
  - Frontend: Playwright for critical user flows
  - API: Integration tests for all endpoints

- [ ] **9.5** Deployment:
  - Docker Compose for production
  - Cloud options: Railway, Render, or AWS (ECS + RDS)
  - Environment variable management
  - SSL + custom domain

- [ ] **9.6** Documentation:
  - README with setup instructions
  - API docs (FastAPI auto-generates Swagger)
  - Architecture diagram for portfolio presentation

### Deliverable
Deployed, public URL, ready for portfolio showcase.

---

## Development Order & Time Estimates

```mermaid
gantt
    title HomeBase NYC - Development Timeline
    dateFormat  YYYY-MM-DD
    axisFormat  %b %d

    section Foundation
    Phase 1 - Infrastructure     :p1, 2025-05-17, 3d
    Phase 2 - Data Ingestion     :p2, after p1, 4d

    section Core Features
    Phase 3 - Backend API        :p3, after p2, 4d
    Phase 4 - Frontend Map       :p4, after p2, 5d
    Phase 5 - Scoring Engine     :p5, after p3, 5d

    section Advanced Features
    Phase 6 - Listings           :p6, after p5, 4d
    Phase 7 - AI Advisor         :p7, after p6, 4d
    Phase 8 - User Accounts      :p8, after p5, 3d

    section Ship
    Phase 9 - Polish & Deploy    :p9, after p7, 4d
```

> [!TIP]
> **MVP milestone after Phases 1-5:** You'll have a fully functional neighborhood scoring map that's already impressive as a portfolio piece. Phases 6-8 add the "wow factor" but the app is useful without them.

---

## Key Decisions to Make

| Decision | Options | Recommendation |
|----------|---------|----------------|
| Basemap style | MapTiler (free tier) / Carto / OSM Liberty | MapTiler — best looking free option |
| State management | Zustand / React Context / Jotai | Zustand — lightweight, simple |
| AI model | GPT-4o / GPT-4o-mini / Claude | GPT-4o — best for structured analysis |
| Auth provider | Google OAuth / Email+Password / Both | Start with Google OAuth (simplest) |
| Geocoding | NYC GeoClient API / Nominatim / Mapbox | NYC GeoClient (free, NYC-specific) |
| Hosting | Railway / Render / Vercel+Render | Railway (easiest full-stack Docker) |
