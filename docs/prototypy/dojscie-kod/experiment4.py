from pathlib import Path
import copy, json, math, random, sqlite3, statistics, sys, time
sys.path.insert(0, ".")
import walkgraph as W

random.seed(7)
DB = str(Path(__file__).resolve().parents[3] / "backend" / "data" / "timetable.sqlite")
con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
LAT0, LAT1, LON0, LON1 = 54.335, 54.425, 18.53, 18.71
stops = {i: (n, la, lo) for i, n, la, lo in con.execute("select stop_id,name,lat,lon from stops where lat between ? and ? and lon between ? and ?", (LAT0, LAT1, LON0, LON1))}
g = W.Graph("data/osm.json", "strict"); g.mark_inner(30.0)

def graph_with(factor=None, drop=False):
    c = copy.copy(g); c.adj = [[] for _ in g.pos]
    for i, (u, v, length, cls, f) in enumerate(g.segments):
        if drop and g.inner[i]:
            continue
        w = length * f * (factor if (factor and g.inner[i]) else 1.0)
        c.adj[u].append((v, w, i)); c.adj[v].append((u, w, i))
    return c
graphs = {"pełny graf": graph_with(), "kara ×2 za ścieżki w kwartale": graph_with(2.0), "bez ścieżek w kwartale": graph_with(drop=True)}

STREET = {"street", "sidewalk", "crossing", "alley"}
def street_dist(lat, lon, max_m=60):
    best = 1e9
    cy0, cx0 = int(lat / g.cell), int(lon / g.cell)
    for cy in range(cy0 - 1, cy0 + 2):
        for cx in range(cx0 - 1, cx0 + 2):
            for i in g.grid.get((cy, cx), ()):
                u, v, ln, cls, f = g.segments[i]
                if cls not in STREET:
                    continue
                (la1, lo1), (la2, lo2) = g.pos[u], g.pos[v]
                ax, ay = (lon - lo1) * g.kx, (lat - la1) * 111_320
                bx, by = (lo2 - lo1) * g.kx, (la2 - la1) * 111_320
                ll = bx * bx + by * by
                t = 0 if ll == 0 else max(0, min(1, (ax * bx + ay * by) / ll))
                d = math.hypot(ax - t * bx, ay - t * by)
                best = min(best, d)
    return best

blds = [e for e in json.load(open("data/buildings.json"))["elements"] if "center" in e and LAT0 < e["center"]["lat"] < LAT1 and LON0 < e["center"]["lon"] < LON1]
random.shuffle(blds)
inner_b, ctrl_b = [], []
for e in blds:
    la, lo = e["center"]["lat"], e["center"]["lon"]
    d = street_dist(la, lo)
    if d > 30 and len(inner_b) < 400:
        inner_b.append((e, d))
    elif d < 12 and len(ctrl_b) < 150:
        ctrl_b.append((e, d))
    if len(inner_b) >= 400 and len(ctrl_b) >= 150:
        break
print(f"budynki: w głębi osiedli (>30 m od ulicy) {len(inner_b)}, przy ulicy (kontrola, <12 m) {len(ctrl_b)}")
snap = {i: g.snap(la, lo, 100) for i, (n, la, lo) in stops.items()}

def transit_inner(parts, skip=60.0):
    total = sum(p[1] for p in parts)
    pos, inner = 0.0, 0.0
    for cls, ln, inn in parts:
        a, b = pos, pos + ln
        pos = b
        if inn:
            inner += max(0.0, min(b, total - skip) - max(a, skip))
    return inner, total

def evaluate(group, label):
    out = {name: {"cov": 0, "n": 0, "transit": [], "cost_vs_line": [], "shift": 0, "total": []} for name in graphs}
    cases = []
    for e, sd in group:
        la, lo = e["center"]["lat"], e["center"]["lon"]
        osn = g.snap(la, lo, 80)
        cand = sorted((W.meters((la, lo), (stops[i][1], stops[i][2])), i) for i in stops)[:8]
        cand = [(d, i) for d, i in cand if d <= 650]
        if not osn or not cand:
            continue
        nearest_straight = cand[0][1]
        per = {}
        for name, gr in graphs.items():
            out[name]["n"] += 1
            dist = gr.reach(osn, 900)
            best = None
            for d, i in cand:
                c = gr.cost_to(dist, osn, snap[i]) if snap[i] else None
                if c is not None and c <= 750 and (best is None or c < best[0]):
                    best = (c, i, d)
            if best is None:
                continue
            out[name]["cov"] += 1
            r = gr.route(osn, snap[best[1]], 900)
            ti, tot = transit_inner(r[2])
            out[name]["transit"].append(ti); out[name]["total"].append(tot)
            out[name]["cost_vs_line"].append(r[0] / max(best[2], 30))
            out[name]["shift"] += best[1] != nearest_straight
            per[name] = (r, best[1], ti)
        if "pełny graf" in per:
            cases.append((per["pełny graf"][2], e, sd, per))
    print(f"\n== {label} ==")
    for name, o in out.items():
        t = sorted(o["transit"])
        if not t:
            continue
        q = lambda p: t[min(len(t) - 1, int(p * len(t)))]
        print(f"{name}: dojście do przystanku ≤750 m: {o['cov']}/{o['n']} ({o['cov']/o['n']:.0%}); "
              f"metry po cudzych ścieżkach w kwartale: mediana {q(.5):.0f}, p75 {q(.75):.0f}, p90 {q(.9):.0f}, >50 m: {sum(x>50 for x in t)/len(t):.0%}, >150 m: {sum(x>150 for x in t)/len(t):.0%}; "
              f"koszt/linia prosta {statistics.median(o['cost_vs_line']):.2f}; inny przystanek niż najbliższy w linii: {o['shift']/len(t):.0%}")
    return cases

cases_inner = evaluate(inner_b, "budynki w głębi osiedli")
cases_ctrl = evaluate(ctrl_b, "kontrola: budynki przy ulicy")

worst = sorted([c for c in cases_inner if c[3].get("kara ×2 za ścieżki w kwartale")], key=lambda c: -c[0])[:12]
out_cases = []
for ti, e, sd, per in worst:
    full, stop_id, _ = per["pełny graf"]
    pen = per.get("kara ×2 za ścieżki w kwartale")
    safe = per.get("bez ścieżek w kwartale")
    la, lo = e["center"]["lat"], e["center"]["lon"]
    out_cases.append({
        "label": f"{e['tags'].get('building')} {e['tags'].get('addr:street','')} {e['tags'].get('addr:housenumber','')} · {sd:.0f} m od ulicy · cudze ścieżki w kwartale: {ti:.0f} m (pełny), {pen[2]:.0f} m (kara ×2), {(safe[2] if safe else -1):.0f} m (zakaz; -1 = brak dojścia)".strip(),
        "from": "budynek", "to": stops[stop_id][0], "straight": W.meters((la, lo), stops[stop_id][1:]),
        "fromPos": [la, lo], "toPos": list(stops[stop_id][1:]),
        "full": {"cost": full[0], "pts": full[1], "parts": full[2]},
        "safe": {"cost": pen[0][0], "pts": pen[0][1], "parts": pen[0][2]},
        "model_s": round(W.meters((la, lo), stops[stop_id][1:]) * 1.25 / W.SPEED_MS), "full_s": round(full[0] / W.SPEED_MS), "safe_s": round(pen[0][0] / W.SPEED_MS),
    })
json.dump(out_cases, open("data/cases_podworka.json", "w"))
print("\nzapisano", len(out_cases), "przypadków")
