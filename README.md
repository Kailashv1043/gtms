# GTMS: Laxman & Co back office

The owner-only management system for Laxman & Co: buyers, enquiries, suppliers,
quotations, sales orders, procurement, shipments, finance and documents. Built
from [`docs/blueprint.md`](docs/blueprint.md).

The public website is a separate project (`D:\Laxman\laxman-and-co`). GTMS will
import its quote requests as enquiries (roadmap week 3).

## Status

Week 1 (foundation) is done:

- Owner sign-in with Argon2 password hashing, CSRF tokens on every form,
  sign-in throttling and an audit log.
- The full database schema for every module (40 tables) as one Alembic migration.
- The admin shell: sidebar, dashboard, read-only settings page, and a
  "planned for week N" page for each module not built yet.
- 28 tests covering sign-in, CSRF, the schema's money and integrity rules,
  and the migrations.

## Stack

FastAPI, SQLAlchemy 2, Alembic, PostgreSQL 17, Jinja2 templates and Tailwind CSS
(built with the standalone binary, so Node isn't needed). Python is managed with uv.

## Setup

Requires PostgreSQL running locally, with a `gtms` role that owns two databases:
`gtms` and `gtms_test`.

```sh
uv sync
cp .env.example .env          # then fill in DATABASE_URL, TEST_DATABASE_URL, SECRET_KEY
uv run alembic upgrade head   # create the schema
uv run gtms seed              # company profile, Incoterms, expense categories
uv run gtms create-owner      # prompts for email, name and password
```

Generate `SECRET_KEY` with `uv run python -c "import secrets; print(secrets.token_hex(48))"`.

## Run

```sh
uv run uvicorn gtms.main:app --reload
```

Then open http://localhost:8000 and sign in.

## Develop

```sh
uv run pytest                 # uses TEST_DATABASE_URL; rebuilds it from the migrations
uv run ruff check . && uv run ruff format .
uv run tailwindcss -i src/gtms/web/static/input.css -o src/gtms/web/static/app.css --minify
```

Rebuild the CSS after changing templates. `app.css` is committed, so the app runs
without a build step.

After changing models, generate a migration and check it before committing:

```sh
uv run alembic revision --autogenerate -m "describe the change"
uv run alembic check
```

## Layout

```
src/gtms/
  main.py           app factory, middleware, routes
  config.py         settings from .env
  db.py             engine, base class, mixins, fk() and enum_column() helpers
  money.py          MONEY/RATE/QUANTITY types and the checked currency() column
  numbering.py      ENQ-2627-0001 style reference numbers per financial year
  auth/  audit/     sign-in, owner role, audit log
  modules/<name>/   one folder per business module (models now; routes later)
  web/              admin routes, sidebar, templates, static files
alembic/            migrations
tests/
```
