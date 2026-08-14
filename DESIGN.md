# Design System

## Direction

An evidence dossier from Raidex: dark, compact, map-aware, but readable for a long source-completeness report. The physical reference is a field operations board rather than a terminal or magazine.

## Color

- Background: `#0e100e`
- Raised surface: `#151815`
- Data surface: `#191d19`
- Primary text: `#f0eee7`
- Secondary text: `#b8b7ae`
- Muted text: `#8f938a`
- Border: `#353b33`
- Raidex orange: `#ef7f2d`
- Raidex emphasis and partial coverage: `#ef7f2d`
- Complete coordinate coverage: `#8bbd62`
- Missing coordinates: `#db6d5d`

Source identity is communicated by column headings, never by color. The only data colors are green for complete/present, orange for partial/mixed, and red for missing; a visible legend repeats this rule above both comparison tables.

## Typography

- Display and section titles: `Bahnschrift Condensed`, with `Arial Narrow` and `Segoe UI` fallbacks.
- Body: `Segoe UI Variable Text`, `Segoe UI`, Arial, sans-serif.
- Identifiers and coordinates: `Cascadia Mono`, Consolas, monospace.
- Body copy is 16px minimum with a 1.55 line height. Long prose is capped at 72ch.

## Layout

- Content width: 1280px maximum with fluid 24-40px gutters.
- Narrative text remains narrower than data tables.
- The first data surface is a three-column source scoreboard with the same denominator for every source.
- Summary is asymmetric: verdict and limitations dominate; compact evidence totals support them.
- A compact map switch keeps Shoreline, Factory, and Customs reports in one consistent evidence surface.
- Comparison tables are the primary artifact, not decorative cards.
- On narrow screens, rows become labeled data blocks without horizontal page overflow.

## Components

- Evidence badge: full-border compact label with source text and semantic color.
- Summary rail: inline totals separated by rules, not isolated metric cards.
- Source scoreboard: three continuous columns, coverage bars, objective and point counts.
- Comparison tables: sticky headers and filters for quests, objectives, and raw Atlas triggers.
- Method block: ordered pipeline with exact source hashes/build numbers.
- Safety record: before/after filesystem verification and explicit no-write/no-launch statement.
- Finding callout: neutral full-border surface; no colored side stripe.

## Motion

Only filter/sort state transitions and disclosure expansion. Use opacity/transform with an ease-out curve under 180ms. Disable non-essential motion under `prefers-reduced-motion`.
