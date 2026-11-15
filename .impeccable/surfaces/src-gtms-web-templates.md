---
version: 1
slug: "src-gtms-web-templates"
primary_target: "src/gtms/web/templates"
related_targets: ["src/gtms/web/static/input.css"]
---

# Surface: GTMS back office (all admin screens)

Scope: the whole owner back office: shell, Overview, enquiries, buyers, suppliers, products, quotations, sales orders, settings and sign-in. Mode: Operate.

Audience and job: the owner prices, quotes and decides at a laptop; an assistant keeps records current; both check follow-ups on a phone on the go. Success means every list answers "what is open, what is owed, what is overdue" before any row is read.

Physical scene: daylight office desk and an outdoor warehouse or mandi on a phone. That forces a light theme with high-contrast ink.

Constraints: routes, form field names and tests are contracts. Forms work without JS. CSP `default-src 'self'` (no inline scripts or styles). `[TBC]` is a normal visible state. Internal cost and margin are always marked internal.

## Direction contract

THESIS: GTMS is kept like a bahi-khata. Every working screen opens on its balance (what is settled in black ink, what is open or owed in red) before the rows, and red ink always means "needs money or attention, or is internal". It refuses the category default of a grey admin with KPI cards and one blue accent.

OWN-WORLD: forest-green rail (#1F3A2E) with a thin amber rule (#D98E04) down its edge; amber is the action colour (primary buttons in dark ink on amber, 6.7:1) and the balance line's double rule; ground bone #F4F3EE, panels #FBFAF6 with #DDDBD2 hairlines; ink #1B1F1C, muted ink #565A55; red ink #B42318 for open/owed/overdue/internal, green ink #2F7D4A for settled/converted/accepted/active. (Palette changed by the user from cloth red + gold to forest + amber after the first build.) Public Sans throughout, tabular figures, tracking set per size. Status as ink tags (coloured text on an 8% tint, 4px radius), never candy pills. Tables are standard web tables, not ruled ledger paper.

STORY: the visitor reads the balance strip, understands what is open and what is late, clicks a red figure to land on exactly those records, and acts.

FIRST VIEWPORT: Overview. Forest rail on the left (wordmark, then grouped nav: Work, Records, and Coming later, dimmed), with a sticky translucent page header (title plus primary action). Directly under it is the balance strip, the signature move: a full-width line of three or four figures. Black ink figures are open enquiries and live quotations; red ink figures are overdue follow-ups and quotations awaiting a reply. They are separated by an amber double rule, and each figure is a link to its filtered list. Below that are two work queues side by side: follow-ups due (the overdue ones first, in red) and quotations awaiting an answer. Module shortcuts sit last.

FORM: the bahi-khata ledger (red cloth-bound merchant account books). This was #1 on my ordered list, offered as "Impeccable's pick". Seed e5a6f49a.

SIGNATURE INTERACTION AND MOTION: balance figures are links that filter the list below; the matching rows are styled to show why they matched. Press feedback starts on pointer-down (scale 0.98, 100ms). Flash messages settle in with a critically damped 180ms fade and slide; disclosures open without bounce. Everything collapses to opacity-only or nothing under `prefers-reduced-motion`. The sticky header is translucent (blur) with a scroll-edge fade and goes solid under `prefers-reduced-transparency`.

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance.
