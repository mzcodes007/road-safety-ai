"""'Any place' mode: real places + real roads from OpenStreetMap, risk-scored by our model.

- Place search: Nominatim (OpenStreetMap geocoder, free, no key, max ~1 request/second)
- Road routes:  OSRM public server (OpenStreetMap routing, free, no key), up to 3 alternative routes
Each route is cut into ~500 m stretches. For every stretch we MEASURE curvature from the real geometry,
estimate road class from the OSRM travel speed and junction density from the number of intersections.
Attributes OpenStreetMap does not carry (lighting, potholes, median, accident history ...) are filled with
the typical value for that road class and clearly marked as estimated.
"""
import json, math, urllib.parse, urllib.request
from collections import Counter
import numpy as np
from config import CENTER, ROAD_TYPES, SEG_FEATURES, PINNED_NODES, haversine_m

UA = {"User-Agent": "RoadSafetyAI/2.0 (B.Tech student project, Bennett University)"}
_ROUTE_CACHE, _GEO_CACHE = {}, {}
CHUNK_M = 500
MEASURED = ["curvature", "junction_density", "is_highway", "is_arterial", "speed_limit", "lanes"]


def _get(url, timeout=10):
    return json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout))


def _pinned(q):
    """Offline fallback: the demo's pinned real places (Pari Chowk, Bennett University) resolve without internet."""
    key = q.strip().lower().split(",")[0]
    return [dict(name=f"{n} (saved location)", short=n, lat=la, lon=lo) for n, la, lo in PINNED_NODES.values()
            if key and (key in n.lower() or n.lower() in key)]


def geocode(q, limit=6):
    key = q.strip().lower()
    if key in _GEO_CACHE: return _GEO_CACHE[key]
    lat, lon = CENTER
    out = []
    try:
        # "Bennett University, Greater Noida" finds nothing (OSM files it under Dadri), so retry with the first part
        for query in dict.fromkeys([q.strip(), q.split(",")[0].strip()]):
            params = dict(q=query, format="jsonv2", limit=limit, countrycodes="in", addressdetails=0,
                          viewbox=f"{lon - .6},{lat + .6},{lon + .6},{lat - .6}")       # prefer places near the pilot city
            res = _get("https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(params))
            out = [dict(name=r["display_name"], short=r.get("name") or r["display_name"].split(",")[0],
                        lat=float(r["lat"]), lon=float(r["lon"])) for r in res]
            if out: break
    except Exception:
        if not _pinned(q): raise
    out = out or _pinned(q)
    _GEO_CACHE[key] = out
    return out


def osrm_routes(a, b):
    key = (round(a[0], 5), round(a[1], 5), round(b[0], 5), round(b[1], 5))
    if key in _ROUTE_CACHE: return _ROUTE_CACHE[key]
    url = (f"https://router.project-osrm.org/route/v1/driving/{a[1]},{a[0]};{b[1]},{b[0]}"
           "?overview=full&geometries=geojson&alternatives=3&steps=true&annotations=speed")
    d = _get(url, timeout=15)
    if d.get("code") != "Ok" or not d.get("routes"): raise RuntimeError(d.get("message", "no route found"))
    _ROUTE_CACHE[key] = d["routes"]
    return d["routes"]


def real_curvature(pts):
    """Curvature for real map geometry: same formula as training, but turns under 8 degrees are treated as
    digitising noise (OSM lines have tiny wiggles that are not real bends)."""
    hd = [math.atan2(q[0] - p[0], q[1] - p[1]) for p, q in zip(pts, pts[1:]) if haversine_m(p, q) > 3]
    turns = [abs((h2 - h1 + math.pi) % (2 * math.pi) - math.pi) for h1, h2 in zip(hd, hd[1:])]
    turn = sum(t for t in turns if t > math.radians(8))
    km = max(sum(haversine_m(p, q) for p, q in zip(pts, pts[1:])) / 1000, 1e-6)
    return float(1 - math.exp(-turn / km / 1.6))


def road_class(speed_kmh):
    return "highway" if speed_kmh >= 55 else "arterial" if speed_kmh >= 32 else "local"


def chunk_route(route, class_means):
    """Cut one OSRM route into ~500 m stretches with measured + estimated attributes."""
    raw = [(p[1], p[0]) for p in route["geometry"]["coordinates"]]
    if len(raw) < 2: return [], raw
    rspeed = np.array(route["legs"][0].get("annotation", {}).get("speed") or [], dtype=float)
    if len(rspeed) != len(raw) - 1: rspeed = np.full(len(raw) - 1, route["distance"] / max(route["duration"], 1))
    # Densify: OSRM gives very few points on straight roads (sometimes one per km). Add a point every ~20 m so
    # every 500 m stretch has its own geometry (for drawing, curvature and speed).
    pts, speed = [raw[0]], []
    for (a, b), v in zip(zip(raw, raw[1:]), rspeed):
        k = max(1, int(haversine_m(a, b) // 20))
        for i in range(1, k + 1):
            pts.append((a[0] + (b[0] - a[0]) * i / k, a[1] + (b[1] - a[1]) * i / k)); speed.append(v)
    speed = np.array(speed)
    seg_len = np.array([haversine_m(p, q) for p, q in zip(pts, pts[1:])])
    cum = np.concatenate([[0], np.cumsum(seg_len)])
    # intersections -> distance along the route; step names -> distance ranges
    P = np.radians(np.array(pts))
    inter_d, names, d0 = [], [], 0.0
    for st in route["legs"][0]["steps"]:
        names.append((d0, d0 + st["distance"], st.get("name") or st.get("ref") or ""))
        for it in st.get("intersections", []):
            lon, lat = it["location"]
            k = int(np.argmin((P[:, 0] - math.radians(lat)) ** 2 + (P[:, 1] - math.radians(lon)) ** 2))
            inter_d.append(cum[k])
        d0 += st["distance"]
    inter_d = np.array(inter_d)
    total = cum[-1]; n = max(1, int(round(total / CHUNK_M))); edges = np.linspace(0, total, n + 1)
    chunks = []
    for k in range(n):
        lo, hi = edges[k], edges[k + 1]
        idx = np.where((cum >= lo) & (cum <= hi))[0]
        i0, i1 = max(0, (idx[0] - 1) if len(idx) else 0), min(len(pts) - 1, (idx[-1] + 1) if len(idx) else 1)
        cpts = pts[i0:i1 + 1]
        sel = (cum[:-1] >= lo) & (cum[:-1] < hi)
        v = float(np.average(speed[sel], weights=seg_len[sel]) * 3.6) if sel.any() and seg_len[sel].sum() > 0 else 30.0
        cls = road_class(v)
        km = max((hi - lo) / 1000, .1)
        n_int = int(((inter_d >= lo) & (inter_d < hi)).sum()) if len(inter_d) else 0
        nm = Counter(nm for a_, b_, nm in names if nm and a_ < hi and b_ > lo).most_common(1)
        attrs = dict(class_means[cls])                                       # estimated (typical for class)
        attrs.update(curvature=round(real_curvature(cpts), 3) if len(cpts) >= 3 else .05,   # measured
                     junction_density=round(float(min(1.0, n_int / km / 8)), 3),
                     is_highway=int(cls == "highway"), is_arterial=int(cls == "arterial"),
                     speed_limit=ROAD_TYPES[cls]["limit"], lanes=ROAD_TYPES[cls]["lanes"])
        chunks.append(dict(start_m=round(lo), length_m=round(hi - lo), coords=[[round(a, 6), round(b, 6)] for a, b in cpts],
                           name=(nm[0][0] if nm else "Unnamed road"), road_type=cls, osrm_kmh=round(v),
                           intersections=n_int, attrs={f: float(attrs[f]) for f in SEG_FEATURES}))
    return chunks, pts
