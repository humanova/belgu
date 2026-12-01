# Design direction 2: the catalogue

Supersedes the look of DIRECTION.md (kept as history). What survives from it unchanged unless contradicted here: palette logic, runic rules (RTL, right-aligned, never mirrored, ochre `:` dividers), lightbox, focus ring, motion rules, language switch as text, no-JS reachability, "every item has a source and licence line".

What bitig.kz had and v1 lost: the whole section visible as a list at all times, numbered lines, monospace transcription with `:` dividers, a small drawing beside the text, no wasted screen. We take that spirit and none of its chrome.

## 1. Principles

- **A catalogue, not an exhibition.** Every page is an index, a table or a record. No hero, no pitch, no "start with" cards.
- **The index is always on screen.** A persistent left column lists every region and, inside the current region, every find. You never go "back to the list".
- **Everything has an ID and a count.** Sigla (`E-30`, `TB-101`), record ids, line numbers, section numbers, item counts are printed, in monospace, in fixed positions.
- **Small type, tight rhythm, hard alignment.** 13px UI, 28px rows, 1px rules, 2px radius. Columns line up across rows and across pages. Density comes from removing padding, not from adding widgets.
- **Three voices, three faces.** Runic = Noto Sans Old Turkic. Transcription, IDs, numbers, coordinates = monospace. Translation and description prose = serif. All chrome = sans. Never swap them.
- **Drawings lead, photos follow.** The first image of a find is its black-on-white drawing or estampage on a paper slip. Colour photos live in the gallery.
- **Uncertainty is a printed value, not a mood.** Approximate coordinates, low-confidence runic, missing licence: each has one small fixed mark and a legend.
- **No ornament.** No grain, no diamonds, no sigil squares, no serif display headings. The runes and the drawings are the only decoration.

## 2. Tokens

### Type

```css
--f-ui:   "Helvetica Neue", Helvetica, Arial, system-ui, sans-serif;   /* all chrome, tables, headings */
--f-mono: Menlo, "DejaVu Sans Mono", Consolas, ui-monospace, monospace; /* transcription, IDs, numbers, coords */
--f-text: Charter, "Bitstream Charter", Georgia, serif;                 /* translations, description prose only */
--f-rune: "Noto Sans Old Turkic", "Bengu Legacy";
```

Menlo and Helvetica Neue were verified in v1 to cover ŋ γ ï š č and Kazakh Cyrillic. Charter lacks ŋ, so transcription never appears in `--f-text`: inline transcription in prose stays wrapped (`<i class="tr" lang="otk-Latn">`) and is set in `--f-mono`, upright, 0.9em. Palatino and Seravek are retired. No italics for transcription anywhere.

Root stays 16px. Fixed sizes, no `clamp()`:

| Token | px / rem | line-height | Use |
|---|---|---|---|
| `--t-micro` | 11 / 0.6875 | 1.3 | badges, table headers, map labels (uppercase, `letter-spacing .06em`, weight 600) |
| `--t-small` | 12 / 0.75 | 1.4 | captions, index rows, gutter numbers, literature |
| `--t-base` | 13 / 0.8125 | 1.45 | default body: UI, tables, data sheet, transcription (mono) |
| `--t-prose` | 15 / 0.9375 | 1.5 | translations, description (serif) |
| `--t-h2` | 13 / 0.8125 | 1.3 | section heads: sans 700, uppercase, `letter-spacing .06em` |
| `--t-h1` | 20 / 1.25 | 1.2 | page title: sans 600, `letter-spacing -0.005em` |
| `--t-rune` | 22 / 1.375 | 1.55 | runic in reader (`--rscale` steps: 18 / 22 / 28) |
| `--t-rune-s` | 18 / 1.125 | 1.3 | runic in table rows and search hits, one line, fade-clipped at the left |

`body { font: 400 13px/1.45 var(--f-ui); }`. Only two weights: 400 and 600 (700 for h2 only). All numerals `font-variant-numeric: tabular-nums`. Minimum runic size is now 18px. `--text-faint` is allowed at 12px and up; at 11px use `--text-muted`.

### Spacing, widths, grid

- Scale: `2 4 6 8 12 16 24 32` px (`--s1`…`--s8`). Nothing larger exists. Section gap 24, block gap 12, cell padding `4px 8px`, page gutter 16 (12 on mobile).
- Radius: 2px everywhere, 0 on tables and the index. No shadows.
- Row heights: table/index row 28px, toolbar 32px, header 40px, controls 28px (40px touch targets under 720px).
- Shell: `--page: min(100%, 92rem)`, left-aligned content inside, no centred narrow column.

```css
.shell { display: grid; grid-template-columns: 15rem minmax(0,1fr); }           /* index | main */
.shell--object .main { display: grid; grid-template-columns: minmax(0,1fr) 19rem; gap: 0 24px; } /* body | rail */
```

- Prose measure: 68ch max for serif prose; tables and reader use full main width.
- Breakpoints: 360 (min), 720, 1100, 1400. Index column is persistent from 1100; rail from 1100 (below that it moves above the body).

### Colour

Same palette, same roles (ochre = interactive, kök = geographic/info, rust = apparatus/warnings). Changes: two surfaces flattened, texture removed, three tokens added.

```css
:root {                    /* dark, default */
  --bg:#131518; --bg-raised:#1a1d21; --bg-sunken:#0e1012; --line:#2b2f36; --line-ctl:#6c727e;
  --text:#e4dfd3; --text-muted:#aaa497; --text-faint:#8b8679; --rune:#f3ecda; --rune-legacy:#cdbf9f;
  --ochre:#d9a45a; --kok:#86b0d1; --rust:#d27a58; --on-accent:#131518;
  --img-paper:#dcd7ca;     /* paper slip behind drawings; dimmer than v1 so it does not glare */
  --row-hover:#20242a;     /* table/index row hover */
  --sel:#2a2418;           /* current row / :target line background (ochre-tinted) */
}
:root[data-theme="paper"] {
  --bg:#f3efe4; --bg-raised:#faf7ef; --bg-sunken:#e8e2d3; --line:#d3ccbb; --line-ctl:#8d8676;
  --text:#23211d; --text-muted:#5c574c; --text-faint:#696356; --rune:#16140f; --rune-legacy:#5a4e37;
  --ochre:#8a5a14; --kok:#28608c; --rust:#a4472a; --on-accent:#faf7ef;
  --img-paper:#fbf9f3; --row-hover:#ebe5d6; --sel:#efe3c8;
}
```

Delete `body::before` grain. Links in chrome: `--text` with no underline, ochre on hover; links in prose and all IDs that link: ochre, underlined 1px at 40%.

## 3. Pages

### Header (40px, sticky, 1px bottom rule)

`Kam Archive` + the existing runic mark (sans 600 14px + runic 15px) · nav in 13px: **Finds · Map · Dictionary · Signs · Literature · Sources · About** · search field (28px high, 15rem, `/` hint) · `EN ҚАЗ РУС` · theme button (28px square). Current item: `--text` + 2px ochre bottom border. "Regions" is gone from the nav: the left index is the region navigation.

### Left index (15rem, sticky under header, own scroll, `--bg-sunken`, 1px right rule)

- Top: filter input (28px, "Filter 680 finds…"), filters index rows live across all regions.
- Then the region list, one 28px row each: name left, count right in mono `--text-faint`. Order is fixed geographic east to west: Orkhon & Mongolia, Baikal & Lena, Yenisei, Altai, Turfan & Xinjiang, Kazakhstan, Talas, Fergana, Europe (later Caucasus, Anatolia & Syria).
- The current region is expanded (`<details open>`): every find as a 24px row, `siglum` in mono (5.5rem fixed column, `--text-faint`) + short name, truncated with ellipsis, full name in `title`. Current find: `--sel` background + 2px ochre left bar + `aria-current`; it is scrolled into view on load (`scrollIntoView({block:'center'})`).
- Yenisei has ~250 rows: that is correct, do not paginate or group. Sub-areas (Tuva, Khakassia) are 11px uppercase sticky sub-heads inside the list.
- Bottom, 11px: totals by source (`BITIG 301 · TA 378 · UPPSALA 2`).

### Home = "Corpus"

No hero, no big runic line, no tagline block. Top to bottom in the main column:

1. **Title row**: h1 `Old Turkic runic inscriptions` + one 13px muted sentence (the identity line), on one line at desktop.
2. **Stats strip**: one bordered row of cells, each a mono 20px numeral over an 11px uppercase label: finds · with text · lines · with Unicode runic · with drawing · images · literature items · exact coordinates. Cells divided by 1px rules, no cards, no icons.
3. **Map strip**: full main width, aspect 2.4:1, every find a point (see Map). Legend row beneath.
4. **Regions table** (the old region list as a matrix): columns Region · Date span · Finds · With text · Lines · Drawings · Exact / approx. coords · Sources (badges). Totals row at the bottom in 600. Row click = region page.
5. **Longest texts**: a 10-row finds table (standard columns) sorted by line count, headed `LONGEST TEXTS (10 OF 680)` with a link `All finds →`. This replaces "Start with".

### Finds (`/finds/`) and region pages: one template

The table view is the default and only primary view. Region page = the same table pre-filtered, with a header block:

- Header block: breadcrumb-less. h1 region name + mono count; a 2-line muted description (max 68ch) at left; locator map 16rem × 7rem at right showing this region's points only. Height never exceeds 8rem.
- Toolbar (32px, sticky under header): filter input · `has text` `has runic` `has drawing` `exact coords` chips · source chips (`BITIG` `TA` `UPPSALA`) · view switch **Table / Plates** · result count in mono (`106 / 106`).
- **Table columns** (sticky header row, sortable by click on header, sort arrow `▲▼` in mono):

| # | Siglum | (thumb) | Name | Place | Date | Ln | Layers | Img | Coord | Src |
|---|---|---|---|---|---|---|---|---|---|---|
| mono, faint, 2.5rem | mono, 5.5rem | 36×28 | sans 600; second line = first transcription line in mono 12px, faint, 1 line clipped | muted | mono | mono, right | `R T en kk ru` flags | mono, right | `●`/`○` | badges |

  - Row height 44px (two text lines); thumb is the B/W lead on `--img-paper`, `object-fit: contain`. If the find has no drawing, the photo thumb is shown `filter: grayscale(1)` (table thumbnails only; no other image is ever filtered). If no image at all: empty cell, no placeholder.
  - Layers: five fixed mono letters `R T en kk ru` (runic, transcription, translations); present = `--text`, absent = `--line` colour. Always five slots so columns align.
  - Whole row is one link (name is the `<a>`, `::after` covers the row). Hover `--row-hover`. No zebra.
- **Plates view**: a contact sheet of lead drawings, `repeat(auto-fill, minmax(8.5rem, 1fr))`, gap 8, each a paper slip 4:5 with `object-fit: contain`, caption below in two lines: mono siglum, then name (12px, 1 line clipped). Finds without a drawing are omitted from Plates and the count says so (`71 plates of 106 finds`).
- Cards are abolished.

### Object page (find record)

Shell = index | body | rail.

**Head (body column, top):**
- Line 1: mono siglum in ochre (`E-30`) + h1 name, same baseline. Line 2: alt names in other languages, 12px muted, one line clipped.
- **ID strip** directly beneath: one bordered row of key/value cells, wraps as a grid (`repeat(auto-fit, minmax(8.5rem, 1fr))`), each cell = 11px uppercase label over a 13px mono value:
  `SIGLUM E-30` · `TB TB-101` · `BITIG oid 412` · `REGION Yenisei / Tuva` · `DATE 8th–9th c.` · `PLACE Uyuk-Tarlak` · `COORD 51.9321, 94.2105 ●` (or `≈ 51.9, 94.2 ○ district centre`) · `LINES 2` · `MATERIAL sandstone` · `HELD Minusinsk Museum` · `SOURCES` badges. Absent keys are omitted, never shown as "n/a". Coord links to the map with the point selected.
- **Section nav** (32px, sticky): numbered anchors with counts in mono: `1 Text 2` · `2 Description` · `3 Images 14` · `4 Data sheet 25` · `5 Other readings 2` · `6 Literature 9` · `7 Sources 5`. Numbers are stable: a find with no description still shows Text as 1 and Images as 3; missing sections are simply skipped in the nav. Each section starts with an h2 `1 TEXT` on a full-width 1px top rule.

**Rail (19rem, sticky, top aligned with the head):**
- Lead B/W image on a paper slip: width 100%, `max-height: 24rem`, `object-fit: contain`, 8px padding. Click opens the lightbox at that image. Caption 12px: type + number + badge (`Copy 2 of 5 · BITIG`).
- Under it a 4-up strip of the next images (64px squares; photos in colour here, the grayscale rule applies only to table thumbnails) and `All 14 images →`.
- Under it the locator map 19rem × 8rem with this find's point.
- If the find has no image the rail starts with the locator map. If neither, the rail is dropped and the body takes the width.

**1 Text (reader).** Same structure and toggles as v1, re-set dense:

```css
.reader { display:grid; grid-template-columns: 2.5rem minmax(0,1fr) minmax(0,1fr); column-gap: 16px; }
.ln { padding: 6px 0; border-top: 1px solid var(--line); }
.ln:target, .ln:focus-within { background: var(--sel); box-shadow: -2px 0 0 var(--ochre); }
.ln__no { font: 12px/1.9 var(--f-mono); color: var(--text-faint); text-align: right; }
.rune { font-size: var(--t-rune); line-height: 1.55; letter-spacing: .04em; word-spacing: .15em; }
.tr   { font: 13px/1.5 var(--f-mono); margin-top: 2px; }            /* upright, never italic */
.tl   { font: 15px/1.5 var(--f-text); color: var(--text); }
```

- Column 2: runic (flush right) with transcription beneath (flush left). Column 3: translation. `:` dividers stay ochre in runic and become `--text-faint` in transcription.
- Line numbers are zero-padded to the text's width in mono (`01`…`76`) and link to `#l12`. Face headings ("East side") are 11px uppercase sticky rows on `--bg-raised`, with the line range in mono at right (`01–40`).
- Toolbar: one 32px row of 28px controls: `Runic` `Transcr.` `Transl.` chips · `EN ҚАЗ РУС All` · `A− A+` · legend. Not ochre-filled: pressed = `--text` + 1px `--text` border; unpressed = muted + `--line` border.
- **Runic confidence**, one mono mark in the gutter after the number, plus dimmer glyph colour: high = no mark, `--rune`; medium = `~`; low = `?`; shape-matched or legacy font = `◇`; the last three use `--rune-legacy`. Legend in the toolbar, 11px: `~ medium  ? low  ◇ shape-matched`. Turkish translations from the catalogue carry a `TR` label and appear only under "All" or when no en/kk/ru exists.
- Footnotes: rust mono numerals; notes list at the end of the section in 12px, two columns ≥1100px. No sidenote column (the rail owns the margin).
- Short finds (≤ 5 lines) use the same grid; the page simply ends sooner. Do not enlarge anything to fill space.

**2 Description.** Serif 15px, 68ch, paragraphs separated by 8px. **3 Images.** Sub-heads with counts `COPIES 5 · PHOTOS 8 · SIZES 1`, drawings first. Grid `minmax(8.5rem,1fr)`, gap 8; drawings on slips uncropped, photos 4:3 cover; captions 11px mono number + badge. **4 Data sheet.** A real two-column key/value `<table>`: on desktop two such tables side by side (CSS columns: 2, `break-inside: avoid` per row) so 25 catalogue fields fit one screen; key column 11rem, 12px muted sans; value 13px; mono for numeric values and dimensions; source badge right-aligned per row; conflicting values stacked under one key. Turkish field values keep `lang="tr"` and a `TR` micro-label; keys are translated. **5 Other readings.** Each reading is a mini-reader (same grid) under a 28px header row: badge + editor + year. Open by default if ≤ 5 lines, else `<details>`. **6 Literature.** Ordered list, mono `[01]` numerals in a 2.5rem gutter, 12px sans, hanging; author and year in `--text`, title muted; items found in the site bibliography link to it; header shows the count and source badge (`9 · TA`). **7 Sources.** Table: item · type · record id (mono) · raw file path (mono, truncated middle) · licence badge · link.

**Catalogue-only finds (TA / Uppsala without a bitig record):** identical template. Typical shape: head + ID strip, rail with the catalogue line drawing, `1 Text` (often 1–5 lines, transcription + TR translation, runic with confidence marks), `3 Images`, `4 Data sheet`, `6 Literature`, `7 Sources`. No "stub" styling and no notice banner; the `SOURCES` cell and badges already say where it comes from.

### Map (`/map/`, also the home strip and locators)

One drawn SVG, equirectangular with latitude stretched by 1/cos(47°) ≈ 1.47, bounds 14°E–122°E, 32°N–62°N, `viewBox="0 0 1200 500"`. One continuous sheet: Europe is on it, not in an inset (Caucasus and Anatolia will fill the gap).

- Base: land = `--bg`, no borders, no fills. Rivers 1px `--kok` 55%; lakes and seas (add Caspian, Black Sea, Aral) `--kok` 16% fill. **Remove hachures.** Add a graticule every 10° in `--line` with degree labels in mono 10px `--text-faint` along the top and left edges: the frame is a ruler.
- **Points, no region rings.** Exact: filled ochre circle r 2.5. Approximate: hollow circle r 3, 1px ochre stroke, `--bg` fill. Approximate finds sharing one geocoded centre collapse into a single hollow marker with the count beside it in mono 10px; clicking it lists them. Selected/hover: r +1.5 and `--text` stroke; hovering a table or index row highlights its point and vice versa.
- Labels: region names only, 11px uppercase sans `--text-muted` placed beside each cluster with the count in mono. River and lake names 10px `--kok`. No point labels at rest; hover/focus shows a 12px tooltip `E-30 Uyuk-Tarlak`. Named always-on labels for at most 8 landmark finds (Kül Tegin, Bilge Kagan, Tonyukuk, …) in 10px.
- Legend row (11px, below the map): `● exact N   ○ approximate (district or province centre) N   base map drawn approximately`, with real counts from the build.
- `/map/` page: map at full main width, then the finds table below, filtered by a click on a region label. No pan/zoom library; one CSS zoom toggle per region is enough (`viewBox` swap via links: `/map/#yenisei`).

### Literature (site bibliography), Sources, Dictionary, Signs, Search, About

All become tables or definition tables in the 13px system. Literature: Year (mono) · Author · Title · Finds cited (mono count, linking to a filtered finds table); sorted by author, filterable. Dictionary: headword in mono 600, runic 18px, glosses in sans 13px (not serif), 28px rows, A–Z rail kept. Signs: table as v1, sign column 28px. Search results: grouped tables with counts in the group headers; line hits show `siglum : line no` in mono at left. About: the only page that is a single 68ch serif column.

## 4. Components

- **Tables.** `border-collapse: collapse`; header row 11px uppercase 600 `--text-muted`, 1px `--line-ctl` bottom rule, sticky; body rows 1px `--line` bottom rule; cell padding `4px 8px`; numbers right-aligned mono; no outer border, no zebra, no rounded corners; hover `--row-hover`; current `--sel`.
- **ID codes.** Always mono, never broken across lines (`white-space: nowrap`), hyphen exactly as in the source (`E-30`, `TB-101`). A find's display siglum is the first available of: scholarly siglum, `TB-n`, Uppsala id, else `B-{oid}`. In running UI it is `--text-faint`; as the page head and as a link it is ochre. Record ids in Sources are mono 12px with a copy-on-click.
- **Badges** (source, licence, language): 11px uppercase 600, height 16px, padding `0 4px`, 1px `--line-ctl` border, radius 2px, transparent, `--text-muted`. Codes: `BITIG` `TA` `UPPSALA` `BBAW`; `CC BY-SA 4.0`; `RIGHTS NOT STATED` in rust. A badge links to its row on Sources.
- **Tags are abolished.** Date, material and line count are plain cells in the ID strip or table, not pills.
- **Counts.** Plain mono numerals in `--text-faint` directly after the label (`Images 14`), never in a pill or parentheses. Fractions as `71 / 106`.
- **Chips (filters, toggles).** 28px, 12px sans, 1px `--line` border, radius 2px; pressed = `--text` text + `--text` border + `aria-pressed`. Ochre is reserved for links, the current-item bar and focus.
- **Buttons.** One style: the chip. The only filled (ochre) button on the site is the search submit.
- **B/W image frame ("slip").** `background: var(--img-paper); padding: 8px; border-radius: 2px;` image inside with `mix-blend-mode: multiply; object-fit: contain`, so the scan's white ground takes the paper tone and the slip has no visible inner rectangle. Never inverted, never cropped, in either theme. In dark mode the slip is the one light object on the page; that is intended, and `--img-paper` #dcd7ca keeps it from glaring. Photos get no slip: `--bg-sunken` well, no padding.
- **Lead image choice** (for the build's picker and the override list): prefer, in order, a drawing of the inscribed face with legible signs; an estampage; a catalogue line drawing of the whole object; a "sizes" diagram last. Reject scans under 300px on the long side, pages that are mostly white (ink coverage < 3%), and tables/maps. Override file wins.
- **Section head (h2).** `1 TEXT` + count at right in mono, on a 1px `--line-ctl` top rule, 24px above, 8px below.
- **Rows vs cards.** Rows everywhere. The only tile layouts are Plates and the Images grid.
- **Empty states.** One muted 13px sentence.

## 5. Mobile (360px)

- Header 40px: wordmark · search icon · language · theme · `Index` button. Nav links move into the Index drawer.
- Left index becomes a full-height drawer (`<dialog>`, 86vw) opened by `Index`; same content, 40px rows. It is not shown inline.
- Body type stays 13px; serif prose 15px; runic 20px. Gutter 12px. Touch targets 40px (pad rows, not font).
- Stats strip: 2-column grid of cells (4 rows). ID strip: 2-column grid.
- Finds table collapses to a 3-column row grid: thumb 44px · [siglum mono + name / place · date, 12px muted] · [lines mono + coord mark]. Layers, Img, Src columns hidden. Table header replaced by a `Sort` select in the toolbar; filter chips scroll horizontally in one row.
- Object page order: head → ID strip → lead slip (full width, `max-height: 14rem`) → section nav (scrolls horizontally, sticky) → sections. Locator map moves into the Data sheet section.
- Reader: `grid-template-columns: 2rem minmax(0,1fr)`; runic, then transcription, then translation stacked in column 2; row padding 8px. Toolbar one scrollable 40px row.
- Data sheet: single column, key above value (11px uppercase label, 13px value). Literature numerals shrink to a 2rem gutter.
- Maps: static, horizontally scrollable inside their frame at 720px content width, initial scroll centred on the densest region (Yenisei–Orkhon); points r 3.5/4; tapping a point opens a one-line caption under the map instead of a tooltip.
- Nothing scrolls horizontally except the map frame, the chip row and the section nav.

## 6. Don'ts

- Don't bring back a hero, oversized runic, serif display headings, cards, pills, sigil squares, diamond dividers or grain.
- Don't use font sizes outside the table in §2, padding outside the spacing scale, radius above 2px, or any shadow.
- Don't set transcription in italics or in serif; don't set translations in mono; don't set IDs or numbers in anything but mono.
- Don't hide the index behind a click on desktop, paginate a region, or group finds into "load more".
- Don't show "n/a", "unknown" or empty labelled cells; omit the key. The exceptions are licence (`RIGHTS NOT STATED`) and coordinates (`○ approximate` always stated).
- Don't draw an approximate point like an exact one, and don't jitter approximate points to fake spread.
- Don't invert, crop, tint or auto-level drawings; don't grayscale any photo larger than a table thumbnail; don't use a photo as lead when a usable drawing exists.
- Don't fill short finds with whitespace, enlarged type or placeholder blocks.
- Don't add stub banners to catalogue-only finds or style them as second-class.
- Don't use ochre for fills, pressed states or decoration: links, the current-item bar, focus, map points, `:` dividers only.
- Don't add icons where a word or a code fits; don't use flags, emoji or illustration.
- Don't reuse bitig.kz chrome (texture, green icons, logo); credit it in words on every page footer as before.
