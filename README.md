# Belgü

A catalogue and reading edition of Old Turkic runic inscriptions, live at <https://belgu.org/>, in English, Turkish,
Kazakh and Russian. It brings together 765 inscriptions from the published research and shows every edition side by side:

- 301 objects from **Türik Bitig (bitig.kz)**, from a copy of the site saved in July 2020
- 688 entries from the Turkic Academy's *Türk Bitig Yazıtları Kataloğu*
- 23 inscriptions from Uppsala's runiform database, 87 monuments from the catalogue of runic monuments of Gorno-Altai,
  the Irk Bitig from VATEC and 13 runic manuscripts in the British Library
- 790 finds from a register of runic finds compiled for this edition, and 2,387 references

Belgü is not affiliated with bitig.kz or any of its sources; each is credited wherever it is used. The site gives no
readings of its own, and every displayed item stays traceable to its source record and file (see Traceability below).
The public edition (`--public`) does not copy the Digital Turfan Archive images (the DTA asks for written notice before
publication); those galleries link to the DTA.

## Offline copy

Each [release](../../releases) carries `belgu-offline-<date>.zip`: the whole site as static files that open straight from
disk (unzip, open `index.html`). Made with `build/offline.py --zip` after a public build.

## Build

See [CONTRIBUTING.md](CONTRIBUTING.md) for building from a plain checkout with the build bundle. With the full research
corpus one level above this folder:

```bash
uv run --with-requirements site/requirements.txt python site/build/build.py --public
```

Caches live in `build/.cache/` and thumbnails in `dist/img/`; delete both for a completely fresh build. Preview with
`python3 -m http.server 8765 --directory site/dist` and open <http://localhost:8765/>. Pages use relative links and also
work when served from any folder.

## Deploy

`dist/` is plain static files, so any static host or web server will do. `deploy.sh` builds the public edition and
copies `dist/` there with rsync:

```bash
DEPLOY_TARGET=user@host:/var/www/belgu/ site/deploy.sh
```

Settings can also go in `site/.deploy.env` (git-ignored, sourced by the script): `DEPLOY_TARGET`, `DEPLOY_SSH` (the ssh
command rsync uses, e.g. with `-i <key>`) and an optional `after_deploy` function for host-specific steps such as
emptying a CDN cache. Whatever serves the site should:

- serve `index.html` for directory URLs, and `404.html` for missing pages;
- not publish `img/bbaw/` or `img/thumb/bbaw/` (Digital Turfan Archive images, present only after a non-public build;
  `deploy.sh` leaves them out);
- let `assets/` be cached for long: stylesheets and scripts are linked with `?v=<hash>`.

### Inputs (all read-only)
- `corpus/corpus.sqlite`, opened `mode=ro` (falls back to `immutable=1` when no `-wal` file exists and
  the sandbox cannot create `-shm`): bitig works/lines/dictionary, catalogue, runiform and VATEC records.
- `raw/bitig/scrape_copy/…/bitig.kz/` (HTTrack mirror) and `raw/bitig_wayback/` (+ `_manifest.jsonl`):
  definition, gallery and texts pages re-parsed for prose, footnotes, captions and paginated galleries;
  image files. `hts-log.txt` and `hts-cache/` are never opened (`common.guard`).
- `corpus.sqlite` table `runic_unicode` (Unicode runic for catalogue and runiform lines); `corpus/curation/runic_literature.csv`
  (research register; read when present).
- `raw/bitig/derived/mirror_urlmap.json`, `audit.json`, `external_map.json`; `raw/bbaw_dta/`;
  `raw/turkicacademy/*.pdf` (catalogue photos; written permission).

Nothing outside `site/` is written. `dist/idx/finds.json` lists every find with its coordinates and how they were obtained.

## Layout
| Path | What |
|---|---|
| `build/build.py` | main: pages, search index, image manifest, `MISSING.md` |
| `build/runic.py` | font-encoded runic → Unicode Old Turkic (derived; writes `derived/runic_map.json`; `--check` renders `derived/glyph_check.png`) |
| `build/bitig_extract.py` | re-parses the raw bitig pages the DB points to (+ `curi=` gallery pages) |
| `build/crosslink.py`, `build/crosslinks_manual.json` | bitig ↔ catalogue / runiform / VATEC links (code, name, hand-checked) → `derived/crosslinks.json` |
| `build/media.py` | image copies + thumbnails; catalogue PDF image extraction: each entry bounded by its own pages (stops at the next entry, back matter, a section title or the plates appendix); plates-appendix photos assigned by their caption, with photographer credit; uncertain captions listed in `MISSING.md`, not shown |
| `build/finds.py` | catalogue-only / Uppsala-only finds, their lines (+ `runic_unicode`), literature lists, geocoding |
| `build/records.py` | one uniform record per find (siglum, region, coordinates, lead image, layers) for tables, index, map, search |
| `build/bwpick.py`, `build/lead_override.json` | black-and-white lead image picker (greyscale, paper-white share, contrast, size; shared/blank penalties; ink crop) + manual picks |
| `build/gazetteer.json` | hand-made gazetteer: find-place text → coordinates (site / district / province / country) and region |
| `build/geo.py` | Albers equal-area projection (central meridian 72°E, parallels 38°/56°; frame 14–132°E, 30–67.5°N) and the basemap: Natural Earth 1:50m coastlines, lakes, rivers and land borders when the GeoJSON files are in `raw/naturalearth/` or `build/vendor/naturalearth/`, otherwise the hand-drawn approximate layers (the map says so) |
| `build/i18n.py`, `build/i18n_tr.py` | UI strings en / tr / kk / ru, region texts |
| `src/` | CSS, JS, fonts (Noto Sans Old Turkic, OFL), favicon |
| `design/DIRECTION-2.md` | visual direction ("the catalogue") |
| `derived/` | `runic_map.json`, `crosslinks.json`, `glyph_check.png` |
| `MISSING.md` | generated list of what is missing or uncertain |
| `src/js/map.js` | interactive map: pan/zoom (drag, wheel, pinch, keys), clustering, tooltips, filters, list of finds in view; reads `idx/map-<lang>.json` |
| `dist/` | the built site (`en/`, `tr/`, `kk/`, `ru/`; `assets/`, `img/`, `files/`, `idx/`) |

## URLs
Directory URLs, one `index.html` each, under a language prefix (`en/`, `tr/`, `kk/`, `ru/`):

| URL | Page |
|---|---|
| `en/f/tb-8/` | a find; the key is its Turkic Academy catalogue number (`tb-N`) when it has one |
| `en/f/b-<oid>/` | a bitig.kz object with no catalogue number |
| `en/f/uppsala-<id>/`, `en/f/rf-<id>/` | Uppsala-only finds; literature-only finds from the register (`RF-…`) |
| `en/regions/<slug>/` | a region |
| `en/finds/`, `en/map/`, `en/dictionary/`, `en/signs/`, `en/literature/`, `en/sources/`, `en/about/`, `en/search/` | sections |

Every earlier URL (`o/N.html`, `tb/TB-N.html`, `u/…`, `x/…`, `r/<slug>.html`, `<section>.html`) is a redirect stub
(script + meta refresh + canonical) to its new page; `search.html` keeps its `#q=` hash. The build fails if any output
path matches the server's deny pattern `/(data|tmp|bin|content-controllers|inc|interfaces|storage-controllers|templates|tools)`.

## Map
The map page is a self-contained SVG app (no tile servers, no libraries). Markers: filled = exact coordinates,
translucent = locality, hollow = district or province centre. Finds known only by region or country are not drawn;
they are listed under "No map position". The basemap is Natural Earth 1:50m (public domain, vendored with checksums in
`build/vendor/naturalearth/`); Orkhon, Tuul, Talas, Ili and Chu are missing from that scale and are traced by hand
(`geo.HAND_RIVERS`, approximate). Static maps carry only the basemap inside their own view box.

Full-text PDFs from bitig.kz: the 2020 mirror cut every file over 1 MB at exactly 1,048,576 bytes. The build uses the
full Wayback copy listed in `raw/bitig/derived/truncated_fixes.json` where there is one; otherwise it links the
Wayback Machine and says the full text is not preserved. The build fails if any file in `dist/` is exactly 1,048,576 bytes. Runic is only rendered when the `runic_unicode` mapping is high/medium/shape
confidence and free of U+FFFD and private-use characters; otherwise the line shows the transcription with a note.

## Languages
English, Turkish, Kazakh and Russian (`en/`, `tr/`, `kk/`, `ru/`). UI strings live in `build/i18n.py` (Turkish in
`build/i18n_tr.py`). Content stays in the language its source gives it; Turkish pages use the catalogue's Turkish names and
translations, other content is marked with its language.

## Reader
One reader per find holds every edition: bitig.kz, each linked catalogue entry, Uppsala, VATEC (`multi_reader_html`).
Rows are aligned by line number (by block where the numbering restarts); the runic and the transcription come from a chosen
edition, and up to four translation columns each show a chosen edition and language. A line missing from the chosen
edition shows another edition's text, marked.

## Supplements (site/build/sources/)
Gathered for this edition, facts and links only (no texts or images copied), each with its URL (`build/supplements.py`):
`altai_frankfurt.json` (Runic Monuments of Gorno-Altai, A-numbers, coordinates), `new_finds.json` (finds published
2022–2026), `aydin_bibliography.json` (Aydın, Türk Runik Bibliyografyası supplements I–IV), `manuscripts_3d_commons.json`
(British Library runic manuscripts, 3D models, Wikimedia Commons files shown from Commons with author and licence).

## Uppsala figures (site/build/vendor/runiform/)
The figures on the 23 Uppsala inscription pages (drawings and photos from the publications named in their file names, 3D
renders), CC BY-NC-SA 4.0, fetched by `build/fetch_runiform.py` with a manifest of URLs and hashes (see the folder's README;
the image bytes are not committed). Shown on the find pages as "Uppsala figures" and eligible as the lead image.

## Runic signs (catalogue lines)
Catalogue lines with per-sign tokens (`runic_unicode.extra.tokens`, from `kamcorpus/derived_runic.py`) are shown sign by sign
(`build/glyphs.py`): the line as printed (each glyph drawn from `corpus/derived/runic_glyphs/<family>/<code>.svg`, cropped to its
width and copied to `dist/img/glyphs/`, drawn with a CSS mask from `assets/glyphs.css`), then Unicode Old Turkic with each sign's
value, confidence and evidence on hover or tap (`idx/glyphs.json`, from `corpus/derived/runic_font_map.json`), and a Signs
grid per find (glyph, Unicode letter, value, count; low / medium confidence by colour; details in the same popover). The fonts extracted from the catalogue PDFs (`corpus/derived/runic_fonts/`) are never copied to `dist/`.

## Traceability
- Every reader line carries its `record_id` (`data-rid`, line-number tooltip); alternative readings show theirs.
- Each object page ends with a Sources section: every bitig raw page (path, URL, mirror or Wayback
  timestamp), record id ranges, catalogue entry + PDF page.
- Each image shows source, licence and raw file in the viewer; `dist/idx/images.json` lists all images
  with raw path, provenance (mirror / Wayback timestamp / DTA fetch / PDF page + xref) and licence.

## Runic mapping (summary)
bitig strings are Latin keys of its `turik.ttf` font, stored per image chunk in **visual** order. Each
chunk is reversed and each key mapped by glyph shape to U+10C00–10C48; sound values cross-checked against
the bitig Signs page (tid=20, regional GIF names), the catalogue vol. I/1 sign table (same TurikBitik key
encoding) and runiform's "Glyphs by phonemic value". Lines containing the two signs with disputed values
(`k` ◁, `c` □) are shown in the original font, marked ◇. The stored strings are never altered.

## License

The code (`build/`, `src/js/`, `src/css/`, `deploy.sh`) is under the MIT License, see [LICENSE](LICENSE).
Texts, readings, translations, images and data from the sources stay under their own terms, as credited on the site and
in `dist/idx/images.json`. Vendored files keep their licences: Noto Sans Old Turkic (SIL OFL 1.1, `src/fonts/`), Natural
Earth (public domain, `build/vendor/naturalearth/`), the Uppsala figures (CC BY-NC-SA 4.0, fetched at build time, not
committed).
