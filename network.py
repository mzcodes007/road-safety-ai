"""Synthetic road network (junction graph) + geometry helpers + Dijkstra routing.

Each edge of the graph is one road segment. Curvature is MEASURED from the generated
polyline geometry (total heading change per km), the same way it would be computed from
OpenStreetMap geometry in the real-data phase.
"""
import heapq, math
import numpy as np
from config import CENTER, GRID_ROWS, GRID_COLS, SPACING_DEG, SPACING_LAT, ROAD_TYPES, PINNED_NODES, haversine_m

def node_name(i):
    return PINNED_NODES[i][0] if i in PINNED_NODES else f"Junction {i}"


def make_nodes(rng):
    nodes = []
    for r in range(GRID_ROWS):
        for c in range(GRID_COLS):
            lat = CENTER[0] + (GRID_ROWS / 2 - r - .5) * SPACING_LAT + rng.normal(0, SPACING_LAT * .12)
            lon = CENTER[1] + (c - GRID_COLS / 2 + .5) * SPACING_DEG + rng.normal(0, SPACING_DEG * .12)
            i = r * GRID_COLS + c
            if i in PINNED_NODES: lat, lon = PINNED_NODES[i][1], PINNED_NODES[i][2]      # snap to the real place
            nodes.append(dict(id=i, name=node_name(i), lat=lat, lon=lon, r=r, c=c))
    return nodes


def road_class(r1, c1, r2, c2):
    if (r1 == r2 == 0) or (c1 == c2 == GRID_COLS - 1): return "highway"      # northern bypass + eastern highway
    if (r1 == r2 == GRID_ROWS // 2) or (c1 == c2 == 2): return "arterial"    # main east-west and north-south roads
    return "local"


def wiggly_line(a, b, amp, rng, n=10):
    """Polyline from a to b with a smooth lateral bend of amplitude `amp` (degrees)."""
    a, b = np.array(a), np.array(b)
    d = b - a; perp = np.array([-d[1], d[0]]) / (np.linalg.norm(d) + 1e-12)
    phase, waves = rng.uniform(0, np.pi), rng.choice([1, 1, 2])
    pts = []
    for t in np.linspace(0, 1, n + 1):
        off = amp * np.sin(np.pi * t) * np.sin(waves * np.pi * t + phase) if 0 < t < 1 else 0
        pts.append(tuple(a + d * t + perp * off))
    return pts


def line_length_m(pts):
    return sum(haversine_m(p, q) for p, q in zip(pts, pts[1:]))


def curvature_index(pts):
    """Total absolute heading change (radians) per km, squashed to 0..1."""
    hd = [math.atan2(q[0] - p[0], q[1] - p[1]) for p, q in zip(pts, pts[1:])]
    turn = sum(abs((h2 - h1 + math.pi) % (2 * math.pi) - math.pi) for h1, h2 in zip(hd, hd[1:]))
    per_km = turn / max(line_length_m(pts) / 1000, 1e-6)
    return float(1 - math.exp(-per_km / 1.6))


def make_edges(nodes, rng):
    idx = {(n["r"], n["c"]): n for n in nodes}
    pairs = []
    for n in nodes:
        r, c = n["r"], n["c"]
        if c + 1 < GRID_COLS: pairs.append(((r, c), (r, c + 1)))
        if r + 1 < GRID_ROWS: pairs.append(((r, c), (r + 1, c)))
    pairs += [((1, 0), (2, 1)), ((3, 3), (4, 4)), ((0, 2), (1, 3)), ((2, 4), (3, 5))]       # diagonal shortcuts
    edges = []
    for (r1, c1), (r2, c2) in pairs:
        cls = road_class(r1, c1, r2, c2)
        if cls == "local" and rng.random() < .12: continue                                   # some missing links
        a, b = idx[(r1, c1)], idx[(r2, c2)]
        amp = SPACING_DEG * (rng.choice([.03, .08, .18, .3], p=[.35, .3, .22, .13]) if cls != "highway" else rng.choice([.02, .12]))
        pts = wiggly_line((a["lat"], a["lon"]), (b["lat"], b["lon"]), amp, rng)
        edges.append(dict(u=a["id"], v=b["id"], road_type=cls, pts=pts))
    return edges


# ---------------------------------------------------------------- routing
def build_graph(segs):
    """segs: DataFrame with id, u, v, length_m. Returns adjacency {node: [(nbr, seg_id)]}."""
    adj = {}
    for s in segs.itertuples():
        adj.setdefault(s.u, []).append((s.v, s.id))
        adj.setdefault(s.v, []).append((s.u, s.id))
    return adj


def dijkstra(adj, src, dst, weight):
    """weight(seg_id) -> non-negative cost. Returns list of (seg_id, forward:bool) or None."""
    dist, prev, pq = {src: 0.0}, {}, [(0.0, src)]
    seg_end = {}
    while pq:
        d, n = heapq.heappop(pq)
        if n == dst: break
        if d > dist.get(n, math.inf): continue
        for m, sid in adj.get(n, []):
            nd = d + weight(sid)
            if nd < dist.get(m, math.inf):
                dist[m], prev[m], seg_end[m] = nd, n, sid
                heapq.heappush(pq, (nd, m))
    if dst not in dist: return None
    path, n = [], dst
    while n != src:
        path.append((seg_end[n], prev[n])); n = prev[n]
    return list(reversed(path))   # (seg_id, from_node)
