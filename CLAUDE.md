# CLAUDE.md: GTMS (Laxman & Co back office)

GTMS is the owner-only back office for Laxman & Co. Read `docs/blueprint.md` for
scope and `README.md` for commands. The public website is a separate project at
`D:\Laxman\laxman-and-co`; don't add public pages here.

## Business facts and honesty

- Display name: Laxman & Co. Intended legal entity: Laxman & Co LLP, a name MCA
  hasn't confirmed yet. Today the business sells domestically to Indian merchant
  exporters (indirect export) and may sell directly to overseas importers later.
  The data model supports both.
- Never invent facts: no registration numbers (GSTIN, IEC, AD code, FSSAI),
  addresses, prices, clients or certifications. Leave unknown fields NULL and
  show `[TBC]` in the UI. Seed data is reference data only (Incoterms, expense
  categories), never sample business records.
- Anything involving GST, export compliance, contracts or privacy wording needs a
  CA or lawyer review. Say so when a task touches it.

## Architecture

- Modular monolith. Each business module lives in `src/gtms/modules/<name>/`,
  with `models.py` plus `service.py` (business rules), `routes.py` and `schemas.py`
  when its roadmap week arrives. Routes call services; calculations (cost, FX,
  margin, allocation) live in services, never in templates.
- Every `/admin` route depends on `require_owner`. Every POST/PUT/PATCH/DELETE
  route depends on `verify_csrf`, and a test enforces it.
- Internal fields (supplier costs, `internal_*`, `unit_cost_base`,
  `cost_breakdown`, `storage_key`) must never appear in anything buyer-facing.
- `main.py` imports `gtms.models` so every table is registered in the running
  app; a new module's models must be added to `gtms/models.py` (tests import it
  too, so a missing import only shows up in the real app).
- Money calculations live in pure functions (see `quotations/costing.py`):
  Decimal with ROUND_HALF_UP, recomputed on the server on save, never in JS.
  Buyer-facing output (the quotation PDF) is built only from buyer-facing
  fields, and a test checks costs and supplier names never appear in it.
- Module routers are registered in `main.py` before `web/admin.py`, whose
  `/admin/{slug}` catch-all serves "planned" pages for unbuilt modules. Inside a
  router, put fixed paths (`/compare`, `/new`) before `/{id}` paths.

## Page patterns (follow the buyers module)

- Forms: a Pydantic schema in `schemas.py`; parse with `web.forms.parse_form`
  (blank becomes None, a missing checkbox becomes False). Business-rule failures
  raise `FormError(field, message)` from the service. On error, re-render with
  status 422 and the submitted values.
- Line items are repeated inputs named `<prefix>_<field>`, read with
  `web.forms.rows`; each row template emits every field so the columns line up.
  New rows come from a `<template>` plus `data-add-row` in `static/app.js`.
- Pages use `web.pages.render`, `redirect` (303) and `flash`. Templates import
  `components/ui.html` `with context`.
- No inline scripts or `onclick`: the CSP is `default-src 'self'`.
- After changing templates or `input.css`, rebuild `app.css` (README, Develop).
  Tailwind only emits classes it finds.

## Data rules (blueprint §5)

- Money is `MONEY` (Numeric 18,4), never float. Every money table has a
  `currency()` column (CHAR(3), checked) or is a line item of one that does.
  Converted amounts carry `fx_rate` + `fx_rate_date`.
- UUID primary keys. Use `fk()`, which requires an explicit delete rule:
  RESTRICT for business records, CASCADE only for owned children.
- Statuses use `enum_column(StrEnum)`; validate transitions in the service.
- Archive with `archived_at`; don't hard-delete business records.
- Quotations and orders snapshot descriptions, prices and costs. A new quotation
  revision is a new row.
- Reference numbers come from `numbering.next_reference()`.
- Write audit entries with `audit.models.record()` in the same transaction.
- Schema changes go through an Alembic migration; `uv run alembic check` must
  pass, and so must `uv run pytest`.
