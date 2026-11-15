---
name: GTMS back office (Laxman & Co)
description: A merchant's account book for buyer demand, supplier sourcing, quotations and orders.
colors:
  rail: "#1f3a2e"
  rail-deep: "#142a20"
  accent: "#d98e04"
  accent-deep: "#b97803"
  thread: "#d98e04"
  ground: "#f4f3ee"
  panel: "#fbfaf6"
  surface: "#ffffff"
  ink: "#1b1f1c"
  ink-2: "#565a55"
  rule: "#dddbd2"
  red-ink: "#b42318"
  green-ink: "#2f7d4a"
  due: "#7a5203"
typography:
  headline:
    fontFamily: "Public Sans, ui-sans-serif, system-ui, sans-serif"
    fontSize: "1.625rem"
    fontWeight: 650
    lineHeight: 1.15
    letterSpacing: "-0.02em"
  title:
    fontFamily: "Public Sans, ui-sans-serif, system-ui, sans-serif"
    fontSize: "1.125rem"
    fontWeight: 600
    lineHeight: 1.55
    letterSpacing: "-0.01em"
  title-sm:
    fontFamily: "Public Sans, ui-sans-serif, system-ui, sans-serif"
    fontSize: "1rem"
    fontWeight: 600
    lineHeight: 1.5
    letterSpacing: "-0.01em"
  figure:
    fontFamily: "Public Sans, ui-sans-serif, system-ui, sans-serif"
    fontSize: "1.25rem"
    fontWeight: 600
    lineHeight: 1.4
    letterSpacing: "-0.01em"
    fontFeature: "tnum"
  body:
    fontFamily: "Public Sans, ui-sans-serif, system-ui, sans-serif"
    fontSize: "0.9375rem"
    fontWeight: 400
    lineHeight: 1.5
    fontFeature: "tnum"
  body-sm:
    fontFamily: "Public Sans, ui-sans-serif, system-ui, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 400
    lineHeight: 1.43
    fontFeature: "tnum"
  label:
    fontFamily: "Public Sans, ui-sans-serif, system-ui, sans-serif"
    fontSize: "0.75rem"
    fontWeight: 600
    lineHeight: 1.33
rounded:
  tag: "4px"
  control: "6px"
  panel: "8px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "12px"
  lg: "16px"
  xl: "24px"
  2xl: "32px"
  3xl: "40px"
components:
  button-primary:
    backgroundColor: "{colors.accent}"
    textColor: "{colors.ink}"
    typography: "{typography.body-sm}"
    rounded: "{rounded.control}"
    padding: "0 16px"
    height: "40px"
  button-primary-hover:
    backgroundColor: "{colors.accent-deep}"
    textColor: "{colors.ink}"
  button-secondary:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    typography: "{typography.body-sm}"
    rounded: "{rounded.control}"
    padding: "0 16px"
    height: "40px"
  button-danger:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.red-ink}"
    typography: "{typography.body-sm}"
    rounded: "{rounded.control}"
    padding: "0 16px"
    height: "40px"
  button-quiet:
    backgroundColor: "{colors.rail}"
    textColor: "{colors.surface}"
    typography: "{typography.body-sm}"
    rounded: "{rounded.control}"
    padding: "0 12px"
    height: "36px"
  input:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    padding: "8px 12px"
    height: "40px"
  panel:
    backgroundColor: "{colors.panel}"
    textColor: "{colors.ink}"
    rounded: "{rounded.panel}"
    padding: "24px"
  balance-item:
    backgroundColor: "{colors.panel}"
    textColor: "{colors.ink}"
    typography: "{typography.figure}"
    padding: "12px 16px"
  balance-item-current:
    backgroundColor: "{colors.surface}"
  tag-red:
    textColor: "{colors.red-ink}"
    typography: "{typography.label}"
    rounded: "{rounded.tag}"
    padding: "2px 6px"
  tag-green:
    textColor: "{colors.green-ink}"
    typography: "{typography.label}"
    rounded: "{rounded.tag}"
    padding: "2px 6px"
  tag-ink:
    textColor: "{colors.ink}"
    typography: "{typography.label}"
    rounded: "{rounded.tag}"
    padding: "2px 6px"
  tag-muted:
    textColor: "{colors.ink-2}"
    typography: "{typography.label}"
    rounded: "{rounded.tag}"
    padding: "2px 6px"
  nav-item:
    backgroundColor: "{colors.rail}"
    textColor: "{colors.surface}"
    typography: "{typography.body-sm}"
    rounded: "{rounded.control}"
    padding: "0 12px"
    height: "36px"
  nav-item-active:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.rail}"
  filter-chip:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    typography: "{typography.body-sm}"
    rounded: "{rounded.control}"
    padding: "0 10px"
    height: "32px"
  filter-chip-active:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.surface}"
---

# Design System: GTMS back office (Laxman & Co)

## Overview

**Creative North Star: "The Bahi-Khata"**

The back office is kept like a merchant's account book. Every working screen opens on its balance (a single ruled line of figures) before any rows are read, and the colour of the ink carries meaning: black for settled or counted, red for open, owed, overdue or internal. A forest-green rail binds the book on the left with a thin amber thread down its edge; the pages are bone paper with flat panels and hairline rules.

The system is light, dense and literal, built for daylight at a desk and glare at a warehouse or mandi on a phone. It is quiet everywhere except where money or attention is needed: amber marks the one primary action on a screen, red ink marks what is open or late, and both stay rare enough to read at a glance. Public Sans is the only face, with tabular figures everywhere so columns of rupees line up.

It refuses the category default of a grey admin with KPI cards and a single blue accent. Tables are plain web tables with hairlines, not imitation ledger paper; the ledger lives in the balance line, the ink colours and the rail, not in skeuomorphic texture.

**Key Characteristics:**
- Balance line first: a full-width strip of linked figures under every working page header.
- Ink means something: red for open/owed/overdue/internal, green for settled, black for counted.
- Forest rail with an amber thread; amber is the action colour, always with dark ink on it.
- Flat paper panels, one hairline, no shadows.
- One sans family, tabular figures, tracking tightened as size grows.

## Colors

A restrained bone-and-ink page bound in forest green, with amber reserved for action and red and green reserved for meaning.

### Primary
- **Ledger Forest** (rail): the navigation rail, the phone header band, the login brand panel, focus outlines, input focus borders and the text colour of the active nav item. It is the binding of the book, never a fill for content.
- **Deep Forest** (rail-deep): the darker binding shade, held for pressed or layered states on the rail.

### Secondary
- **Mandi Amber** (accent): primary buttons (with dark ink on top, 6.7:1), the current balance figure's underline, and tinted notices that call for a fix (`accent` at 10% fill, 50% border). Text selection is amber at 28%.
- **Burnt Amber** (accent-deep): primary button hover (dark ink on it, 4.8:1).
- **Amber Thread** (thread): the same amber used as line, never fill: the 2px rule down the rail's edge, under the phone header band and the login panel, and the 3px double rule above and below the balance line, always at 70% opacity.

### Tertiary
- **Red Ink** (red-ink): open, owed, overdue and internal. Overdue follow-up dates (bold), balance figures that need attention, quotation totals awaiting a buyer, the internal cost-and-margin panel (30% border, 3% fill), error flashes and invalid field borders, low-margin cells, and the destructive button.
- **Green Ink** (green-ink): settled, converted, accepted, active, paid. Success flashes and green tags only.
- **Due Brown** (due): a follow-up that falls today. Sits between ink-2 and red ink in urgency.

### Neutral
- **Bone Ground** (ground): the page background behind everything, and the scrollbar thumb's border.
- **Panel Paper** (panel): panels, balance cells and table containers; one step lighter than ground.
- **White** (surface): inputs, secondary buttons, filter chips, and the hover/current state of rows and balance cells (rows lift to white on hover).
- **Ink** (ink): body text, figures counted in black, active filter chip fill.
- **Muted Ink** (ink-2): secondary text, table headers, labels of balance figures, dates not yet due, placeholders at 70%.
- **Hairline** (rule): every border and divider; between table rows it drops to 70%. Also the 1px gaps that divide balance cells.

### Named Rules
**The Red Ink Rule.** Red means needs money or attention, or is internal. Nothing decorative is red, and nothing open or overdue is shown in any other colour.

**The Dark-On-Amber Rule.** Amber always carries dark ink (`ink`), never white. If white text is wanted, the element is on the rail, not on amber.

**The One Amber Action Rule.** Each page header carries at most one amber button; every other action is a white secondary button.

## Typography

**Display Font:** Public Sans (variable, 100 to 900, self-hosted woff2) with ui-sans-serif, system-ui fallback
**Body Font:** Public Sans
**Label/Mono Font:** none; figures use Public Sans with tabular numerals set on the root

**Character:** A plain, civic grotesque doing accounting work. Hierarchy comes from weight (400 / 500 / 600 / 650) and a tight size ladder, not from a second family.

### Hierarchy
- **Headline** (650, 1.625rem, 1.15, -0.02em): the page title in the sticky header, and the sign-in heading. One per page.
- **Title** (600, 1.125rem): section headings inside detail and form panels ("Lines", "Terms", "Cost and margin").
- **Title Small** (600, 1rem, -0.01em): headings of compact work-queue panels on the Overview.
- **Figure** (600, 1.125rem rising to 1.25rem from 640px, -0.01em, tabular): balance line figures.
- **Body** (400, 0.9375rem, 1.5): the base text size; prose stays inside `max-w-prose`.
- **Body Small** (400 to 600, 0.875rem): table cells, list rows, buttons, field labels (500), nav items. The workhorse size.
- **Label** (600, 0.75rem): table column headers in muted ink, ink tags, sub-lines such as "overdue" under a date. Sentence case, no extra tracking.

### Named Rules
**The Tabular Figures Rule.** Every number on every screen is tabular; amounts right-align in `num` cells and never wrap.

**The Sentence Case Rule.** Headings, labels, table headers and tags are sentence case at normal tracking. The system has no uppercase, letter-spaced label style.

## Layout

From 1024px a fixed 240px forest rail sits on the left with a 2px amber thread on its right edge; content offsets by the rail width. Below 1024px the rail becomes a 56px-high band across the top with the menu in a native disclosure, finished with the same amber thread underneath.

Content sits in a centred column (max 72rem / 1152px) with 16px gutters on phones and 32px from 640px. Every page opens with a sticky translucent header (title, optional breadcrumb and subtitle on the left, actions on the right, wrapping on phones), then the balance line, then panels.

Rhythm is a 4px base: 24px between panels and inside panel bodies, 12px between a heading and its content, 16px inside forms (`space-y-4`), 20px by 16px for compact work-queue panel headers and rows, 40px before the closing "Where things are" index. Detail pages use a 3-column grid (two-thirds main, one-third terms) from 1024px; the Overview uses two equal queues. Tables hide secondary columns progressively (`sm`, `md`) and fold the hidden facts into a sub-line under the first cell on phones, so nothing scrolls sideways at 390px.

## Elevation & Depth

Flat. Depth is tonal: bone ground, a lighter paper panel, and white for the thing under the pointer or the thing that is current. There are no drop shadows anywhere. The only layered material is the sticky page header, a translucent bone (`rgb(243 242 236 / 0.82)` with a 14px blur and 160% saturation) that turns solid ground under `prefers-reduced-transparency`.

### Shadow Vocabulary
- **Focus halo** (`box-shadow: 0 0 0 3px rgb(31 58 46 / 0.14)`): form fields on focus, together with a forest border.
- **Current figure underline** (`box-shadow: inset 0 -3px 0 #d98e04`): the balance cell whose filter is currently applied.

### Named Rules
**The Flat Paper Rule.** Panels are flat paper with one hairline. State is shown by lifting to white, never by a shadow.

## Shapes

Three radii, each tied to a role: 4px for tags, 6px for every control (buttons, inputs, filter chips, nav items, notices, flashes), 8px for panels and empty states. The balance line is square-ended, bounded only by its amber double rules. Empty states use a dashed hairline at panel radius. The only drawn glyph is the disclosure chevron, built from two 2px borders in the current ink that rotates from right to down when opened.

## Components

### Buttons
Tactile and plain: one shape, one height, press feedback on pointer-down.
- **Shape:** gently rounded (6px), minimum 40px high, 16px horizontal padding, 14px semibold text, gap 8px.
- **Primary:** amber with dark ink; hover deepens to burnt amber. One per header.
- **Secondary:** white with a hairline border and ink text; hover darkens the border to muted ink.
- **Danger:** white with red ink text and a 40% red border; hover adds a 5% red wash.
- **Quiet:** for the rail only (sign out): white at 85% on forest, hover adds a 10% white wash. 36px high.
- **Press / Focus:** primary, secondary and danger scale to 0.98 on `:active` over 100ms; focus is a 2px forest outline offset 2px. Disabled at 60% opacity. Under reduced motion the press scale is removed.

### Chips (filters)
- **Style:** status filters above lists: 32px high, 6px radius, white with hairline border and ink text, count in tabular figures at 70% opacity.
- **State:** the active filter inverts to an ink fill with white text; hover on inactive darkens the border to muted ink.

### Ink Tags
Status is written in ink, not painted as a pill.
- **Style:** 12px semibold, 4px radius, 2px by 6px padding; coloured text on a faint tint of the same ink: red at 8%, green at 10%, ink at 6%, muted ink on ink at 5%.
- **Mapping:** red for new, under review, sourcing, sent, negotiation, open, unpaid, partially paid; green for converted, active, accepted, done, paid, delivered, shipped, preferred, primary; muted for lost, inactive, rejected, expired, cancelled, superseded, archived, discarded, on hold; plain ink for anything else (draft).

### Cards / Containers (panels)
- **Corner Style:** 8px.
- **Background:** panel paper on bone ground.
- **Shadow Strategy:** none (see Elevation & Depth).
- **Border:** one hairline.
- **Internal Padding:** 24px for detail and form panels; work-queue panels use a 20px by 16px header row divided by a hairline, and 20px by 12px rows that lift to white on hover.
- **Internal variant:** cost and margin live in a red-ink panel (30% red border, 3% red fill) headed by a red tag reading "Internal, not on the buyer's PDF".

### Inputs / Fields
- **Style:** white, hairline border, 6px radius, 40px minimum height, 8px by 12px padding, 15px text; label above in 14px medium ink, "(optional)" in muted ink at normal weight; hints in 12px muted ink below.
- **Focus:** border turns forest and a 3px forest halo at 14% appears; no outline.
- **Error / Disabled:** `aria-invalid` turns the border red ink and a 14px red message sits below; a form-level red alert sits above the form.
- **Internal fieldsets:** cost inputs in the costing sheet sit in a bone-tinted fieldset whose legend says "(internal)".

### Navigation
- **Style:** forest rail, wordmark in 18px semibold white with a 12px "Back office" line under it. Groups: Work (unlabelled), Records, Coming later, then Settings, with group labels in 12px medium white at 60%.
- **Items:** 36px high, 6px radius, 14px text in white at 90%; hover adds a 10% white wash. The current item inverts to a white fill with semibold forest text. Unbuilt modules are dimmed to 60% with their roadmap week on the right.
- **Mobile:** the rail collapses into a top band with a "Menu" disclosure button (white at 30% border); the same groups render inside it.
- **Footer:** user name and email in white, then a quiet "Sign out" button above a 15% white divider.

### The Balance Line (signature)
A full-width ledger line of three or four linked figures directly under the page header.
- **Structure:** a grid of paper cells separated by 1px hairline gaps, bounded top and bottom by a 3px amber double rule at 70%. Two columns on phones, one row of equal columns from 1024px.
- **Cell:** muted 14px label and a figure (Figure style) in black ink when counted or settled, red ink when open, owed or late. From 640px label and figure sit on one baseline, figure right.
- **Behaviour:** every cell is a link to the filtered records it counts; hover lifts to white; the currently applied filter is white with a 3px amber underline and `aria-current`.

### Ledger Tables
- Plain web tables at 14px: 12px muted semibold headers over a hairline, rows divided by 70% hairlines with 12px padding, last row unruled, footer totals above a hairline. Numbers right-aligned in tabular figures. Rows lift to white on hover. Overdue dates are bold red with an "overdue" sub-line; today's dates are semibold due brown.

### Notices and Flashes
- 6px radius, 10px by 12px padding, 14px text. Success: green ink on 5% green with a 25% green border. Error: red ink on 5% red with a 30% red border. Needs-fixing notice: ink on 10% amber with a 50% amber border. Flashes settle in over 180ms (fade plus 4px drop) on `cubic-bezier(0.16, 1, 0.3, 1)`.

### Costing Sheet Lines
- Quotation lines are numbered by CSS counter ("Line 1", "Line 2") in 14px semibold muted ink and separated by a hairline with 24px above, with no box around each line inside the Lines panel.

## Do's and Don'ts

### Do:
- **Do** open every working list and detail page with the balance line, and make every figure a link to the records it counts.
- **Do** use red ink for anything open, owed, overdue or internal, and green ink only for settled states.
- **Do** put dark ink on amber (6.7:1 at rest, 4.8:1 on hover).
- **Do** keep panels flat: panel paper, one hairline, 8px radius, no shadow.
- **Do** mark every internal cost or margin with the red internal panel or a red "internal" tag.
- **Do** render missing facts as `[TBC]` in muted ink, as a normal state.
- **Do** fold hidden table columns into a sub-line under the first cell on phones rather than scrolling sideways.
- **Do** keep every animation to 100 to 180ms and drop it to near zero under `prefers-reduced-motion`.

### Don't:
- **Don't** put white text on amber.
- **Don't** use colour for decoration: no red or green outside their meanings, no second accent.
- **Don't** build KPI cards; counts belong on the balance line.
- **Don't** draw status as rounded candy pills; use ink tags at 4px radius.
- **Don't** add drop shadows to panels, buttons or menus.
- **Don't** add uppercase, letter-spaced labels or small labels above headings.
- **Don't** style tables as ruled ledger paper; they stay standard web tables with hairlines.
