# Contributing to Belgü

Belgü is a static site. Python scripts in `build/` read the source data and write every page into `dist/`.
You change the scripts, styles or scripts in `src/`, rebuild, and check the result in a browser.

## Setup

1. Clone this repository.
2. Download the build data (`belgu-build-bundle-<date>.zip`) from Zenodo,
   [doi:10.5281/zenodo.24792708](https://doi.org/10.5281/zenodo.24792708) (always the newest version), and unpack it
   in the repository root:

   ```bash
   unzip belgu-build-bundle-2026-12-03.zip
   ```

   This adds `bundle/` (the source data the build reads), `build/.cache/` and `dist/img/` (ready-made images).
   All three are ignored by git. Each source in the bundle keeps its own terms; credit it as the site does.
3. Install [uv](https://docs.astral.sh/uv/).

## Build and preview

```bash
uv run --python 3.12 --with-requirements requirements.txt python build/build.py --public
```

The first build copies the images and takes a few minutes; later builds take about three. Then:

```bash
python3 -m http.server 8765 --directory dist
```

and open <http://localhost:8765/>. Pages use relative links, so any static server works.

The build runs on macOS, Linux and Windows. On macOS it uses `sips` for images; elsewhere it uses Pillow.

## Where things are

| What | Where |
|---|---|
| Page templates and the main build | `build/build.py` |
| Interface text (English, Kazakh, Russian / Turkish) | `build/i18n.py`, `build/i18n_tr.py` |
| Styles and browser scripts | `src/css/`, `src/js/` |
| One record per inscription, from all sources | `build/records.py`, `build/finds.py` |
| bitig.kz pages, matching across sources | `build/bitig_extract.py`, `build/crosslink.py` |
| Images | `build/media.py` |
| Literature corrections | `build/litfix.py`, `build/vendor/reviews/` |
| Offline copy | `build/offline.py` |

## Ground rules

- Never edit `dist/` by hand; it is rewritten on every build.
- The site gives no readings of its own. Texts, readings and translations are shown as their sources print them.
- Every item on a page must stay traceable to its source record and file. Keep the record ids and raw paths the
  build passes along.
- Anything produced by a machine (matching, translation, Unicode conversion) stays labelled as such.
- Check a change in all four languages and on a phone-width screen before opening a pull request.

## Pull requests

Describe what changes for a reader, and add before and after screenshots for anything visible. Keep one change per
pull request.

Changes to the data itself (new sources, corrections to records, new finds) need the full research corpus, which is
not in the bundle. Open an issue describing the correction and its source.

## For the maintainer

A new bundle is made from the full corpus with:

```bash
uv run python site/build/bundle.py export
```

It traces a public build to collect exactly the files it reads and writes `site/offline/belgu-build-bundle-<date>.zip`.
Upload it as a new version of the Zenodo record, so the DOI above keeps pointing to the newest bundle.
