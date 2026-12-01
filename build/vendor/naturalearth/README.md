# Natural Earth 1:50m (vendored)

Basemap layers for the Belgü map (`site/build/geo.py`), clipped, projected and simplified at build time.

- Source: <https://github.com/nvkelso/natural-earth-vector>, folder `geojson/`
- Commit: `ca96624a56bd078437bca8184e78163e5039ad19` (2022-06-02), fetched 2026-11-27 from
  `https://raw.githubusercontent.com/nvkelso/natural-earth-vector/ca96624a56bd078437bca8184e78163e5039ad19/geojson/<file>`
- Licence: public domain (Natural Earth, <https://www.naturalearthdata.com/about/terms-of-use/>). No permission needed;
  credited on the site's Sources page.

| File | SHA-256 |
|---|---|
| `ne_50m_coastline.geojson` | `271f1c4c1908312bac6b29d158ea1356544beafc129f260005300913aa5ea283` |
| `ne_50m_lakes.geojson` | `d350b75978b26fe839b797c2c529b2fb8f47fb3983c03f4964e36d5df9378a52` |
| `ne_50m_rivers_lake_centerlines.geojson` | `f286e0ce978fde999ca2d7a78c764be08542e19b63cded52b05c12d5173ccc51` |
| `ne_50m_admin_0_boundary_lines_land.geojson` | `2faac4f6b34386f3d21b6e018cf151f241f00e5c936d44dd17d7d9bfb147fa48` |

Placed here (inside `site/`) rather than `raw/naturalearth/`, since this edition's build writes only under `site/`.
`geo.py` looks in both places.
