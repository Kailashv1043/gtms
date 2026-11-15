# GTMS — Global Trade Management System

> **Project blueprint** for a product-independent merchant export business: purchasing goods from Indian suppliers and reselling them to international buyers.
>
> **Version:** 1.0 · **Date:** 15 November 2026 · **Status:** Planning / proposed architecture

## 1. Executive Summary

GTMS is a combined public B2B export website and private owner-only management dashboard. It is designed for an Indian merchant exporter who purchases products from domestic suppliers, quotes international buyers, earns a resale margin, and manages the entire order lifecycle.

The initial scope is deliberately product-independent: categories, products, suppliers, enquiries, quotations, sales orders, procurement, shipping, finances and documentation are configurable rather than hard-coded for a single industry.

### Business assumptions

| Topic | Decision |
|---|---|
| Business model | Buy goods from Indian suppliers and resell to international buyers; earn the trading margin |
| Product range | Multiple product categories |
| Primary users | One owner / administrator initially |
| Required coverage | Both sourcing/procurement and international buyer/sales operations |
| Commercial model | RFQ and negotiated quotations; not a conventional fixed-price online checkout |
| Business objective | Run as a manageable secondary-income business with room to grow |

## 2. Product Architecture

Use a **modular monolith** for the first release: a single deployable application with clearly separated business modules, rather than early microservices.

### Logical architecture

```mermaid
flowchart TD
    B[International buyer] --> W[Public B2B website]
    O[Business owner] --> A[Private admin dashboard]
    W --> E[Enquiry / RFQ and catalogue services]
    A --> M[Business modules]
    M --> CRM[CRM and sourcing]
    M --> COM[Quotations and sales]
    M --> OPS[Procurement and shipments]
    M --> FIN[Finance and documents]
    E --> API[Central application services]
    CRM --> API
    COM --> API
    OPS --> API
    FIN --> API
    API --> DB[(PostgreSQL)]
    API --> FS[(Private file storage)]
    API --> EXT[Email / FX / tracking integrations]
```

### Suggested addresses

- `www.company.com` — public website.
- `www.company.com/admin` — authenticated dashboard.
- `www.company.com/portal` — possible future buyer/supplier portal, **not in v1**.
- `api.company.com` — optional; unnecessary if the initial Next.js application provides its own API routes.

### Important boundaries

- Public visitors can browse published products/categories and submit enquiries.
- Only the owner can access supplier costs, sourcing records, internal margin calculations, payment records and operational documents.
- Internal finance fields must be excluded **server-side** from public response schemas and APIs; hiding fields in the interface is not enough.
- The same backend and database connect the public site and private dashboard.

## 3. Functional Modules

### 3.1 Overview dashboard

Show new enquiries, active buyers and orders, pending procurement, upcoming shipment milestones, receivables, payables, expected versus realized profit, overdue follow-ups and other urgent actions. Emphasize **actionable exceptions** over vanity metrics.

### 3.2 Buyer CRM and enquiries

Maintain buyer companies and contacts, country, emails, phones/WhatsApp, addresses, preferred currency, payment terms and relevant tax/registration information.

**RFQ pipeline:** `New → Under Review → Supplier Sourcing → Quotation Sent → Negotiation → Converted / Lost`.

An enquiry may contain several product lines, custom specifications, attachments, quantity requirements and even items that do not yet exist in the product catalogue.

### 3.3 Product catalogue

Support dynamic categories and subcategories, product SKU, title, description, specifications, HS code, unit, MOQ, country of origin, product images, applicable certifications and public visibility. Each product may have **multiple suppliers**.

### 3.4 Supplier management

Store Indian supplier company details, contacts, location, GSTIN/IEC where relevant, products supplied, prices and historical quotes, MOQ, lead times, payment terms, performance notes and documents. Allow comparisons among suppliers for the same item.

### 3.5 Quotation management

Build an **internal landed/export cost estimate** using relevant components such as purchase cost, packaging, inland movement, inspections, handling, freight, insurance, banking charges and other transaction-specific expenses. Apply the desired margin to create an **external buyer quotation**.

Include quantity, currency, Incoterm **and named place**, payment terms, lead time, quotation expiry, revision history and a downloadable PDF. Preserve the underlying price/cost snapshot so later supplier price changes do not silently alter past quotes.

### 3.6 Sales orders

Convert an accepted quotation into a sales order, retaining agreed product lines, prices, currencies, Incoterms, payment and delivery terms. Link the order to procurement, shipments, invoices, payments and documents.

### 3.7 Procurement

Create **one or more supplier purchase orders for one sales order**. For example, a buyer's 1,000-unit order might be sourced as 600 units from Supplier A and 400 from Supplier B. Track PO confirmation, production or dispatch, quality checks, supplier invoices, advances and balances.

### 3.8 Logistics and shipments

Track freight forwarder, mode, container/booking details, transport identifiers, ports, estimated and actual departure/arrival dates, bill of lading or air waybill and shipment status. Support **multiple shipments per sales order** and **consolidation of multiple supplier POs into a shipment**. In a production schema, add shipment line-item quantities to support partial fulfillment reliably.

### 3.9 Finance and profit tracking

Track buyer receivables, supplier payables, recorded expenses, bank fees, partial payments, refunds and adjustments across currencies. Distinguish:

- **Quoted profit** — estimate when preparing a quotation.
- **Expected order profit** — latest anticipated revenue minus forecast costs.
- **Actual realized profit** — supported by invoiced/recognized revenue and actual allocated costs, using a defined accounting policy.
- **Cash position** — actual money collected versus paid; not the same as profit.

Keep the original transaction currency and the recorded exchange-rate snapshot. Do not interpret issuing an invoice as receiving cash.

### 3.10 Document management

Upload and securely link documents to the correct buyer, supplier, enquiry, quote, sales order, PO or shipment. Typical examples are pro forma invoice, commercial invoice, packing list, purchase order, shipping bill, bill of lading, certificate of origin, insurance certificate, inspection certificate and supplier invoice. Use private storage with short-lived authorized download links.

### 3.11 Reporting and analytics

Revenue and margin by period, order, destination country and category; supplier purchasing; receivables and payables aging; expenses; enquiry-to-order conversion; shipment status; and cash requirements.

### 3.12 Settings and security

Company profile, supported currencies, payment terms, Incoterms, number prefixes, notification settings, authentication, audit trails and backups. Plan for future role-based permissions, while keeping only the owner account enabled initially.

## 4. End-to-End Workflows

### 4.1 Enquiry to sale

```mermaid
flowchart LR
    A[Buyer sends RFQ] --> B[Record buyer and enquiry]
    B --> C[Source and compare suppliers]
    C --> D[Build internal cost estimate]
    D --> E[Send versioned quotation]
    E --> F{Buyer accepts?}
    F -->|Revision| D
    F -->|No| G[Mark lost / follow up]
    F -->|Yes| H[Create sales order]
```

### 4.2 Procurement and fulfillment

`Sales order → choose suppliers → create one/multiple purchase orders → confirm terms → procure or manufacture → inspect → pack → prepare export documents → customs/shipping → delivery confirmation`.

A sales order may have several purchase orders and several shipments. Record actual delivered quantities, not only shipment headers.

### 4.3 Finance and closing

Record buyer advances, supplier advances, individual expenses, final supplier payments, buyer balance receipts, and reconciliation. Payment milestones must be configurable per deal; **do not assume a standard 50/50 split**.

Track delivery completion and payment reconciliation as **separate states**. An order is not automatically fully complete just because goods have shipped.

## 5. Initial Data Model

This section describes **logical entities**, not a final migrated Prisma schema. Final design should add constraints, indexes, precise relationships and accounting/allocation rules.

### Identity and access

- `users`: id, name, email (unique), password/auth identity, active flag, created/updated timestamps.
- `roles`, `user_roles`: optional RBAC foundation for later expansion.
- `activity_logs`, `audit_logs`: actor, action, entity, timestamp, safe change metadata.

### Catalogue and suppliers

- `categories`: id, name, slug, description, nullable `parent_id`, active flag.
- `products`: id, category id, SKU, name, description, HS code, unit, MOQ, origin, specifications (JSONB), published/active flags, timestamps.
- `product_images`: product id, storage reference, sort order, alt text.
- `suppliers`: id, company, contacts, address, city/state/country, GSTIN, IEC where applicable, payment terms, notes, status.
- `product_suppliers`: product id, supplier id, quoted purchase price, currency, MOQ, lead time, validity period, preferred flag and quality notes.
- `supplier_documents`: supplier/document associations.
- **Recommended addition:** `supplier_quotations` and `supplier_quote_items` for verifiable price offers, versions and comparison history; avoid overwriting prices in place.

### Buyers and enquiries

- `buyers`: id, company, country, primary contact details, website, billing/shipping addresses, currency, payment terms, status.
- `buyer_contacts`: linked person name, role, email, phone/WhatsApp.
- `enquiries`: id, unique enquiry number, buyer id, source, destination country/port, requested date, status, follow-up date, notes, created at.
- `enquiry_items`: enquiry id, optional catalogue product id, free-text description, quantity, unit, specifications JSONB, target price/currency, attachments.
- `follow_ups`: related entity, owner, due date, status, notes.

### Quotations and sales

- `quotations`: id, unique quote number, enquiry/buyer ids, revision/version, issue and expiration dates, currency, FX snapshot, Incoterm, named place, payment terms, subtotal, charges, discount, total, status, terms and generated PDF reference.
- `quotation_items`: quote id, optional product id, description snapshot, quantity, unit, sales unit price, line total, internal cost snapshot, forecast margin.
- `sales_orders`: id, unique order number, buyer id, accepted quote id, date, currency, FX snapshot, Incoterm, named place, terms, total, fulfillment status, expected/actual delivery dates.
- `sales_order_items`: order id, optional product id, description snapshot, quantity, unit, agreed unit price and line total.

### Procurement and shipments

- `purchase_orders`: id, unique PO number, sales order id, supplier id, order date, currency, total, expected delivery, status, supplier invoice number.
- `purchase_order_items`: PO id, optional product id, description snapshot, quantity, unit, unit cost, total.
- `shipments`: id, unique shipment number, sales order id, forwarder, mode, container/transport details, ports, ETD/ATD/ETA/ATA, tracking and BL/AWB references, status.
- `shipment_purchase_orders`: shipment id, PO id; allows consolidation.
- **Recommended addition:** `shipment_items` mapping shipped quantities to order items and, where necessary, PO items to correctly report split shipments and partial orders.

### Finance and documents

- `payments`: id, related sales order or PO (or future invoice/allocation), direction `RECEIVED`/`PAID`, amount, currency, recorded FX rate/base amount, date, transaction reference, method and status.
- `expenses`: id, related order, category, description, amount/currency, FX rate/base amount, expense date, vendor and receipt.
- `expense_categories`: configurable category codes and labels.
- `documents`: id, type, document number, filename, private storage key, MIME type, version, uploader and timestamp.
- `document_links`: document-to-business-record associations; use strong validation or typed join tables to preserve referential integrity.
- `exchange_rates`: currency pair, observed source, timestamp, rate and relevant snapshot information.
- `notifications`, `company_settings`: alerts and configurable business details.
- **Recommended additions:** `sales_invoices`, `supplier_invoices`, `payment_allocations` and `expense_allocations` to support partial receipts, multiple invoices, and actual cost attribution without ambiguous direct relationships.

### Data integrity rules

1. Use **UUID** primary keys and foreign keys with deliberate delete behavior.
2. Use database **`DECIMAL`/Prisma `Decimal`**, not binary floating-point, for money and rates.
3. Store **ISO 4217 currency codes** on financial records; preserve original amounts plus dated FX snapshots.
4. Snapshot descriptions, quantities, costs and rates when a quotation/order is confirmed.
5. Make quotation acceptance / order creation a **database transaction**.
6. Use unique, human-readable, immutable document and order reference numbers.
7. Validate status transitions on the server and keep an audit history.
8. Use soft deletion or archival for important business records rather than untraceable hard deletion.
9. Add indexes for buyer, supplier, parent order, status, due date and timestamp queries.
10. Keep storage paths and internal cost fields out of unauthorized/public responses.

## 6. Technology Stack

| Layer | Recommended technology | Purpose |
|---|---|---|
| App framework | **Next.js + TypeScript** | Public site, owner dashboard and server-side application logic |
| UI | **Tailwind CSS + shadcn/ui** | Consistent responsive B2B interface |
| Database | **PostgreSQL** | Relational operational data |
| Data access | **Prisma ORM** | Typed schema, migrations and DB queries |
| Managed infrastructure | **Supabase** or equivalent | Hosted PostgreSQL, authentication and private file storage |
| Hosting | **Vercel** or equivalent | Deploy Next.js app |
| Validation/forms | **Zod + React Hook Form** | Input validation and ergonomic forms |
| Tables | **TanStack Table** | Searchable/filterable operational lists |
| Charts | **Recharts** | Dashboard analytics |
| Dates | **date-fns** | Date and milestone calculations |
| Email | **Resend** or equivalent | RFQ/quote/follow-up notifications |
| PDFs | **React PDF** or **PDFKit** | Quotations and invoices |
| Monitoring | **Sentry** | Error monitoring |
| Tests | **Vitest + Playwright** | Business logic and end-to-end validation |

**Implementation principle:** Put cost, FX, margin, invoice and allocation calculations in shared **server-side domain functions**, not duplicated in UI components.

### Suggested repository layout

```text
app/
  (public)/
    page.tsx
    about/
    products/
    services/
    contact/
    request-quote/
  admin/
    dashboard/
    buyers/
    enquiries/
    suppliers/
    products/
    quotations/
    sales-orders/
    procurement/
    shipments/
    finance/
    documents/
    reports/
    settings/
  api/
components/
  ui/
  dashboard/
  forms/
  tables/
  shared/
modules/
  buyers/
  enquiries/
  suppliers/
  products/
  quotations/
  orders/
  procurement/
  shipments/
  finance/
  documents/
lib/
  database/
  auth/
  validations/
  calculations/
  pdf/
  utils/
prisma/
  schema.prisma
  migrations/
public/
tests/
```

## 7. Screen-by-Screen Interface

**Visual direction:** minimal professional B2B SaaS aesthetic, clean off-white main content, deep navy sidebar, restrained blue/green accents, legible status indicators, practical tables and mobile-responsive layouts.

| Screen | Primary capabilities |
|---|---|
| Public home | Business introduction, value proposition, export capabilities, enquiry call-to-action |
| Public catalogue | Browse categories and published products; request quote |
| Public RFQ/contact | Submit product specifications, quantity, destination and contact information |
| Login | Secure owner sign-in |
| Overview | KPIs, deadlines, risk flags, quick actions |
| Buyers | Buyer/contact CRUD, history, order and enquiry links |
| Enquiries | Pipeline/Kanban, detail view, source products, follow-ups |
| Products | Dynamic catalogue, specifications, images and publication control |
| Suppliers | Profiles, product relationships, quote comparisons |
| Quotations | Internal costing sheet, selling price, margin preview, revisions, buyer PDF |
| Sales orders | Accepted terms, items, fulfillment timeline, related records |
| Procurement | Supplier POs, confirmations, lead times and payments |
| Shipments | Consignments, dates, fulfillment quantities and documents |
| Finance | Receivables, payables, receipts, expenses, cash requirements and profit |
| Documents | Private uploads, file versions, entity-linked search |
| Reports | Profitability, conversion, countries, categories and aging |
| Settings | Company details, terms, numbering, auth and notification rules |

Prefer tables for work queues, with a detail page or side panel for deep editing. Use cards mainly for KPIs.

## 8. Development Roadmap

> **Illustrative eight-week part-time sequence, not a guaranteed duration.** Actual effort depends on available hours, quality requirements, and compliance integrations.

| Phase | Focus | Example deliverables |
|---|---|---|
| Week 1 | Foundation | Repository, authentication, PostgreSQL/Prisma schema, layout, environment management |
| Week 2 | Public website | Home, services/about, catalogue, contact and RFQ submission |
| Week 3 | CRM and sourcing | Buyers, enquiries, suppliers, product relationships, comparisons |
| Week 4 | Commercial workflow | Cost calculator, versioned quotes, PDF, convert quote to sales order |
| Week 5 | Procurement and finance | Purchase orders, partial payments, expenses, estimated/actual order economics |
| Week 6 | Logistics and files | Shipment management, split shipments, document storage and order timeline |
| Week 7 | Reporting and follow-ups | Owner dashboard, work queues, reports and email notifications |
| Week 8 | Hardening and release | Security review, automated tests, backups, deployment and production checks |

### Recommended MVP priority

1. Secure admin login and company settings.
2. Public catalogue and RFQ capture.
3. Buyers, products, suppliers, and sourcing comparison.
4. Quotations with internal margin calculator and printable buyer-facing PDF.
5. Accepted quotes, sales orders, supplier POs.
6. Basic shipments, document links, payments, costs and action dashboard.
7. Essential reports and audit logging.

## 9. Acceptance Test Scenarios

1. **Multi-item RFQ:** a buyer requests three different products in one enquiry; each item can be sourced and quoted separately.
2. **Multiple potential suppliers:** a single item has quotations from three suppliers, with clear price validity, lead time and MOQ.
3. **Split sourcing:** one sales order needs two suppliers and generates two POs while remaining a single buyer order.
4. **Split shipping:** one sales order is fulfilled by two shipments, each with correct line quantities, documents and delivery milestones.
5. **Partial settlements:** a buyer pays in three installments; the owner pays multiple supplier installments; outstanding balances remain correct.
6. **Currency correctness:** source-currency amounts and dated exchange rates remain unchanged when market rates move later.
7. **Confidentiality:** public routes never expose supplier prices, costing sheets, internal margins or private document links.
8. **Revision integrity:** sending quotation version 2 does not modify archived version 1 or an already-accepted order.
9. **Shipment versus closure:** a shipped order still shows unpaid balances and pending delivery confirmation when relevant.
10. **Resilience:** invalid status changes, duplicate quote conversions and failed payment saves cannot produce inconsistent records.

## 10. Features Especially Valuable for a Solo Side Business

### Opportunity profitability calculator

Capture expected purchase price, packaging, transport, freight, insurance, taxes/fees as applicable, banking costs, sales price, target margin and **working capital required**. Show assumptions and distinguish estimates from actual expenses.

### Supplier quote comparison

Compare price, currency, validity, available quantity, MOQ, lead time, payment terms, quality requirements and total expected cost.

### Follow-up and action queue

Prominent alerts for unanswered RFQs, expiring quotations, supplier confirmations, upcoming dispatch, missing documents and overdue buyer payments.

### Risk indicators

Flag missing buyer advances, unconfirmed POs, low gross margin, missing export paperwork, overdue receivables and delayed shipments.

### Working-capital view

Show cash collected, cash paid, imminent supplier obligations, expected buyer receipts and the **additional funding gap** under chosen assumptions.

## 11. Explicitly Out of Scope for Version 1

- Warehouse-grade inventory and stock valuation.
- Full accounting, GST-return preparation or tax filing.
- Automated customs declarations or clearance.
- Real-time vessel tracking integrations.
- Buyer and supplier self-service portals.
- Payroll, complex multi-branch organization management.
- AI sourcing, dynamic pricing or autonomous business decisions.

Keep these as potential expansions after the core workflow is dependable.

## 12. Indian Export Compliance Considerations

This business structure may fall under **merchant exporting**, but the exact treatment depends on who buys, owns, invoices and exports the goods. Validate the operating structure with a qualified chartered accountant/export professional and customs adviser before real transactions.

The system should be able to capture and reference, as applicable:

- Importer Exporter Code (**IEC**) and GST registration particulars.
- **AD Code** and relevant bank details for export procedures.
- **HS codes** and country/product-specific restrictions or certifications.
- **Incoterms** with named places and consistent commercial contracts.
- Commercial invoice, packing list, shipping bill, BL/AWB, certificate of origin and other transaction-specific documents.
- Foreign-exchange receipts, banking references and export realization records.

Do not assume every document or requirement applies identically to every product, destination and shipment.

## 13. Next Implementation Artifacts

To move from architecture to development, prepare:

1. **Software Requirements Specification (SRS)** with user stories, detailed screen rules and validation requirements.
2. **Validated Prisma schema** with enums, indexes, foreign keys, line-item allocations and financial precision.
3. **API contract** for admin endpoints and restricted public enquiry/catalogue endpoints.
4. **Page wireframes** for public RFQ, enquiries, quotation calculator, order details, procurement and finance.
5. **Business rule and test specification** for cost buildup, margin, FX, split sourcing, split shipping and payment allocation.
6. **Security/deployment checklist** covering authentication, authorization, private documents, backups, secrets and monitoring.

---

**Guiding principle:** Build the smallest trustworthy system that connects **international buyer demand → Indian supplier sourcing → quotation and margin → purchasing → export shipment → payment reconciliation**. Every module should support this sequence without making the product range or supplier network artificially rigid.
