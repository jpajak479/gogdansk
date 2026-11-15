"""Przelicza budynki OSM (Overpass) i obrysy landmarków (Nominatim) na układ makiety -> video-v2/data/buildings.json."""
import glob
import json
import math
import sys

SRC = sys.argv[1]  # katalog osm_landmarks
OUT = sys.argv[2]

LAT0, LON0 = 54.3830, 18.6180
M_PER_LAT = 111320.0
M_PER_LON = 111320.0 * math.cos(math.radians(LAT0))
SCALE = 0.1
EXAG = 2.0  # przewyższenie pionowe (jak reszta makiety)


def proj(lat, lon):
    return [round((lon - LON0) * M_PER_LON * SCALE, 2), round(-(lat - LAT0) * M_PER_LAT * SCALE, 2)]


def rdp(pts, eps):
    if len(pts) < 3:
        return pts
    (x0, y0), (x1, y1) = pts[0], pts[-1]
    dx, dy = x1 - x0, y1 - y0
    L = math.hypot(dx, dy) or 1e-9
    best, idx = 0.0, 0
    for i in range(1, len(pts) - 1):
        d = abs(dy * pts[i][0] - dx * pts[i][1] + x1 * y0 - y1 * x0) / L
        if d > best:
            best, idx = d, i
    if best > eps:
        return rdp(pts[: idx + 1], eps)[:-1] + rdp(pts[idx:], eps)
    return [pts[0], pts[-1]]


def area(r):
    s = 0.0
    for i in range(len(r)):
        x0, z0 = r[i]
        x1, z1 = r[(i + 1) % len(r)]
        s += x0 * z1 - x1 * z0
    return s / 2


def ring_from(coords_latlon):
    pts = [proj(la, lo) for la, lo in coords_latlon]
    if len(pts) > 1 and pts[0] == pts[-1]:
        pts = pts[:-1]
    if len(pts) >= 4:
        closed = pts + [pts[0]]
        simp = rdp(closed, 0.06)[:-1]
        if len(simp) >= 3:
            pts = simp
    # CCW w układzie (x, z)
    if area(pts) < 0:
        pts = pts[::-1]
    return pts


def centroid(r):
    return [sum(p[0] for p in r) / len(r), sum(p[1] for p in r) / len(r)]


def pip(pt, r):
    x, z = pt
    ins = False
    j = len(r) - 1
    for i in range(len(r)):
        xi, zi = r[i]
        xj, zj = r[j]
        if (zi > z) != (zj > z) and x < (xj - xi) * (z - zi) / ((zj - zi) or 1e-9) + xi:
            ins = not ins
        j = i
    return ins


def height_m(t):
    if "height" in t:
        try:
            return float(str(t["height"]).split()[0].replace(",", "."))
        except ValueError:
            pass
    if "building:levels" in t:
        try:
            lv = float(str(t["building:levels"]).split(";")[0].replace(",", "."))
            return lv * 3.1 + (1.5 if "roof:levels" in t else 0)
        except ValueError:
            pass
    b = t.get("building", "yes")
    return {
        "house": 7, "detached": 7, "semidetached_house": 7, "terrace": 8, "bungalow": 4,
        "apartments": 15, "residential": 12, "dormitory": 15, "hotel": 15,
        "garage": 3, "garages": 3, "shed": 3, "roof": 3, "carport": 3, "hut": 3, "kiosk": 3, "service": 4,
        "industrial": 9, "warehouse": 9, "manufacture": 9, "hangar": 10,
        "church": 25, "chapel": 10, "cathedral": 30,
        "commercial": 10, "retail": 7, "supermarket": 7, "office": 16,
        "school": 11, "university": 14, "college": 12, "kindergarten": 6, "hospital": 15,
        "train_station": 10, "transportation": 8, "public": 12, "civic": 12,
    }.get(b, 9)


OLD_TOWN = (54.3460, 54.3540, 18.6440, 18.6600)

lm_raw = json.load(open(f"{SRC}/landmarks.json"))
over = json.load(open(f"{SRC}/over.json"))
over_by_id = {e["id"]: e for e in over["elements"] if e.get("geometry")}

landmarks = {}
for k, v in lm_raw.items():
    if v["geom_type"] == "Polygon":
        landmarks[k] = {"pts": ring_from([(la, lo) for lo, la in v["geom"][0]])}
    else:
        landmarks[k] = {"pt": proj(v["lat"], v["lon"])}
for k, wid in {"zuraw": 96702317, "zielona_brama": 60064091, "dworzec": 60147322, "politechnika": 88442684,
               "katedra_oliwska": 168908193, "spichlerz_krolewski": 67810600, "spichlerz_miedz": 67850723}.items():
    g = over_by_id[wid]["geometry"]
    landmarks[k] = {"pts": ring_from([(p["lat"], p["lon"]) for p in g])}
for k in landmarks:
    if "pts" in landmarks[k]:
        landmarks[k]["c"] = [round(x, 2) for x in centroid(landmarks[k]["pts"])]
    else:
        landmarks[k]["c"] = landmarks[k]["pt"]

# Obiekty modelowane ręcznie: zwykłe budynki w ich obrysie pomijamy
MODELLED = ["mariacka", "zuraw", "zielona_brama", "zlota_brama", "brama_wyzynna", "katownia", "baszta_lazienna",
            "dwor_artusa", "ratusz_gm", "katarzyna", "brygida", "wielki_mlyn", "hala_targowa", "teatr_szekspirowski",
            "muzeum_iiws", "ecs", "latarnia", "katedra_oliwska", "dworzec", "politechnika", "stadion", "ergo_arena"]
EXCL_CIRCLES = [(-298, -214, 28), (-311, -137, 15)]  # Olivia Business Centre / Hala / McDonald's, Alchemia

FORCE = {"filharmonia": "b", "spichlerz_krolewski": "b", "spichlerz_miedz": "b", "forum": "g", "manhattan": "g",
         "galeria_baltycka": "s", "amberexpo": "w", "opera": "w", "ug_biblioteka": "g"}
seen = set()
items = []
for fn in sorted(glob.glob(f"{SRC}/tiles/t_*.json")):
    for e in json.load(open(fn))["elements"]:
        if e["id"] in seen or not e.get("geometry"):
            continue
        seen.add(e["id"])
        t = e.get("tags", {})
        if t.get("building") in ("construction", "ruins", "no", "roof", "carport") or t.get("location") == "underground":
            continue
        g = e["geometry"]
        r = ring_from([(p["lat"], p["lon"]) for p in g])
        if len(r) < 3:
            continue
        a = area(r)
        if a < 0.35:
            continue
        c = centroid(r)
        if any(math.hypot(c[0] - x, c[1] - z) < rr for x, z, rr in EXCL_CIRCLES):
            continue
        if any("pts" in landmarks[k] and pip(c, landmarks[k]["pts"]) for k in MODELLED):
            continue
        if e["id"] in (96702317, 60064091, 60147322, 88442684, 168908193):
            continue
        b = t.get("building", "yes")
        forced = next((cl for k, cl in FORCE.items() if "pts" in landmarks.get(k, {}) and pip(c, landmarks[k]["pts"])), None)
        la = sum(p["lat"] for p in g) / len(g)
        lo = sum(p["lon"] for p in g) / len(g)
        name = t.get("name", "")
        if forced:
            cls = forced
        elif b in ("church", "chapel", "cathedral") or "Spichlerz" in name or t.get("historic") in ("building", "city_gate", "tower"):
            cls = "b"  # cegła
        elif OLD_TOWN[0] <= la <= OLD_TOWN[1] and OLD_TOWN[2] <= lo <= OLD_TOWN[3] and a < 40:
            cls = "o"  # kamienice Głównego Miasta
        elif b in ("industrial", "warehouse", "manufacture", "hangar", "garage", "garages", "shed", "service"):
            cls = "i"
        elif b in ("office", "commercial", "retail", "supermarket") and a > 30:
            cls = "g"  # szkło / usługi
        else:
            cls = "r"
        h = min(26.0, max(0.5, height_m(t) * SCALE * EXAG))
        if cls == "o":
            h = max(h, 2.6)
        items.append({"p": [[round(x, 2), round(z, 2)] for x, z in r], "h": round(h, 2), "c": cls})


def join_ways(ways):
    """Skleja otwarte łamane (listy (lat, lon)) w zamknięte pierścienie."""
    ways = [list(w) for w in ways if len(w) >= 2]
    rings = []
    while ways:
        cur = ways.pop(0)
        changed = True
        while cur[0] != cur[-1] and changed:
            changed = False
            for i, w in enumerate(ways):
                if w[0] == cur[-1]:
                    cur += w[1:]
                elif w[-1] == cur[-1]:
                    cur += w[::-1][1:]
                elif w[-1] == cur[0]:
                    cur = w[:-1] + cur
                elif w[0] == cur[0]:
                    cur = w[::-1][:-1] + cur
                else:
                    continue
                ways.pop(i)
                changed = True
                break
        if len(cur) >= 4:
            rings.append(cur)
    return rings


water = []
def add_water(outers, inners):
    for o in outers:
        r = ring_from(o)
        if len(r) < 3 or abs(area(r)) < 3:
            continue
        holes = []
        for h in inners:
            hr = ring_from(h)
            if len(hr) >= 3 and pip(centroid(hr), r):
                holes.append(hr)
        water.append({"o": r, "h": holes})

wj = json.load(open(f"{SRC}/water.json"))
for e in wj["elements"]:
    if e["type"] == "way" and e.get("geometry"):
        g = [(p["lat"], p["lon"]) for p in e["geometry"]]
        if g[0] == g[-1]:
            add_water([g], [])
for e in json.load(open(f"{SRC}/water_rel.json"))["elements"]:
    ms = e.get("members", [])
    outer = [[(p["lat"], p["lon"]) for p in m["geometry"]] for m in ms if m.get("role") == "outer" and m.get("geometry")]
    inner = [[(p["lat"], p["lon"]) for p in m["geometry"]] for m in ms if m.get("role") == "inner" and m.get("geometry")]
    add_water(join_ways(outer), join_ways(inner))
print(len(water), "akwenów")

json.dump({"buildings": items, "landmarks": landmarks, "water": water}, open(OUT, "w"), ensure_ascii=False, separators=(",", ":"))
from collections import Counter
print(len(items), "budynków", Counter(i["c"] for i in items), "wierzchołków", sum(len(i["p"]) for i in items))
