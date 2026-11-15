from pathlib import Path
import copy, sqlite3, statistics, sys
sys.path.insert(0, ".")
import walkgraph as W

DB = str(Path(__file__).resolve().parents[3] / "backend" / "data" / "timetable.sqlite")
con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
stops = {i: (n, la, lo) for i, n, la, lo in con.execute("select stop_id,name,lat,lon from stops where lat between 54.335 and 54.425 and lon between 18.53 and 18.71")}
pairs = [(a, b, m) for a, b, m in con.execute("select from_stop,to_stop,meters from footpaths") if a in stops and b in stops and a < b and m > 20]
g = W.Graph("data/osm.json", "strict"); g.mark_inner(30.0)

def penalized(factor):
    c = copy.copy(g)
    c.adj = [[] for _ in g.pos]
    for i, (u, v, length, cls, f) in enumerate(g.segments):
        w = length * f * (factor if g.inner[i] else 1.0)
        c.adj[u].append((v, w, i)); c.adj[v].append((u, w, i))
    return c

def share(parts):
    t = sum(p[1] for p in parts) or 1
    return sum(p[1] for p in parts if p[2]) / t

snap = {i: g.snap(la, lo, 100) for i, (n, la, lo) in stops.items()}
base = {}
for a, b, m in pairs:
    r = g.route(snap[a], snap[b], 900)
    if r: base[(a, b)] = (m, r)
print(f"baza (bez kary): {len(base)} par, mediana koszt/linia {statistics.median(r[0]/m for m, r in base.values()):.2f}, ≥20% wewnątrz: {sum(share(r[2])>=0.2 for m, r in base.values())}, ≥50%: {sum(share(r[2])>=0.5 for m, r in base.values())}")
for factor in (1.3, 1.6, 2.0):
    gp = penalized(factor)
    res = {}
    for (a, b), (m, r0) in base.items():
        r = gp.route(snap[a], snap[b], 900)
        if r: res[(a, b)] = (m, r)
    # koszt „prawdziwy” (bez kary) trasy wybranej z karą: długość*mnożnik klas
    real = []
    for k, (m, r) in res.items():
        real.append(sum(p[1] * (W.STEP_FACTOR if p[0] == "steps" else 1.0) for p in r[2]) / base[k][1][0])
    print(f"kara ×{factor}: dojście {len(res)}/{len(base)}, ≥20% wewnątrz: {sum(share(r[2])>=0.2 for m, r in res.values())}, ≥50%: {sum(share(r[2])>=0.5 for m, r in res.values())}, realna droga względem najkrótszej: mediana {statistics.median(real):.3f}, p95 {statistics.quantiles(real, n=20)[18]:.2f}, dłuższe o >10%: {sum(x>1.1 for x in real)}")
