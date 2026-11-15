# GTMS: Laxman & Co back office

The owner-only management system for Laxman & Co: buyers, enquiries, suppliers,
quotations, sales orders, procurement, shipments, finance and documents. Built
from [`docs/blueprint.md`](docs/blueprint.md).

The public website is a separate project (`D:\Laxman\laxman-and-co`). GTMS
imports its quote requests as enquiries.

## Status

**Week 1 (foundation):** owner sign-in (Argon2, CSRF on every form, throttling,
audit log), the full 40-table schema, and the admin shell.

**Week 3 (CRM and sourcing):**

- **Products and categories:** catalogue with specifications. `gtms import-products`
  seeds it from the website's product files, copying only values the site states.
- **Buyers:** domestic exporters and overseas importers, with contacts (one primary).
- **Suppliers:** current product terms, supplier offers recorded as received
  (prices can't be edited later), and a price comparison per product.
- **Enquiries:** the RFQ pipeline with enforced status rules, line items,
  follow-ups, and a sourcing panel showing every supplier offer per line.
- **Website import:** "Import from website" on the Enquiries page (or
  `gtms import-rfqs`) pulls new quote requests, matches or creates the buyer, and
  never imports the same request twice.

**Week 4 (quotations and sales orders):**

- **Quotations:** a costing sheet per line (supplier offer, purchase price and
  rate, per-unit costs for packaging, transport, inspection, freight, insurance,
  bank charges), with a target margin on the selling price or a price you set.
  Totals and margins are calculated on the server and stored with the revision.
- **Revisions:** sending freezes a revision. Changes become a new revision, and
  the earlier one is marked superseded without being altered.
- **Buyer PDF:** a download built from the frozen revision. It never contains
  cost, margin or supplier data, and carries a draft mark until the company
  details in Settings are complete.
- **Sales orders:** accepting a sent, unexpired quotation creates exactly one
  sales order (row lock plus a unique constraint) and marks the enquiry converted.
- **Settings:** the company profile is editable. Registrations are entered only
  once actually held.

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
uv run gtms import-products "D:\Laxman\laxman-and-co\web\content\products"
```

Generate `SECRET_KEY` with `uv run python -c "import secrets; print(secrets.token_hex(48))"`.

## Run

```sh
uv run uvicorn gtms.main:app --reload --port 8100
```

Then open http://localhost:8100 and sign in. Port 8100 keeps GTMS clear of the
website's API, which uses 8000.

### Importing website quote requests

1. Pick a long random key and set it as `ADMIN_API_KEY` in the website API's `.env`
   (`D:\Laxman\laxman-and-co\api\.env`), then restart that API.
2. In GTMS's `.env`, set `WEBSITE_API_URL` (e.g. `http://localhost:8000`) and
   `WEBSITE_API_KEY` to the same key.
3. Click **Import from website** on the Enquiries page, or run `uv run gtms import-rfqs`.

Imported buyers are created with type "other"; set the right type on the buyer's page.

## Develop

```sh
uv run pytest                 # uses TEST_DATABASE_URL; rebuilds it from the migrations
uv run ruff check . && uv run ruff format .
uv run tailwindcss -i src/gtms/web/static/input.css -o src/gtms/web/static/app.css --minify
```

**Rebuild the CSS after changing templates or `input.css`.** Tailwind only emits
classes it finds in the templates, and `app.css` is committed so the app runs
without a build step.

After changing models, generate a migration and check it before committing:

```sh
uv run alembic revision --autogenerate -m "describe the change"
uv run alembic check
```

## Layout

```
src/gtms/
  main.py           app factory, middleware, router registration
  config.py         settings from .env
  db.py             engine, base class, mixins, fk() and enum_column() helpers
  money.py          MONEY/RATE/QUANTITY types and the checked currency() column
  numbering.py      ENQ-2627-0001 style reference numbers per financial year
  auth/  audit/     sign-in, owner role, audit log
  modules/<name>/   models.py, schemas.py (forms), service.py (rules), routes.py
  web/              forms.py, pages.py, sidebar, templates, static files
alembic/            migrations
tests/
```
