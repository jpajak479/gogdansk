"""Prototyp: graf pieszy z OSM (profil zachowawczy) z przyklejaniem punktów do ulic i ograniczonym Dijkstrą."""
import heapq, json, math
from collections import defaultdict

SPEED_MS = 4.5 / 3.6
STEP_FACTOR = 2.0  # schody są wolniejsze: koszt w „metrach równoważnych”
PRIVATE_ACCESS = {"private", "no", "customers", "delivery", "permit", "emergency", "destination", "agricultural", "forestry"}
FOOT_OK = {"yes", "designated", "permissive"}
STREETS = {"residential", "living_street", "unclassified", "tertiary", "tertiary_link", "secondary", "secondary_link", "primary", "primary_link"}
PED_WAYS = {"footway", "pedestrian", "path", "steps"}


def classify(tags: dict, profile: str) -> tuple[str, float] | None:
    """(klasa, mnożnik kosztu) albo None, gdy droga nie jest dla pieszych w tym profilu."""
    hw = tags.get("highway")
    foot, access = tags.get("foot"), tags.get("access")
    if foot in ("no", "private", "use_sidepath") or tags.get("indoor") == "yes":
        return None
    if access in PRIVATE_ACCESS and foot not in FOOT_OK:
        return None
    if hw in PED_WAYS:
        if hw == "steps":
            return ("steps", STEP_FACTOR)
        label = tags.get("footway")
        if label in ("sidewalk", "crossing", "link", "traffic_island") or hw == "pedestrian":
            return ("sidewalk" if label != "crossing" else "crossing", 1.0)
        return ("footway_unlabeled" if hw == "footway" else "path", 1.0)
    if hw in STREETS:
        return ("street", 1.0)
    if hw == "cycleway":
        return ("cycleway", 1.0) if foot in FOOT_OK else None
    if hw == "service":
        service = tags.get("service")
        if foot in FOOT_OK:
            return ("service_foot_ok", 1.0)
        if service == "alley":
            return ("alley", 1.0)
        if profile == "lenient" and service in ("driveway", "parking_aisle", None):
            return ("service_lenient", 1.3)
        return None
    if hw in ("track", "bridleway") and foot in FOOT_OK:
        return ("track_foot_ok", 1.0)
    return None


def meters(a, b) -> float:
    (la1, lo1), (la2, lo2) = a, b
    p1, p2 = math.radians(la1), math.radians(la2)
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lo2 - lo1) / 2) ** 2
    return 12_742_000 * math.asin(math.sqrt(h))


class Graph:
    def __init__(self, osm_path: str, profile: str = "strict") -> None:
        data = json.load(open(osm_path))["elements"]
        coords = {e["id"]: (e["lat"], e["lon"]) for e in data if e["type"] == "node"}
        self.index: dict[int, int] = {}
        self.pos: list[tuple[float, float]] = []
        self.adj: list[list[tuple[int, float, int]]] = []  # (do, koszt, nr segmentu)
        self.segments: list[tuple[int, int, float, str, float]] = []  # u, v, długość, klasa, mnożnik
        self.stats: dict[str, int] = defaultdict(int)
        for e in data:
            if e["type"] != "way":
                continue
            tags = e.get("tags", {})
            kind = classify(tags, profile)
            if kind is None:
                self.stats["odrzucone:" + str(tags.get("highway"))] += 1
                continue
            self.stats["przyjęte:" + kind[0]] += 1
            ids = [n for n in e["nodes"] if n in coords]
            for a, b in zip(ids, ids[1:]):
                ua, ub = self._node(a, coords), self._node(b, coords)
                length = meters(coords[a], coords[b])
                seg = len(self.segments)
                self.segments.append((ua, ub, length, kind[0], kind[1]))
                self.adj[ua].append((ub, length * kind[1], seg))
                self.adj[ub].append((ua, length * kind[1], seg))
        self.lat0 = sum(p[0] for p in self.pos) / len(self.pos)
        self.kx = math.cos(math.radians(self.lat0)) * 111_320
        self.cell = 0.001
        self.grid: dict[tuple[int, int], list[int]] = defaultdict(list)
        for i, (u, v, *_rest) in enumerate(self.segments):
            (la1, lo1), (la2, lo2) = self.pos[u], self.pos[v]
            for cy in range(int(min(la1, la2) / self.cell), int(max(la1, la2) / self.cell) + 1):
                for cx in range(int(min(lo1, lo2) / self.cell), int(max(lo1, lo2) / self.cell) + 1):
                    self.grid[(cy, cx)].append(i)

    def _node(self, osm_id, coords) -> int:
        if osm_id not in self.index:
            self.index[osm_id] = len(self.pos)
            self.pos.append(coords[osm_id])
            self.adj.append([])
        return self.index[osm_id]

    def snap(self, lat: float, lon: float, max_m: float = 80.0):
        """Najbliższy segment: (segment, t 0–1, odległość dojścia do ulicy w metrach) albo None."""
        best = None
        r = int(max_m / 100) + 1
        cy0, cx0 = int(lat / self.cell), int(lon / self.cell)
        seen = set()
        for cy in range(cy0 - r, cy0 + r + 1):
            for cx in range(cx0 - r, cx0 + r + 1):
                for i in self.grid.get((cy, cx), ()):
                    if i in seen:
                        continue
                    seen.add(i)
                    u, v, *_ = self.segments[i]
                    (la1, lo1), (la2, lo2) = self.pos[u], self.pos[v]
                    ax, ay = (lon - lo1) * self.kx, (lat - la1) * 111_320
                    bx, by = (lo2 - lo1) * self.kx, (la2 - la1) * 111_320
                    ll = bx * bx + by * by
                    t = 0.0 if ll == 0 else max(0.0, min(1.0, (ax * bx + ay * by) / ll))
                    d = math.hypot(ax - t * bx, ay - t * by)
                    if best is None or d < best[2]:
                        best = (i, t, d)
        return best if best and best[2] <= max_m else None

    def reach(self, snapped, limit_m: float) -> dict[int, float]:
        """Koszty (m równoważne) do węzłów w promieniu `limit_m` od przyklejonego punktu."""
        i, t, d = snapped
        u, v, length, _c, factor = self.segments[i]
        heap = [(d + t * length * factor, u), (d + (1 - t) * length * factor, v)]
        best: dict[int, float] = {}
        while heap:
            cost, node = heapq.heappop(heap)
            if node in best or cost > limit_m:
                continue
            best[node] = cost
            for nxt, w, _seg in self.adj[node]:
                if nxt not in best:
                    heapq.heappush(heap, (cost + w, nxt))
        return best

    def cost_to(self, dist: dict[int, float], origin_snap, target_snap) -> float | None:
        """Koszt dojścia do przyklejonego celu na podstawie wyników `reach`."""
        i, t, d = target_snap
        u, v, length, _c, factor = self.segments[i]
        options = []
        if u in dist:
            options.append(dist[u] + d + t * length * factor)
        if v in dist:
            options.append(dist[v] + d + (1 - t) * length * factor)
        if origin_snap[0] == i:  # ten sam segment: idziemy po nim bezpośrednio
            options.append(origin_snap[2] + d + abs(origin_snap[1] - t) * length * factor)
        return min(options) if options else None

    def path(self, origin_snap, target_snap, limit_m: float = 1500.0):
        """Najkrótsza ścieżka jako lista punktów (lat, lon), klasy segmentów i koszt; None, gdy brak."""
        i, t, d = origin_snap
        u, v, length, _c, factor = self.segments[i]
        heap = [(d + t * length * factor, u, -1), (d + (1 - t) * length * factor, v, -1)]
        best: dict[int, tuple[float, int, int]] = {}
        while heap:
            cost, node, prev_seg = heapq.heappop(heap)
            if node in best or cost > limit_m:
                continue
            best[node] = (cost, prev_seg, -1)
            for nxt, w, seg in self.adj[node]:
                if nxt not in best:
                    heapq.heappush(heap, (cost + w, nxt, seg))
        return best


def _extend() -> None:
    def route(self, o, t, limit_m: float = 1500.0):
        """Najkrótsza droga między przyklejonymi punktami: (koszt, punkty (lat, lon), lista (klasa, metry, wewnątrz))."""
        i, ot, od = o
        u, v, length, _c, factor = self.segments[i]
        heap = [(od + ot * length * factor, u, -1, i), (od + (1 - ot) * length * factor, v, -1, i)]
        done: dict[int, tuple[float, int, int]] = {}
        while heap:
            cost, node, prev, seg = heapq.heappop(heap)
            if node in done or cost > limit_m:
                continue
            done[node] = (cost, prev, seg)
            for nxt, w, s in self.adj[node]:
                if nxt not in done:
                    heapq.heappush(heap, (cost + w, nxt, node, s))
        ti, tt, td = t
        tu, tv, tlen, _tc, tfac = self.segments[ti]
        options = []
        if tu in done:
            options.append((done[tu][0] + td + tt * tlen * tfac, tu))
        if tv in done:
            options.append((done[tv][0] + td + (1 - tt) * tlen * tfac, tv))
        same = None
        if i == ti:
            same = od + td + abs(ot - tt) * length * factor
        if not options and same is None:
            return None
        if same is not None and (not options or same <= min(options)[0]):
            seg = self.segments[i]
            pts = [self.point_on(i, ot), self.point_on(i, tt)]
            return same, pts, [(seg[3], abs(ot - tt) * seg[2], self.inner[i])]
        cost, end = min(options)
        chain = []
        node = end
        while node != -1:
            c, prev, seg = done[node]
            chain.append((node, seg))
            node = prev
        chain.reverse()
        pts = [self.point_on(i, ot), self.pos[chain[0][0]]]
        parts = []
        first_seg = chain[0][1]
        fu, fv, flen, fcls, _ = self.segments[first_seg]
        frac = ot if chain[0][0] == fv else 1 - ot  # od punktu startu do pierwszego węzła
        parts.append((fcls, (ot if chain[0][0] == fu else 1 - ot) * flen, self.inner[first_seg]))
        for (n1, _s1), (n2, s2) in zip(chain, chain[1:]):
            pts.append(self.pos[n2])
            su, sv, slen, scls, _f = self.segments[s2]
            parts.append((scls, slen, self.inner[s2]))
        last_seg = ti
        pts.append(self.point_on(ti, tt))
        parts.append((self.segments[ti][3], (tt if end == tu else 1 - tt) * tlen, self.inner[ti]))
        return cost, pts, parts

    def point_on(self, seg: int, t: float):
        u, v, *_ = self.segments[seg]
        (la1, lo1), (la2, lo2) = self.pos[u], self.pos[v]
        return (la1 + (la2 - la1) * t, lo1 + (lo2 - lo1) * t)

    def mark_inner(self, threshold_m: float = 30.0) -> None:
        """Oznacza odcinki ścieżek i chodników bez opisu, których środek jest dalej niż `threshold_m` od jakiejkolwiek ulicy."""
        street_cells: dict[tuple[int, int], list[int]] = defaultdict(list)
        for i, (u, v, _l, cls, _f) in enumerate(self.segments):
            if cls in ("street", "sidewalk", "crossing", "alley"):
                (la1, lo1), (la2, lo2) = self.pos[u], self.pos[v]
                street_cells[(int((la1 + la2) / 2 / self.cell), int((lo1 + lo2) / 2 / self.cell))].append(i)
        self.inner = [False] * len(self.segments)
        for i, (u, v, _l, cls, _f) in enumerate(self.segments):
            if cls not in ("footway_unlabeled", "path"):
                continue
            (la1, lo1), (la2, lo2) = self.pos[u], self.pos[v]
            mlat, mlon = (la1 + la2) / 2, (lo1 + lo2) / 2
            cy0, cx0 = int(mlat / self.cell), int(mlon / self.cell)
            best = 1e9
            for cy in range(cy0 - 1, cy0 + 2):
                for cx in range(cx0 - 1, cx0 + 2):
                    for j in street_cells.get((cy, cx), ()):
                        ju, jv, *_ = self.segments[j]
                        (a1, b1), (a2, b2) = self.pos[ju], self.pos[jv]
                        d = min(meters((mlat, mlon), (a1, b1)), meters((mlat, mlon), (a2, b2)))
                        if d < best:
                            best = d
            self.inner[i] = best > threshold_m

    def without_inner(self) -> "Graph":
        """Kopia grafu bez odcinków „wewnątrz kwartału” (profil ostrożniejszy: tylko chodniki i ulice oraz ścieżki przy ulicach)."""
        import copy
        clone = copy.copy(self)
        clone.adj = [[] for _ in self.pos]
        for i, (u, v, length, cls, factor) in enumerate(self.segments):
            if self.inner[i]:
                continue
            clone.adj[u].append((v, length * factor, i))
            clone.adj[v].append((u, length * factor, i))
        return clone

    Graph.route, Graph.point_on, Graph.mark_inner, Graph.without_inner = route, point_on, mark_inner, without_inner


_extend()
