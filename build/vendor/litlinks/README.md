# Literature link check (litlinks.json)

A curated subset of an external crawl of the published literature page (`/en/literature/`, 2,359 entries), taken on
2026-11-28 and imported with `build/import_litlinks.py`. The crawl itself (PDF downloads, logs, search results) is not
part of the site; only the following is kept here:

- **add**: links the register does not give, each with its source (`via`) and HTTP status on the check date:
  - OpenAlex records whose title matches the entry with similarity ≥ 0.88 **and** the same year (DOI, open-access PDF,
    or landing page);
  - PDFs linked from the publisher page that the register's own link points to.
  Links that failed (404 or no answer) are left out; 403/429 (refused to a script, fine in a browser) are kept.
- **dead**: the register's own links that did not load when checked. The site shows them struck through, with a
  Wayback Machine lookup next to them.
- **same_work**: groups of entries that are one work (same article transliterated differently, or a register row
  repeated per find); the literature page lists each group once with all its finds.

Not used: shadow-library search results from the crawl. The site links only to publishers, repositories and
open-access copies, and never rehosts the articles.

On the site, added links are dotted-underlined and say on hover that they are not in the register, where they were
found and when they were checked. Entries without any link get library catalogue searches (WorldCat, Google
Scholar, DergiPark for Turkish titles), built in the browser by `site.js`.
