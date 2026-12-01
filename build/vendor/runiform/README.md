# Uppsala runiform figures (vendored)

Figures shown on the inscription pages of **A Database of Turkic Runiform Inscriptions** (Uppsala University),
<https://www.runiform.lingfil.uu.se/>, for the 23 Uppsala works in the corpus (`works.work_id LIKE 'runiform:%'`).
They are shown on the find pages in an "Uppsala figures" group, with the file-name source, the inscription and the
licence in the caption; the lightbox's ↗ opens the wiki's file page.

- Licence: the wiki's content licence, **CC BY-NC-SA 4.0** (<https://creativecommons.org/licenses/by-nc-sa/4.0/>),
  as stated in the wiki's footer. The file pages carry no further description; each file name names the publication
  the figure comes from (e.g. `Radloff1896LXXIXe` = Radloff 1896, LXXIXe; `Vasil'ev198359e`; `… 3D` = 3D render).
  Captions credit both that publication and the database.
- Fetched by `site/build/fetch_runiform.py` via the wiki's MediaWiki API (`action=parse&prop=images`, then
  `prop=imageinfo`), one request per second. Glyph SVGs and the site logo are skipped. Files wider than 1400 px are
  fetched as the wiki's own 1400 px rendering.
- `manifest.json` (committed) lists for each work and file: the wiki page, file page, original URL, fetched URL,
  original size and SHA-1 (from the wiki), uploader, upload time, fetch time, and SHA-256 of the fetched bytes.
- `files/` holds the fetched bytes and is not committed (about 60 MB of PNG); re-run the fetch script to restore it.
  The build converts each to JPEG (max 1400 px) at `dist/img/runiform/` with a thumbnail at `dist/img/thumb/runiform/`,
  and lists each in `dist/idx/images.json` with its source file page and SHA-256.

Placed here (inside `site/`) rather than `raw/runiform/`, since this edition's build writes only under `site/`.
