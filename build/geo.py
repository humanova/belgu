"""Basemap and projection for the site's maps.

Projection: Albers equal-area conic (sphere), central meridian 72°E, standard parallels 38°N and 56°N, covering
14–126°E, 30–64°N (the Danube to the Lena). All map coordinates (basemap, markers, view boxes) are projected here
and scaled to SVG units (width W).

Basemap layers: Natural Earth 1:50m (public domain) coastlines, lakes, rivers and land borders when the GeoJSON files
are present in raw/naturalearth/ or site/build/vendor/naturalearth/ (clipped, projected and simplified at build time;
nothing is fetched at run time). Without them, a hand-drawn approximation of rivers and lakes is used and the map is
labelled approximate.
"""
from __future__ import annotations

import json
import math
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
NE_DIRS = [HERE.parent.parent / "raw" / "naturalearth", HERE / "vendor" / "naturalearth"]

LON_MIN, LON_MAX, LAT_MIN, LAT_MAX = 14.0, 132.0, 30.0, 67.5
_LON0, _P1, _P2, _LAT0 = math.radians(72), math.radians(38), math.radians(56), math.radians(46)
_N = (math.sin(_P1) + math.sin(_P2)) / 2
_C = math.cos(_P1) ** 2 + 2 * _N * math.sin(_P1)
_RHO0 = math.sqrt(_C - 2 * _N * math.sin(_LAT0)) / _N


def _albers(lon, lat):
    la, ph = math.radians(lon), math.radians(lat)
    rho = math.sqrt(_C - 2 * _N * math.sin(ph)) / _N
    th = _N * (la - _LON0)
    return rho * math.sin(th), _RHO0 - rho * math.cos(th)


def _frame():
    pts = [_albers(lon, lat) for lon in [LON_MIN + i * (LON_MAX - LON_MIN) / 60 for i in range(61)] for lat in (LAT_MIN, LAT_MAX)]
    pts += [_albers(lon, lat) for lon in (LON_MIN, LON_MAX) for lat in [LAT_MIN + i * (LAT_MAX - LAT_MIN) / 30 for i in range(31)]]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return min(xs), max(xs), min(ys), max(ys)


_X0, _X1, _Y0, _Y1 = _frame()
W = 1200
_S = W / (_X1 - _X0)
H = round((_Y1 - _Y0) * _S)


def xy(lon, lat):
    x, y = _albers(lon, lat)
    return (x - _X0) * _S, (_Y1 - y) * _S


# ------------------------------------------------------------------ hand-drawn fallback layers (approximate)
RIVERS = {
    "Orkhon": [(101.4, 46.7), (102.2, 47.1), (102.8, 47.6), (103.5, 48.5), (104.3, 49.6), (105.6, 50.2), (106.1, 50.3)],
    "Selenga": [(98.3, 49.4), (100.0, 49.6), (102.0, 49.4), (103.8, 49.8), (106.1, 50.3), (106.6, 51.3), (106.3, 52.0), (106.6, 52.4)],
    "Tuul": [(108.2, 47.8), (107.0, 47.9), (105.5, 47.9), (104.4, 48.4), (103.9, 48.9)],
    "Kerulen": [(108.6, 48.4), (110.5, 47.6), (113.0, 47.4), (115.5, 48.2), (117.5, 48.9)],
    "Yenisei": [(98.6, 51.4), (96.5, 51.5), (94.5, 51.7), (93.4, 51.6), (92.3, 51.2), (91.6, 51.7), (91.4, 52.8), (91.7, 53.7),
                (92.0, 54.6), (92.9, 56.0), (93.2, 57.0), (93.0, 58.0), (92.4, 60.0), (90.0, 62.0), (88.0, 64.0)],
    "Abakan": [(88.8, 51.9), (90.0, 52.7), (91.4, 53.7)],
    "Katun": [(86.6, 49.8), (86.2, 51.0), (85.8, 51.9), (85.2, 52.5)],
    "Ob": [(87.4, 51.5), (86.2, 52.2), (85.2, 52.5), (83.8, 53.3), (83.0, 54.6), (83.9, 55.8), (85.0, 56.8), (86.2, 58.0), (82.0, 60.5),
           (77.0, 61.0), (72.0, 61.0), (69.0, 62.0)],
    "Irtysh": [(89.2, 47.2), (87.5, 47.3), (86.0, 47.6), (84.6, 47.9), (83.6, 48.5), (82.6, 49.9), (80.3, 50.4), (78.5, 51.5),
               (77.0, 52.3), (75.2, 53.8), (73.4, 54.9), (72.6, 56.3), (70.8, 58.0), (69.0, 61.0)],
    "Ili": [(82.8, 43.9), (80.4, 43.9), (78.2, 43.8), (76.8, 44.2), (75.4, 45.2), (74.6, 45.9)],
    "Chu": [(75.8, 42.5), (74.5, 42.9), (73.2, 43.5), (71.4, 44.4), (69.4, 45.3)],
    "Talas": [(73.6, 42.3), (72.3, 42.5), (71.4, 42.9), (70.6, 43.5)],
    "Syr Darya": [(72.8, 40.9), (71.0, 40.8), (69.4, 40.4), (68.8, 41.2), (67.6, 42.4), (66.1, 44.2), (64.4, 45.2), (61.6, 46.1)],
    "Amu Darya": [(70.6, 37.2), (68.2, 37.1), (65.6, 37.6), (63.9, 39.0), (62.1, 40.6), (60.4, 42.3), (59.6, 43.6)],
    "Volga": [(33.0, 57.0), (36.5, 57.4), (40.0, 57.6), (44.0, 56.3), (47.0, 56.0), (49.0, 55.5), (49.4, 53.2), (47.5, 51.9),
              (46.0, 51.5), (45.0, 50.0), (44.6, 48.7), (46.4, 47.6), (47.9, 46.4)],
    "Kama": [(53.0, 58.5), (55.5, 58.0), (54.5, 56.4), (52.0, 56.0), (49.4, 55.4)],
    "Ural": [(59.2, 54.4), (58.6, 51.8), (55.1, 51.8), (51.4, 51.2), (51.6, 49.0), (51.9, 47.1)],
    "Don": [(38.2, 53.9), (39.2, 52.0), (40.2, 50.1), (42.0, 49.4), (43.0, 48.2), (40.4, 47.6), (39.3, 47.1)],
    "Dnieper": [(33.0, 55.6), (30.6, 54.2), (30.5, 52.0), (30.5, 50.4), (32.6, 49.2), (35.1, 47.8), (33.5, 46.8), (32.4, 46.5)],
    "Danube": [(16.4, 48.2), (18.9, 47.8), (18.9, 46.0), (20.3, 45.3), (22.5, 44.6), (24.0, 43.7), (26.2, 44.1), (28.0, 44.7), (28.2, 45.4),
               (29.6, 45.2)],
    "Tisza": [(23.4, 48.1), (21.5, 48.2), (20.2, 47.0), (20.1, 46.2), (20.3, 45.3)],
    "Lena": [(108.0, 53.6), (107.0, 54.6), (106.0, 55.4), (105.0, 56.6), (106.4, 57.8), (108.6, 58.7), (111.0, 59.6), (114.0, 60.0),
             (117.0, 60.4), (120.0, 61.2), (124.0, 62.0)],
    "Angara": [(104.3, 51.9), (103.9, 52.6), (102.5, 54.4), (101.6, 56.3), (101.0, 57.6), (98.0, 58.2), (95.0, 58.3), (93.0, 58.1)],
    "Tarim": [(76.4, 39.6), (79.2, 40.6), (82.5, 41.1), (85.5, 41.0), (87.6, 40.4), (88.8, 40.0)],
    "Euphrates": [(38.4, 39.0), (38.8, 37.5), (38.2, 36.6), (39.0, 35.9), (40.2, 35.2), (41.3, 34.4), (43.0, 33.2), (44.4, 32.3)],
}
LAKES = {
    "Baikal": [(103.8, 51.5), (104.6, 51.6), (105.8, 52.1), (107.2, 52.7), (108.3, 53.4), (109.4, 54.4), (109.9, 55.6), (109.4, 55.8),
               (108.7, 55.2), (107.9, 54.2), (106.6, 53.4), (105.3, 52.6), (104.1, 51.9)],
    "Khövsgöl": [(100.2, 50.4), (100.6, 50.6), (100.7, 51.5), (100.4, 51.7), (100.2, 51.2)],
    "Uvs": [(92.2, 50.3), (92.8, 50.55), (93.4, 50.35), (92.8, 50.1)],
    "Zaysan": [(83.4, 48.0), (84.1, 48.15), (84.8, 47.95), (84.1, 47.85)],
    "Balkhash": [(73.5, 46.6), (74.3, 47.0), (75.2, 46.8), (76.4, 46.5), (77.6, 46.4), (78.8, 46.3), (79.3, 46.7), (78.8, 46.5),
                 (77.6, 46.6), (76.4, 46.7), (75.2, 47.0), (74.3, 46.4)],
    "Issyk-Kul": [(76.2, 42.4), (77.2, 42.75), (78.4, 42.5), (77.6, 42.2), (76.6, 42.15)],
    "Aral": [(58.6, 45.2), (59.6, 46.6), (61.0, 46.7), (61.6, 45.6), (61.0, 44.2), (59.6, 43.8), (58.8, 44.3)],
    "Caspian": [(47.8, 46.2), (49.2, 46.6), (51.0, 47.0), (53.0, 46.9), (53.2, 45.5), (52.6, 44.8), (51.3, 44.3), (51.2, 43.5), (52.3, 42.0),
                (52.9, 41.0), (52.8, 40.0), (53.9, 39.0), (53.9, 37.4), (52.0, 36.8), (50.3, 37.2), (49.0, 37.6), (48.9, 38.6), (49.4, 39.6),
                (49.6, 40.4), (48.6, 41.8), (47.6, 42.9), (47.2, 44.0), (46.8, 44.8), (47.0, 45.6)],
    "Black Sea": [(28.0, 41.3), (28.6, 43.4), (29.6, 45.2), (30.8, 46.5), (32.5, 46.1), (33.6, 44.5), (35.4, 45.0), (36.5, 45.2),
                  (37.4, 44.6), (39.0, 44.0), (41.6, 41.6), (40.0, 41.0), (37.0, 41.2), (35.0, 42.0), (33.3, 42.0), (31.0, 41.1), (29.1, 41.2)],
    "Azov": [(35.0, 45.4), (35.6, 46.2), (37.5, 47.1), (39.2, 47.2), (38.5, 46.6), (37.9, 46.0), (36.7, 45.4)],
}
STILL_WATER = {"Baikal", "Balkhash", "Issyk-Kul", "Aral", "Khövsgöl", "Caspian", "Black Sea"}
WATER_LABELS = {"Orkhon": (102.4, 46.9), "Selenga": (99.8, 49.95), "Yenisei": (92.2, 55.4), "Irtysh": (80.8, 51.0), "Ob": (83.2, 55.6),
                "Ili": (79.6, 44.3), "Syr Darya": (65.4, 44.0), "Talas": (70.2, 43.9), "Tarim": (81.6, 40.6), "Volga": (46.2, 52.6),
                "Danube": (21.4, 44.3), "Dnieper": (31.0, 51.4), "Don": (40.6, 50.7), "Lena": (110.6, 58.6), "Angara": (97.2, 57.8),
                "Euphrates": (40.6, 34.6), "Baikal": (110.3, 54.0), "Balkhash": (76.0, 47.4), "Issyk-Kul": (77.3, 43.0),
                "Aral": (58.0, 47.2), "Khövsgöl": (101.0, 51.9), "Caspian": (49.3, 41.5), "Black Sea": (31.8, 43.2)}


# ------------------------------------------------------------------ Natural Earth (when present)
def _ne_file(name):
    name = name.split("#", 1)[0]
    for d in NE_DIRS:
        p = d / f"{name}.geojson"
        if p.exists():
            return p
    return None


def has_natural_earth():
    return _ne_file("ne_50m_coastline") is not None


def _simplify(pts, tol):
    if len(pts) < 3:
        return pts
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        a, b = stack.pop()
        ax, ay = pts[a]
        bx, by = pts[b]
        dx, dy = bx - ax, by - ay
        nrm = math.hypot(dx, dy) or 1e-9
        best, bi = -1.0, -1
        for i in range(a + 1, b):
            px, py = pts[i]
            d = abs(dy * px - dx * py + bx * ay - by * ax) / nrm
            if d > best:
                best, bi = d, i
        if best > tol:
            keep[bi] = True
            stack += [(a, bi), (bi, b)]
    return [p for p, k in zip(pts, keep) if k]


def _lines(geom):
    t, c = geom["type"], geom["coordinates"]
    if t == "LineString":
        return [c]
    if t == "MultiLineString":
        return c
    if t == "Polygon":
        return c[:1]
    if t == "MultiPolygon":
        return [p[0] for p in c]
    return []


MAJOR_RIVERS = {"Yenisey", "Verkhniy Yenisey", "Kyzyl-Khem", "Selenge (Selenga)", "Irtysh", "Ertis", "Ertix", "Ob", "Volga", "Syr Darya",
                "Amu  Darya", "Tarim", "Lena", "Angara", "Danube", "Donau", "Dnipro", "Dnepre", "Don", "Euphrates", "Firat", "Al Furat", "Naryn"}
# rivers missing from Natural Earth 1:50m that the finds sit on: traced by hand (approximate) and drawn as major rivers
HAND_RIVERS = ("Orkhon", "Tuul", "Talas", "Ili", "Chu")


def _feature_class(layer, props):
    if layer != "ne_50m_rivers_lake_centerlines":
        return ""
    if props.get("name") in MAJOR_RIVERS:
        return "major"
    return "minor" if (props.get("scalerank") or 0) >= 6 else ""


def _ne_lines(name, closed=False):
    """Projected point lists of one Natural Earth layer, cut to the frame (plus a margin). Rings stay whole."""
    key = ("ne", name)
    if key in _CACHE:
        return _CACHE[key]
    p = _ne_file(name)
    out = []
    pad = 3.0
    inside = lambda lon, lat: LON_MIN - pad <= lon <= LON_MAX + pad and LAT_MIN - pad <= lat <= LAT_MAX + pad
    inland = name.endswith("#inland")
    for ftr in (json.loads(p.read_text(encoding="utf-8"))["features"] if p else []):
        cls = _feature_class(name, ftr.get("properties") or {})
        for line in _lines(ftr["geometry"]):
            pts = []
            for pt in line:                       # drop repeated vertices
                if not pts or pts[-1] != (pt[0], pt[1]):
                    pts.append((pt[0], pt[1]))
            if inland:                            # closed coastline rings around an inland sea (filled like the lakes)
                if len(pts) > 3 and pts[0] == pts[-1] and any(_inside_ring(q, pts) for q in INLAND_SEAS.values()):
                    out.append((cls, [xy(*q) for q in pts[:-1]]))
                continue
            if closed:
                if any(inside(*q) for q in pts):
                    out.append((cls, [xy(*q) for q in pts]))
                continue
            seg = []
            for lon, lat in pts:
                if inside(lon, lat):
                    seg.append(xy(lon, lat))
                elif seg:
                    out.append((cls, seg))
                    seg = []
            if seg:
                out.append((cls, seg))
    _CACHE[key] = out
    return out


# Natural Earth draws the Caspian as a closed ring in the coastline layer, not as a lake: a point inside it picks the ring
INLAND_SEAS = {"Caspian": (51.0, 42.0)}


def _inside_ring(pt, ring):
    x, y = pt
    c = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            c = not c
    return c


def _simplified(name, closed, tol):
    """[(bbox, points)] simplified to tol (projected units); rings are split at their far point so both halves simplify."""
    key = ("simp", name, tol)
    if key in _CACHE:
        return _CACHE[key]
    res = []
    for cls, pts in _ne_lines(name, closed):
        ring = not closed and len(pts) > 3 and math.dist(pts[0], pts[-1]) < 1e-6     # a closed ring in a line layer
        if ring:
            pts = pts[:-1]
        if (closed or ring) and len(pts) > 3:
            far = max(range(len(pts)), key=lambda i: (pts[i][0] - pts[0][0]) ** 2 + (pts[i][1] - pts[0][1]) ** 2)
            s2 = _simplify(pts[:far + 1], tol)[:-1] + _simplify(pts[far:] + [pts[0]], tol)[:-1]
            if ring:
                s2.append(s2[0])
        else:
            s2 = _simplify(pts, tol)
        if len(s2) >= (3 if closed else 2):
            xs, ys = [q[0] for q in s2], [q[1] for q in s2]
            res.append(((min(xs), min(ys), max(xs), max(ys)), s2, cls))
    _CACHE[key] = res
    return res


_CACHE = {}


def _smooth(line):
    p = [xy(*q) for q in line]
    if len(p) < 3:
        return "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in p)
    d = [f"M{p[0][0]:.1f},{p[0][1]:.1f}"]
    for i in range(len(p) - 1):
        p0, p1, p2 = p[max(i - 1, 0)], p[i], p[i + 1]
        p3 = p[min(i + 2, len(p) - 1)]
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
        d.append(f"C{c1[0]:.1f},{c1[1]:.1f} {c2[0]:.1f},{c2[1]:.1f} {p2[0]:.1f},{p2[1]:.1f}")
    return " ".join(d)


NE_LAYERS = [("lake", "ne_50m_lakes", True), ("lake", "ne_50m_coastline#inland", True), ("coast", "ne_50m_coastline", False),
             ("border", "ne_50m_admin_0_boundary_lines_land", False), ("river", "ne_50m_rivers_lake_centerlines", False)]


def _fallback():
    if "fallback" not in _CACHE:
        _CACHE["fallback"] = {"coast": [], "border": [],
                              "lake": [("", "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in (xy(*q) for q in poly)) + "Z") for poly in LAKES.values()],
                              "river": [("", _smooth(line)) for line in RIVERS.values()]}
    return _CACHE["fallback"]


def _d(pts, closed, nd):
    f = f"{{:.{nd}f}},{{:.{nd}f}}"
    return "M" + " L".join(f.format(x, y) for x, y in pts) + ("Z" if closed else "")


def _clip_open(pts, box):
    """Pieces of a polyline inside box, each keeping one vertex beyond the edge so lines run to the frame."""
    x0, y0, x1, y1 = box
    ins = [x0 <= x <= x1 and y0 <= y <= y1 for x, y in pts]
    out, cur = [], []
    for i, p in enumerate(pts):
        near = ins[i] or (i > 0 and ins[i - 1]) or (i + 1 < len(pts) and ins[i + 1])
        if near:
            cur.append(p)
        elif cur:
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return [c for c in out if len(c) >= 2]


def layer_paths(box=None, fine=False, disp=1170):
    """{layer: [path d]} for a projected view box (x, y, w, h); None = whole frame. Detail follows the box size."""
    if not has_natural_earth():
        return _fallback()
    w = box[2] if box else W
    upp = w / disp                                   # projected units per screen pixel
    tol = 0.15 if fine else min((0.1, 0.25, 0.6), key=lambda t: abs(t - 0.6 * upp))
    small = 0 if fine else 2.5 * upp                 # rings smaller than ~2.5 px are dropped
    nd = 2 if tol < 0.15 else 1
    clip = None
    if box:
        mx, my = box[2] * 0.15, box[3] * 0.15
        clip = (box[0] - mx, box[1] - my, box[0] + box[2] + mx, box[1] + box[3] + my)
    out = {}
    for key, name, closed in NE_LAYERS:
        ds = []
        for bb, pts, cls in _simplified(name, closed, tol):
            if clip and (bb[2] < clip[0] or bb[0] > clip[2] or bb[3] < clip[1] or bb[1] > clip[3]):
                continue
            if closed and max(bb[2] - bb[0], bb[3] - bb[1]) < small:
                continue
            if clip and not closed:
                ds += [(cls, _d(c, False, nd)) for c in _clip_open(pts, clip)]
            else:
                ds.append((cls, _d(pts, closed, nd)))
        out.setdefault(key, []).extend(ds)
    out["river"] += [("major hand", _smooth(RIVERS[n])) for n in HAND_RIVERS]
    return out


def graticule(step=10):
    g = ['<g class="grat">']
    for lon in range(int(LON_MIN // step * step) + step, int(LON_MAX) + 1, step):
        pts = [xy(lon, LAT_MIN + i * (LAT_MAX - LAT_MIN) / 20) for i in range(21)]
        g.append('<path d="M' + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts) + '"/>')
        x, y = xy(lon, LAT_MIN)
        g.append(f'<text class="grat__l" x="{x + 3:.0f}" y="{y - 4:.0f}">{lon}°E</text>')
    for lat in range(int(LAT_MIN // step * step) + step, int(LAT_MAX) + 1, step):
        pts = [xy(LON_MIN + i * (LON_MAX - LON_MIN) / 60, lat) for i in range(61)]
        g.append('<path d="M' + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts) + '"/>')
        x, y = xy(LON_MIN, lat)
        g.append(f'<text class="grat__l" x="{x + 3:.0f}" y="{y - 3:.0f}">{lat}°N</text>')
    g.append("</g>")
    return "".join(g)


def basemap(labels=True, box=None, fine=False, disp=1170) -> str:
    lay = layer_paths(box, fine, disp)
    g = ['<g class="map-base" aria-hidden="true">', graticule()]
    for key in ("lake", "coast", "border", "river"):
        g += [f'<path class="{key}{" " + c if c else ""}" d="{d}"/>' for c, d in lay[key]]
    if labels:
        for n, (lo, la) in WATER_LABELS.items():
            x, y = xy(lo, la)
            if box and not (box[0] <= x <= box[0] + box[2] and box[1] <= y <= box[1] + box[3]):
                continue
            kind = "lbl-sea" if n in STILL_WATER else "lbl-river"
            g.append(f'<text class="lbl-water {kind}" x="{x:.0f}" y="{y:.0f}">{escape(n)}</text>')
    g.append("</g>")
    return "".join(g)


def vb_of_box(lon0, lon1, lat0, lat1):
    """Projected view box (x, y, w, h) enclosing a lon/lat box."""
    pts = [xy(lon0 + i * (lon1 - lon0) / 10, lat) for i in range(11) for lat in (lat0, lat1)]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)


def vb_around(points, pad=18.0, aspect=2.2, min_w=110.0):
    """Projected view box around projected points, padded and fitted to an aspect ratio."""
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    x0, x1, y0, y1 = min(xs) - pad, max(xs) + pad, min(ys) - pad, max(ys) + pad
    w, h = max(x1 - x0, min_w), y1 - y0
    if w / max(h, 1e-6) < aspect:
        w = aspect * h
    else:
        h = w / aspect
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    return cx - w / 2, cy - h / 2, w, h


def vb_str(vb):
    return " ".join(f"{v:.0f}" for v in vb)
