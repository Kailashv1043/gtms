# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

The owner of Laxman & Co, plus an assistant who enters data: suppliers, supplier offers, follow-ups and enquiries. Laxman & Co is a two-partner LLP (name not yet MCA-confirmed) supplying spices to merchant exporters in India. The owner prices and quotes, decides on suppliers and confirms orders; the assistant keeps the records current. Today there is a single owner login; separate roles are planned (an RBAC table already exists).

## Product Purpose

GTMS is the private back office that connects buyer demand to supplier sourcing to a priced quotation to an order, without spreadsheets. It exists so a part-time, two-person business can answer a quote request quickly, price it with its real landed cost and margin, keep every supplier offer as evidence, and never lose track of a follow-up. Success means: every enquiry has a next step and a date, every quote's margin is known before it is sent, and nothing a buyer sees ever leaks an internal cost.

## Positioning

Built around how an indirect spice supplier actually trades: domestic sales to merchant exporters today (INR, delivered to a warehouse or port in India, no Incoterm), with export to overseas importers as a first-class path for later. Supplier offers are recorded once and never edited, so every price can be traced back to what a supplier actually said, and quotation revisions freeze rather than overwrite.

## Operating Context

- Costing, quoting and supplier comparison happen at a laptop at a desk.
- Checking enquiries, follow-ups and supplier offers happens on a phone on the go, e.g. at a warehouse, a mandi or on a supplier call.
- Inputs arrive by email, WhatsApp, phone and the public website's quote form (imported into GTMS).
- Outputs: a quotation PDF sent to the buyer, and sales orders that will later drive purchase orders, shipments and payments.
- Indian business conventions: INR as the base currency, GST, the April to March financial year (reference numbers like ENQ-2627-0001), and quantities in kg, quintal and MT.

## Capabilities and Constraints

- Built today: buyers and contacts, enquiries (status pipeline and follow-ups), suppliers, product links and offers, offer comparison, products and categories, quotations (costing, margin, revisions, PDF), sales orders, and company settings.
- Planned: purchase orders, payments, expenses and profit (week 5); shipments and documents (week 6); dashboard, reports and notifications (week 7).
- Technical: FastAPI with server-rendered Jinja2 templates, Tailwind v4 built with the standalone CLI, and one small CSP-safe `app.js` (no inline scripts, `default-src 'self'`). Forms must keep working without JavaScript. Form field names, routes and the test suite are contracts.
- Terminology: enquiry (not lead), quotation and revision, supplier offer, sales order, landed cost, margin on selling price, Incoterm with a named place, delivery point.

## Brand Commitments

- Display name: Laxman & Co. The legal name "Laxman & Co LLP" is unconfirmed by MCA and is shown only once entered in Settings.
- Honesty rules come first: nothing is invented. A missing fact is shown as `[TBC]`, never filled with plausible data. Registrations (GSTIN, IEC, FSSAI and others) appear only once actually held. Internal costs, margins and supplier names never appear in buyer-facing output.
- The public website's identity (an indigo, turmeric and paper palette, Public Sans and Young Serif, and the "lot ticket" motif) belongs to the public site. The back office may share or depart from it; that is a design decision, not a commitment.

## Evidence on Hand

- Product records: three launch products imported from the website (turmeric, coriander and fenugreek, whole). Specifications, MOQ and origin are all still `[TBC]`.
- No real buyers, suppliers, prices or photos exist yet. Any data shown in designs is demonstration data and must be labelled as such.
- Blueprint: `docs/blueprint.md`. Website spec: `D:\Laxman\laxman-and-co\docs\website-spec.md`.

## Product Principles

1. Every record shows its next action: a status, a date or a missing fact, never a dead end.
2. Money is shown with its currency and its basis (cost, price, margin), and internal numbers are visibly marked internal.
3. Evidence over memory: offers, revisions and audit history are kept, not overwritten.
4. Fast on the phone for checking, thorough at the desk for pricing.
5. Honest gaps: `[TBC]` is a visible, normal state, not an error.

## Accessibility & Inclusion

WCAG 2.2 AA (contrast, keyboard focus and labelled form controls), the same bar as the public website. Pages must remain usable at phone width (390px) without sideways scrolling.
