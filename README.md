# Plus27

Plus27 is a full-stack community platform project. It includes a FastAPI backend, a Next.js frontend, and local development infrastructure for PostgreSQL and MongoDB.

## Overview

The backend currently provides identity/authentication endpoints and user management APIs, with a communities domain model scaffold (communities, memberships, groups, events, posts, comments/likes) in progress. The frontend is a Next.js (App Router) application.

## Repository Structure

```text
.
├── backend/
│   ├── fastAPI/                  # FastAPI application
│   │   ├── app/
│   │   │   ├── main.py           # App entry point (FastAPI app, CORS, router wiring)
│   │   │   ├── core/             # Config, auth, DB engines, base models, repositories
│   │   │   └── modules/
│   │   │       ├── identity/     # Auth + user routes/endpoints/schemas
│   │   │       └── communities/  # Community domain models/policies (API scaffold in progress)
│   │   ├── migrate.py            # Database initialization script
│   │   ├── requirements.txt
│   │   ├── requirements-dev.txt
│   │   ├── .env.example
│   │   └── tests/
│   └── javalin/plus27/           # Java/Javalin placeholder service
├── frontend/                     # Next.js frontend
├── docker-compose.yml            # Local PostgreSQL + MongoDB services
├── start.sh                      # Local dev orchestrator (DB + backend + frontend)
├── PROJECT_IDEA.md
└── README.md
```

## Tech Stack

- **Backend:** Python, FastAPI, Pydantic/pydantic-settings
- **Databases:** PostgreSQL (SQLAlchemy async + asyncpg), MongoDB (Beanie/PyMongo)
- **Auth:** JWT-based auth (access/refresh tokens) with password hashing
- **Frontend:** Next.js, React, TypeScript, Tailwind CSS
- **Local infra:** Docker Compose

## Prerequisites

- Docker + Docker Compose (recommended for local databases)
- Python 3.11+
- Node.js + `pnpm`
- Bash (for `./start.sh`)

## Quick Start (Recommended)

From the repository root:

```bash
./start.sh
```

What `start.sh` does:
- checks prerequisites and port availability (`8000` backend, `3000` frontend by default)
- starts PostgreSQL and MongoDB via Docker Compose (unless `MANAGE_DB=0`)
- waits for databases to be reachable
- creates/activates `backend/fastAPI/.venv` and installs backend dependencies when needed
- copies `backend/fastAPI/.env.example` to `backend/fastAPI/.env` on first run (then exits so you can review it, unless `ALLOW_DEFAULT_ENV=1`)
- runs `backend/fastAPI/migrate.py` (unless `SKIP_MIGRATE=1`)
- installs frontend dependencies and starts both servers

### Local URLs

- Frontend: `http://127.0.0.1:3000`
- Backend: `http://127.0.0.1:8000`
- API docs (Swagger): `http://127.0.0.1:8000/docs`
- Health check: `http://127.0.0.1:8000/health`

## Manual Backend Setup

```bash
cd backend/fastAPI
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python migrate.py
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

> Run the `uvicorn` command from `backend/fastAPI/` so `app.main:app` resolves correctly.

## Manual Frontend Setup

```bash
cd frontend
pnpm install
pnpm dev
```

## Environment Configuration

Backend configuration is loaded from `backend/fastAPI/.env` (see `backend/fastAPI/.env.example`).

Key settings include:

- `SECRET_KEY`, `REFRESH_KEY` (JWT signing keys)
- PostgreSQL connection settings (`POSTGRES_DB_*`)
- MongoDB connection settings (`MONGO_DB_*`)
- `USER_DB_PROVIDER` (selects the user repository backend; defaults to `mongo`)

Docker Compose also reads PostgreSQL/Mongo values from the environment (with defaults defined in `docker-compose.yml`).

## API (Current)

Base path: `/api/v1`

### Health
- `GET /health` — service liveness check

### Auth (`/api/v1/auth`)
- `POST /token` — authenticate and issue tokens/cookies
- `POST /refresh` — refresh access token
- `DELETE /logout` — logout
- `GET /me` — current authenticated user

### Users (`/api/v1/users`)
- `POST /register-new-account` — register a new user
- `GET /` — list users
- `GET /{user_id}` — get a user by ID
- `PUT /update/{user_id}` — update a user
- `DELETE /delete/{user_id}` — delete a user

## Data & Migrations

- `backend/fastAPI/migrate.py` initializes PostgreSQL tables (SQLAlchemy metadata) and initializes MongoDB/Beanie.
- PostgreSQL is used for relational domain models.
- MongoDB is used for document-based models (currently the user document model used by identity flows).

## Development Notes

- The communities module currently contains domain model/policy scaffolding; API routes/services are not fully wired yet.
- The Javalin service is a placeholder and is not started by `start.sh`.
- `start.sh` stops app processes and runs `docker compose down` on exit; Docker volumes are preserved, so local DB data persists between runs.

To remove DB containers **and** volumes manually:

```bash
docker compose down -v
```
