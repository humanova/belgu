# Design direction

Read-only review of the 2020 bitig.kz mirror informs this: its chrome was a grey rock-texture JPEG with outlined runes, green clip-art icons and tabs. The content (pecked glyphs chalk-white on blue-black basalt with ochre lichen; black-on-white estampage drawings with scale bars) is far better than the chrome. We take the palette from the stones, not from the old UI.

## 1. Name and identity

| Option | Meaning | Note |
|---|---|---|
| **Beŋgü Taš** (pick) | "eternal stone", the inscriptions' own phrase for a memorial stele (*beŋgü taš toqïtdïm*, Kül Tegin) | kk: Мәңгі тас, ru: Вечный камень |
| Taš Bitig | "stone writing" | too close to "Türik Bitig" |
| Kök Taš | "blue/sky stone" | pretty, but not attested as a term |

- Wordmark: `Beŋgü Taš` in Palatino, with the runic form to its right, RTL: 𐰋𐰭𐰏𐰇 : 𐱃𐱁 (U+10C0B 10C2D 10C0F 10C07, U+10C43 10C41). Verify the spelling against the Kül Tegin text in your own data before shipping. ASCII slug / folder / `<title>` fallback: `bengu-tash`.
- Identity line: **"Old Turkic runic inscriptions, line by line: stone, script, reading, translation."**
- Footer, every page: "Texts and images derive from Türik Bitig (bitig.kz), Abai KazNPU; this is an independent, non-affiliated local edition. See Sources." No bitig.kz logo, no reuse of its header art.

## 2. Palette

Dark "basalt" is the default. Light "paper" is the alternate (matches the estampage scans). Ratios are measured against `--bg`.

```css
:root {
  --bg:          #15171b;  /* basalt, slightly blue */
  --bg-raised:   #1d2025;  /* cards, sheet, toolbar */
  --bg-sunken:   #0f1114;  /* lightbox, image wells, footer */
  --line:        #30343c;  /* hairlines (decorative only) */
  --line-ctl:    #6c727e;  /* input/button borders, 3.7:1 */
  --text:        #e7e2d6;  /* bone, 13.9:1 */
  --text-muted:  #aaa497;  /* 7.2:1 */
  --text-faint:  #8b8679;  /* 4.9:1 (4.5 on raised): captions, line nos; never below 13px */
  --rune:        #f3ecda;  /* chalk, 15.2:1: Unicode runic */
  --rune-legacy: #cdbf9f;  /* 9.9:1: bitig-font rendering */
  --ochre:       #d9a45a;  /* accent: links, active, focus, 8.0:1 */
  --kok:         #86b0d1;  /* sky blue: water on map, visited links, info, 7.8:1 */
  --rust:        #d27a58;  /* cinnabar: footnote refs, warnings, 5.7:1 */
  --on-accent:   #15171b;  /* text on ochre buttons, 8.0:1 */
  --img-paper:   #f4f1e8;  /* mat behind drawings/GIFs */
  color-scheme: dark;
}
:root[data-theme="paper"] {
  --bg:#f1ece0; --bg-raised:#f8f5ec; --bg-sunken:#e6e0d1; --line:#d6cfbf; --line-ctl:#8d8676;
  --text:#23211d;        /* 13.6 */  --text-muted:#5c574c; /* 6.1 */  --text-faint:#696356; /* 5.1 */
  --rune:#16140f;        /* 15.6 */  --rune-legacy:#5a4e37; /* 6.9 */
  --ochre:#8a5a14;       /* 5.0 */   --kok:#28608c; /* 5.7 */  --rust:#a4472a; /* 5.1 */
  --on-accent:#f8f5ec; color-scheme: light;
}
```

Rules: ochre is the only interactive colour; kök is informational/geographic; rust is scholarly apparatus (footnotes, lacunae). Never use colour alone for state (active tab also gets a 2px underline, etc.). No pure black, no pure white. Theme: follow `prefers-color-scheme` only if the user has never toggled; default dark otherwise; store in `localStorage`.

## 3. Type

Coverage was checked with CoreText on this machine: **Palatino, Seravek, Menlo, Georgia, Helvetica Neue cover everything** (Kazakh Cyrillic ә ғ қ ң ө ұ ү һ і and ŋ γ ï š č ä ö ü). **Charter and Iowan have Kazakh Cyrillic but lack ŋ. PT Serif/Sans/Mono lack ŋ and γ.** Optima, Avenir Next, Didot, Gill Sans lack Kazakh Cyrillic: do not use.

```css
--f-text:  Charter, "Bitstream Charter", Palatino, Georgia, serif;         /* prose, translations */
--f-trans: Palatino, "Palatino Linotype", "Book Antiqua", Georgia, serif;  /* transcription, headings, wordmark */
--f-ui:    Seravek, "Helvetica Neue", system-ui, sans-serif;               /* nav, labels, tables, tags */
--f-mono:  Menlo, ui-monospace, monospace;                                 /* code points, IDs */
--f-rune:  "Noto Sans Old Turkic", "Bengu Legacy";                         /* @font-face, local files */
```

- Any transcription inside prose must be wrapped (`<i class="tr" lang="otk-Latn">`) so it uses `--f-trans`; otherwise ŋ falls back per glyph inside Charter and looks patched.
- `@font-face` both runic fonts from `/assets/fonts/` with `font-display: block` (a flash of tofu is worse than a blank). Name the bitig font face `Bengu Legacy`, not its original name, to keep the class semantics clear.

Scale (root 100%, fluid):

```css
--step--1: clamp(0.81rem, 0.79rem + 0.10vw, 0.875rem);  /* captions, tags, line numbers */
--step-0:  clamp(1.00rem, 0.96rem + 0.20vw, 1.125rem);  /* body */
--step-1:  clamp(1.15rem, 1.08rem + 0.35vw, 1.35rem);   /* lead, transcription in reader */
--step-2:  clamp(1.35rem, 1.22rem + 0.65vw, 1.75rem);   /* h3, runic in reader */
--step-3:  clamp(1.65rem, 1.40rem + 1.25vw, 2.40rem);   /* h2, object title on mobile */
--step-4:  clamp(2.10rem, 1.60rem + 2.50vw, 3.60rem);   /* h1 */
--step-5:  clamp(2.60rem, 1.60rem + 5.00vw, 5.50rem);   /* home hero runic line only */
```

- Body: `--f-text`, `--step-0`, line-height 1.65, measure `max-width: 66ch`. Kazakh/Russian text runs wider: keep 66ch, do not justify, `hyphens: auto` with correct `lang`.
- Headings: `--f-trans` regular (400), never bold; line-height 1.12; h1 `letter-spacing: -0.01em`. Section eyebrows: `--f-ui`, `--step--1`, uppercase, `letter-spacing: 0.12em`, `--text-faint`.
- UI: `--f-ui` 0.9375rem, weight 400/500. Numbers in tables `font-variant-numeric: tabular-nums`.

**Runic lines**

```css
.rune { font-family: var(--f-rune); color: var(--rune); direction: rtl; unicode-bidi: isolate;
        font-size: var(--step-2); line-height: 1.9; letter-spacing: 0.06em; word-spacing: 0.25em;
        font-feature-settings: "kern"; overflow-wrap: anywhere; text-align: right; }
.rune--legacy { font-family: "Bengu Legacy"; color: var(--rune-legacy); direction: ltr; /* only if the font is visually-ordered; check */
        text-decoration: underline dotted color-mix(in srgb, var(--rune-legacy) 45%, transparent);
        text-underline-offset: 0.45em; text-decoration-thickness: 1px; }
```

- Markup: `<p class="rune" lang="otk" dir="rtl">`. Legacy lines add `class="rune--legacy"`, `aria-label="<transcription>"`, and `user-select: none` plus a copy button that copies the transcription (copying font-encoded Latin garbage is a trap).
- Distinction between the two is three quiet cues, none of them loud: warmer/dimmer colour, a fine dotted underline, and a hollow diamond `◇` in the line-number gutter (filled `◆` is not used; Unicode lines have no mark). One legend line in the reader toolbar: "◇ original font rendering, Unicode mapping uncertain". Never mix the two fonts inside a single line: if any sign in a line is uncertain, the whole line is legacy.
- Word divider `:` gets `color: var(--ochre); opacity: .7` (wrap in `<span class="sep">`), which is the single touch of colour in the script and makes word boundaries scannable.
- Minimum runic size anywhere: 1.25rem. In cards and search results: `--step-1`, single line, clipped with a fade mask at the left (the line end), never an ellipsis.

**Transcription**: `--f-trans` italic, `--step-1`, line-height 1.5, colour `--text`. Editorial marks upright: `[ ]` restorations and `( )` in `--text-faint`; lacuna `…`/`///` in `--rust`. Proper names keep the source's capitals.
**Translations**: `--f-text` roman, `--step-0`, `--text-muted` at rest and `--text` on the hovered/focused line. Each carries `lang`.
**Footnote refs**: not superscript blobs. `<a class="fn">12</a>` rendered as `--f-ui`, 0.72em, `vertical-align: 0.35em`, colour `--rust`, no underline, `padding: 0 .15em`; hit area extended with `::after` to 24px. Desktop ≥1100px: notes sit in a right margin column (sidenotes, `--step--1`, `--text-muted`, 16rem wide), aligned to their ref. Below that: tap opens a popover anchored to the ref; the full list also sits at the end of the Definition. Back-link `↩` on each note.

## 4. Layout

Shell: `--page: min(100% - 2rem, 78rem)`; 12-col grid, gap 1.5rem; spacing scale 4/8/12/16/24/32/48/72/112px. Breakpoints: 360 (min), 720, 1100, 1400. Header 56px (48px on mobile), sticky, `--bg` at 92% + 1px `--line` bottom, no blur.

**Home.** No hero image. Top: Kül Tegin line 1 set huge in runic (`--step-5`, right-aligned, max 3 lines, clipped), its transcription beneath in italic `--step-1`, translation in the UI language beneath that, then the wordmark and identity line. This is the whole pitch: the product is the reader. Below: search field (full width, 56px tall), then the map with 7 regions (see 5), then "Start with" row of 4 landmark objects (Kül Tegin, Bilge Kagan, Tonyukuk, one Yenisei stone) as large cards, then counts strip (`301 objects · 7 regions · 778 dictionary entries`) in `--f-ui`, then credit. Mobile: runic at `--step-4`, map replaced by the region list with counts (map shown below it as a non-interactive figure).

**Region index.** Left 7 cols: the map. Right 5 cols: ordered list of regions, each row = region sigil (one runic letter in a 40px square), name, date span, object count, one-line description. Hovering/focusing a row highlights its map cluster and vice versa. Mobile: list first, map second.

**Region page.** Header: eyebrow "Region", h1, 2-3 sentence intro, mini-map locator (160px) at right. Toolbar: filter text, sort (name / date / lines), view toggle grid/list, checkbox "has photos", "has Unicode text". Grid: `repeat(auto-fill, minmax(17rem, 1fr))`. List view (default on mobile): dense rows, 64px thumb, title, date tag, line count. 301 objects total means no pagination: render all, filter client-side.

**Object page.** The core.
- Header: breadcrumb (Region ›), h1 object name, alt names in `--text-muted`, tag row (region, date, material, lines count), and at right (desktop) the lead photo 4:3, 22rem wide, click opens lightbox. No full-bleed image.
- Sticky section nav under the header (not tabs that hide content; anchored sections on one long page, with scroll-spy): **Text · Description · Images · Data sheet · Other readings · Sources**. On mobile it is a horizontally scrollable strip with a fade at the right edge. Text comes first; the description is second. Sections with no content are omitted, not greyed.
- Description: 66ch column + sidenote column. Images: three sub-groups with counts (Photos / Copies / Sizes). Data sheet: see 6. Other readings: Turkic Academy, Uppsala runiform, each as a collapsible block with source badge. Berlin Turfan photos join Images with their own badge. Sources: per-item list.

**Line-by-line reader (precise).**
Each line is `<li class="ln" id="l12">`, a grid row:

```
desktop ≥1100px                                   | 720–1099px and mobile
[no. 3rem] [ original 1.15fr ] [ translation 1fr ] | [no. 2.25rem] [ single column ]
  12 ◇      runic (RTL, right-aligned)   English…   |  12   runic (right-aligned)
            transcription (italic)                  |       transcription
                                                    |       translation(s)
```

```css
.reader { display: grid; grid-template-columns: 3rem minmax(0,1.15fr) minmax(0,1fr); column-gap: 2rem; }
.ln { display: grid; grid-column: 1 / -1; grid-template-columns: subgrid; padding: 1.1rem 0; border-top: 1px solid var(--line); }
.ln:target, .ln:focus-within { background: var(--bg-raised); box-shadow: -3px 0 0 var(--ochre); }
@media (max-width: 1099px) { .reader { grid-template-columns: 2.25rem minmax(0,1fr); column-gap: .75rem; } .ln__tr { grid-column: 2; margin-top: .6rem; } }
```

- Line number: `--f-ui`, tabular, `--text-faint`, top-aligned to the runic baseline, is a link to `#l12` (click copies the deep link). Side/face headings from the source ("East side", "South side") are sticky sub-headers within the reader, eyebrow style.
- Runic sits flush right in the original column with the transcription flush left beneath it. That zig-zag is intentional and honest (the line starts at the right); the column's shared top rule and the line number tie them together. Do not mirror or left-align runic.
- Translation column: baseline-aligned with the runic row's top, not the transcription. One language shown by default (the UI language).
- Toolbar (sticky at the top of the reader, below the section nav; on mobile a single 44px row, scrollable): three toggle chips **Runic / Transcription / Translation** (at least one must stay on), a translation language segmented control **EN · ҚАЗ · РУС · All**, text-size stepper **A− A+** (scales the reader only, 3 steps), and the ◇ legend. "All" stacks three translations in the translation column, each prefixed by a 2-letter `--f-ui` label in `--text-faint`. State persists in `localStorage`; chips are `<button aria-pressed>`.
- If Translation is off, the original column spans both columns and runic grows to `--step-3`. If Runic and Transcription are off, the translation becomes a 66ch reading column with line numbers as margin numerals: a plain continuous translation.
- Alternative readings for a line: a small `--f-ui` link under the transcription, "2 other readings", expanding in place (`<details>`) to rows of: scholar badge, transcription, translation.
- Word alignment (progressive enhancement only): where runic and transcription have the same count of `:`-separated words, hovering/focusing a word highlights its partner with an ochre underline. If counts differ, do nothing. No tooltips on words.
- Keyboard: `j`/`k` or ↓/↑ move line focus when the reader has focus; `r` `t` `l` toggle the three layers. Document these in a `?` popover.
- Long steles (Kül Tegin has 60+ lines): no virtualisation; `content-visibility: auto; contain-intrinsic-size: auto 9rem` on `.ln`.

**Dictionary.** Two-pane ≥1100px: left 20rem sticky column with filter field and the A–Z rail (letters with no entries dimmed and inert); right, the entry list as a definition list: headword in `--f-trans` italic `--step-1`, runic form if any, gloss in en/kk/ru following the same language control as the reader. Each entry has an anchor; filter is instant, client-side, matching diacritic-insensitively (`s` finds `š`, `n` finds `ŋ`, `g` finds `γ`). Mobile: filter field sticky, A–Z as a horizontally scrollable strip.

**Search.** One field, results grouped by type with counts: Objects, Lines (shows the matched transcription/translation line with the hit marked using `<mark>` styled as ochre underline, not a yellow box; plus runic above if Unicode), Dictionary, Descriptions. Same diacritic folding; also matches Cyrillic. Each line hit links to `object#l12`. Empty state suggests three example queries (`teŋri`, `Kül Tegin`, `тас`). Header search opens the same page with `?q=`; `/` focuses it.

**Signs.** Table grouped: vowels, consonant pairs (back/front shown side by side in one row, which is the script's key idea), syllabic signs, punctuation. Columns: sign (Unicode, `--step-3`), legacy-font form, transcription, code point (`--f-mono`), Unicode name, variants by region (Orkhon/Yenisei), mapping confidence. Mobile: becomes cards in a 2-col grid; tap opens details. A sign is a link to search results for lines containing it.

**Sources & credits.** Top: plain statement of provenance and non-affiliation. Then a filterable table: item, type (reading / translation / photo / copy / drawing), editor/translator, source collection, licence, link to object. Licence is always text, with a badge in addition. Unknown licence is shown as "Rights not stated" in `--rust`; never left blank.

**About.** Single 66ch column: what this is, what changed vs. the original, how the Unicode mapping was derived and what ◇ means, how to cite.

## 5. Motifs, map, gallery, motion

**Texture.** One inline SVG noise, fixed, very faint; nothing else. No rock JPEGs, no bevels, no drop shadows on text.

```css
body::before { content:""; position:fixed; inset:0; pointer-events:none; z-index:0; opacity:.05; mix-blend-mode:overlay;
  background: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='240' height='240'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='.8' numOctaves='3' stitchTiles='stitch'/%3E%3CfeColorMatrix values='0 0 0 0 1  0 0 0 0 1  0 0 0 0 1  0 0 0 .9 0'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)'/%3E%3C/svg%3E"); }
[data-theme="paper"] body::before { opacity:.035; mix-blend-mode:multiply; }
```

Check it at 360px on a real screen: if grain is noticeable as "noise", halve the opacity. It should only stop the flat colour from looking like plastic.

**Dividers.** The script's own word separator. Section breaks are a centred `:` pair drawn as two 4px ochre diamonds stacked 8px apart with 1px `--line` rules running out to each side (`::before/::after` flex lines). Use sparingly: between major sections of the object page and on Home. Region sigils: a single runic letter per region in a 1px `--line-ctl` square, `--f-rune`; the same letter is used on the map, cards and breadcrumbs. Do not invent tamgas or draw pseudo-petroglyphs (deer, wolves, suns).

**Map.** A drawn SVG, roughly 52°E–118°E, 34°N–58°N, plain equirectangular, `viewBox="0 0 1100 440"`. Style like an engraved survey sheet, not a web map:
- No borders, no country fills, no graticule. Land is `--bg`; nothing is drawn where there is nothing.
- Rivers: 1px `--kok` at 70% opacity, round caps: Orkhon, Selenga, Yenisei, Ob, Irtysh, Ili, Chu, Talas, Syr Darya, Tarim. Lakes filled `--kok` at 22% with a 1px stroke: Baikal, Balkhash, Issyk-Kul, Aral, Khövsgöl, Zaysan, Uvs.
- Ranges: short hachure strokes (1px `--text-faint` at 55%, 6-10px long, perpendicular to the ridge line) for Altai, Sayan, Khangai, Tian Shan, Pamir-Alay; no shading, no gradients.
- Labels: rivers/lakes in `--f-trans` italic 11px `--kok`; ranges in `--f-ui` 10px uppercase, `letter-spacing .2em`, `--text-faint`, following the ridge.
- Regions: an ochre ring (r by object count, 10-26px, 1.5px stroke, 12% fill) with the sigil inside and name + count beside it in `--f-ui` 13px. Each is an `<a>` with a 44px minimum target; hover/focus fills to 30% and thickens to 2px. Individual find-spots on region pages: 3px ochre dots, no labels until hover.
- Under 720px the map is a static figure (scrollable horizontally inside its frame if needed, never pinch-zoom JS); the region list is the navigation. Provide a "Label accuracy: approximate" note in the caption.

**Gallery.** Photos: justified-ish grid by CSS only: `display:grid; grid-template-columns: repeat(auto-fill, minmax(11rem,1fr)); gap: .5rem`, tiles `aspect-ratio: 4/3; object-fit: cover`, on `--bg-sunken`. Copies and Sizes are black-on-white line drawings: never crop them, never invert them; show `object-fit: contain` on an `--img-paper` mat with 12px padding and 2px radius, so they read as paper slips laid on stone. Each tile caption: type + number + source badge, `--step--1`. `loading="lazy"`, `decoding="async"`, explicit width/height.
**Lightbox.** `<dialog>` full-viewport, `--bg-sunken` at 97%. Image fit-to-screen; click or `+`/`−` toggles 1×/fit, drag to pan when zoomed (pointer events; no library). Bottom bar: caption, source and licence in full, counter `3 / 14`, "open original". ←/→ and swipe to move, Esc to close, focus trapped and returned to the tile. Drawings keep their paper mat in the lightbox. URL hash updates (`#img-805`) so an image is linkable. No thumbnail strip, no autoplay.

**Motion.** 120ms for colour/opacity on hover and focus; 180ms `cubic-bezier(.2,.7,.2,1)` for dialog/popover fade (opacity only, plus max 8px translate). Nothing on scroll: no parallax, no reveal-on-scroll, no animated counters, no moving grain. `@media (prefers-reduced-motion: reduce) { *,*::before,*::after { animation: none !important; transition: none !important; scroll-behavior: auto !important; } }`. Smooth scroll for in-page anchors only when motion is allowed.

## 6. Components

- **Header.** Left: wordmark (runic part hidden under 480px). Centre/right: Regions, Dictionary, Signs, Sources, About in `--f-ui` 0.9375rem; current page marked with a 2px ochre underline and `aria-current`. Right: search icon-button (expands to a field ≥1100px, 16rem), language switch, theme toggle. Under 720px: nav collapses into a `<details>` sheet below the header; search and language stay visible.
- **Language switch.** Text, not flags: `EN · ҚАЗ · РУС`, segmented, current one in `--text` with underline, others `--text-muted`. Links to the same page in the other language (`/en/…`, `/kk/…`, `/ru/…`), `hreflang` set. The reader's translation-language control is separate from the UI language and says so by position (it lives in the reader toolbar).
- **Search box.** 44px (56px on Home), `--bg-raised`, 1px `--line-ctl`, radius 4px, magnifier at left, `/` hint at right on desktop. Placeholder in `--text-faint`. Focus: 2px ochre outline, offset 2px. Same focus ring everywhere: `:focus-visible { outline: 2px solid var(--ochre); outline-offset: 2px; }`.
- **Cards (object).** `--bg-raised`, 1px `--line`, radius 4px, no shadow. Top: 4:3 thumb (if there is no photo, show the first runic line large on `--bg-sunken` instead of a placeholder icon). Body 16px padding: title `--f-trans` `--step-1`; one line of transcription italic, clipped; tag row. Whole card is one link; hover = border `--line-ctl` and title in ochre. No lift, no scale.
- **Tags.** `--f-ui` `--step--1`, height 24px, padding 0 8px, radius 2px, 1px `--line`, `--text-muted`. Region tag is prefixed by its sigil; date tag by nothing (`8th c.`, `732 CE`); do not colour-code regions. Counts are plain text, not pills.
- **Data sheet.** A `<dl>` rendered as two-column rows (label 11rem, `--f-ui` `--step--1` uppercase `--text-faint`; value `--f-text`), 1px `--line` between rows, no zebra, no outer box. Each value may carry a small source badge at right (bitig / TA / Uppsala / Berlin). Conflicting values from different sources are shown as separate lines under one label, each with its badge; never merged silently. Under 720px labels stack above values.
- **Source/licence badges.** `--f-ui` 11px uppercase `letter-spacing .06em`, 18px high, 1px `--line-ctl`, radius 2px, transparent background: source code (`BITIG`, `TA`, `UPPSALA`, `BBAW`) and licence (`CC BY-SA 4.0`, `© source`, `Rights not stated`). Monochrome; "Rights not stated" in `--rust`. A badge always links to that item's row on Sources.
- **Buttons.** Primary: ochre fill, `--on-accent` text, 40px, radius 4px. Secondary: 1px `--line-ctl`, transparent. Chips (toggles): secondary style, pressed = ochre border + ochre text + `aria-pressed`. All targets ≥ 44px on touch (pad small controls).
- **Links in prose.** `--ochre`, underline 1px at 40% opacity, full on hover; visited unchanged.
- **Tables (Signs, Sources).** `--f-ui`; sticky header row on `--bg`; row hover `--bg-raised`; wrap in `overflow-x:auto` with a right-edge fade under 720px.
- **Empty/error states.** One sentence in `--text-muted`, no illustrations.

## 7. Don'ts

- Don't reuse bitig.kz's name, logo, header art or green icons; credit it in words.
- Don't use rock-photo backgrounds, bevel/emboss "carved" text effects, glows, gold gradients, or faux-ancient display fonts. The runes are the ornament.
- Don't left-align, mirror, justify or letter-space runic beyond 0.06em; don't set it under 1.25rem; don't mix Unicode and legacy glyphs in one line.
- Don't hide which lines are legacy rendering, and don't make the cue loud (no warning icons, no red).
- Don't use PT Serif/PT Sans, Optima, Avenir Next, Didot or Gill Sans for text (missing ŋ γ or Kazakh Cyrillic). Don't bold Palatino headings.
- Don't invert, crop or tint estampage drawings; don't cover photos with gradients or text.
- Don't put content behind tabs that need JS to reach; sections must be anchorable and work with JS off (toggles and search are the only JS-dependent features).
- Don't use flags for languages, colour alone for state, or `--text-faint` under 13px.
- Don't animate on scroll, auto-rotate anything, or add a loading spinner to a local static site.
- Don't show an image, reading or translation anywhere without a reachable source and licence line.
