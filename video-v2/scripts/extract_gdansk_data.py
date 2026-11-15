"""Ekstrakcja prawdziwych ulic (OSM), tras ZTM (GTFS + shapes) i ścieżek pieszych (walk.sqlite) do wideo.

Uruchamiany z katalogu `backend/` (np. `cd backend && .venv/bin/python ../video-v2/scripts/extract_gdansk_data.py`),
wykorzystuje wyłącznie lokalne dane w `backend/data/` — zero zapytań sieciowych.
"""

from __future__ import annotations

import glob
import json
import math
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from app.services.catalog import TimetableCatalog
from app.services.journey_service import plan_journeys
from app.services.rules import Rule
from app.services.stop_board import nearby_stops

LAT0 = 54.3830
LON0 = 18.6180
M_PER_LAT = 111320.0
M_PER_LON = 111320.0 * math.cos(math.radians(LAT0))
SCALE = 0.1  # 1 jednostka Three.js = 10 metrów

BOUNDS = (54.342, 54.432, 18.552, 18.675)  # min_lat, max_lat, min_lon, max_lon
HERO_WALK_BOXES = [
    (54.376, 54.389, 18.589, 18.611),  # Wrzeszcz / Galeria Bałtycka
    (54.350, 54.361, 18.638, 18.654),  # Dworzec Główny / Śródmieście
    (54.402, 54.414, 18.624, 18.645),  # Brzeźno / Czarny Dwór / Plaża
    (54.396, 54.408, 18.563, 18.580),  # Oliwa / Olivia Business Centre / Al. Grunwaldzka
]


def project(lat: float, lon: float) -> list[float]:
    """Rzutuje (lat, lon) na układ Three.js [x, z] (wschód = +x, północ = -z)."""
    x = round((lon - LON0) * M_PER_LON * SCALE, 2)
    z = round(-(lat - LAT0) * M_PER_LAT * SCALE, 2)
    return [x, z]


def in_box(lat: float, lon: float, box: tuple[float, float, float, float]) -> bool:
    return box[0] <= lat <= box[1] and box[2] <= lon <= box[3]


def _perp_dist(pt: list[float], a: list[float], b: list[float]) -> float:
    dx, dz = b[0] - a[0], b[1] - a[1]
    if dx == 0 and dz == 0:
        return math.hypot(pt[0] - a[0], pt[1] - a[1])
    t = ((pt[0] - a[0]) * dx + (pt[1] - a[1]) * dz) / (dx * dx + dz * dz)
    t = max(0.0, min(1.0, t))
    return math.hypot(pt[0] - (a[0] + t * dx), pt[1] - (a[1] + t * dz))


def rdp(pts: list[list[float]], eps: float) -> list[list[float]]:
    """Upraszcza łamaną algorytmem Ramer-Douglas-Peucker."""
    if len(pts) < 3:
        return pts
    max_d = -1.0
    idx = 0
    for i in range(1, len(pts) - 1):
        d = _perp_dist(pts[i], pts[0], pts[-1])
        if d > max_d:
            max_d = d
            idx = i
    if max_d > eps:
        left = rdp(pts[: idx + 1], eps)
        right = rdp(pts[idx:], eps)
        return left[:-1] + right
    return [pts[0], pts[-1]]


def extract_roads(osm_dir: Path) -> dict[str, list[list[list[float]]]]:
    arterial: list[list[list[float]]] = []
    local: list[list[list[float]]] = []
    foot: list[list[list[float]]] = []
    seen_ids: set[int] = set()

    arterial_types = {"trunk", "trunk_link", "primary", "primary_link", "secondary", "secondary_link"}
    local_types = {"tertiary", "tertiary_link", "residential", "living_street", "unclassified"}
    foot_types = {"footway", "pedestrian", "path", "steps", "cycleway"}

    for tile in sorted(glob.glob(str(osm_dir / "tile_*.json"))):
        with open(tile, encoding="utf-8") as fh:
            elements = json.load(fh)
        for el in elements:
            eid = el.get("id")
            if eid in seen_ids:
                continue
            tags = el.get("tags", {})
            hw = tags.get("highway")
            if hw not in arterial_types and hw not in local_types and hw not in foot_types:
                continue
            b = el.get("bounds")
            if b:
                if b["maxlat"] < BOUNDS[0] or b["minlat"] > BOUNDS[1] or b["maxlon"] < BOUNDS[2] or b["minlon"] > BOUNDS[3]:
                    continue
            geom = el.get("geometry") or []
            if len(geom) < 2:
                continue
            pts_ll = [(g["lat"], g["lon"]) for g in geom]
            if not any(in_box(la, lo, BOUNDS) for la, lo in pts_ll):
                continue

            if hw in arterial_types:
                pts = rdp([project(la, lo) for la, lo in pts_ll], 0.35)
                if len(pts) >= 2:
                    seen_ids.add(eid)
                    arterial.append(pts)
            elif hw in local_types:
                pts = rdp([project(la, lo) for la, lo in pts_ll], 0.45)
                if len(pts) >= 2:
                    seen_ids.add(eid)
                    local.append(pts)
            elif hw in foot_types and any(
                any(in_box(la, lo, hb) for la, lo in pts_ll) for hb in HERO_WALK_BOXES
            ):
                pts = rdp([project(la, lo) for la, lo in pts_ll], 0.25)
                if len(pts) >= 2:
                    seen_ids.add(eid)
                    foot.append(pts)

    return {"arterial": arterial, "local": local, "foot": foot}


def serialize_variant(v: Any) -> dict[str, Any]:
    legs_out: list[dict[str, Any]] = []
    for leg in v.legs:
        if leg.type == "walk":
            legs_out.append({
                "type": "walk",
                "minutes": leg.minutes,
                "method": leg.method,
                "to_name": leg.to_name,
                "path": rdp([project(la, lo) for la, lo in leg.path], 0.12) if leg.path else [],
            })
        else:
            legs_out.append({
                "type": "ride",
                "kind": leg.kind,
                "line": leg.line,
                "headsign": leg.headsign,
                "departs": leg.departs_at.strftime("%H:%M"),
                "arrives": leg.arrives_at.strftime("%H:%M"),
                "board": {"name": leg.board.name, "pt": project(leg.board.lat, leg.board.lon)},
                "alight": {"name": leg.alight.name, "pt": project(leg.alight.lat, leg.alight.lon)},
                "source": leg.source,
                "arrival_source": leg.arrival_source,
                "shape": rdp([project(la, lo) for la, lo in leg.shape], 0.25) if leg.shape else [],
            })
    return {
        "leave": v.leave_at.strftime("%H:%M"),
        "arrive": v.arrive_at.strftime("%H:%M"),
        "duration": v.duration_minutes,
        "transfers": v.transfers,
        "walk_minutes": v.walk_minutes,
        "labels": list(v.labels),
        "explanation": v.explanation,
        "legs": legs_out,
    }


def main() -> None:
    backend_dir = Path.cwd()
    if not (backend_dir / "data/timetable.sqlite").exists():
        raise SystemExit("Uruchom skrypt z katalogu backend/ (brak data/timetable.sqlite).")

    out_path = backend_dir.parent / "video-v2/data/gdansk.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    roads = extract_roads(backend_dir / "data/osm")

    cat = TimetableCatalog(
        backend_dir / "data/timetable.sqlite",
        shapes_path=backend_dir / "data/shapes.sqlite",
        walk_path=backend_dir / "data/walk.sqlite",
    )
    dt = datetime(2026, 11, 16, 8, 0, tzinfo=ZoneInfo("Europe/Warsaw"))

    places = {
        "dworzec": {"name": "Dworzec Główny", "lat": 54.3552, "lon": 18.6452, "pt": project(54.3552, 18.6452)},
        "brama": {"name": "Targ Węglowy", "lat": 54.3504, "lon": 18.6488, "pt": project(54.3504, 18.6488)},
        "politechnika": {"name": "Politechnika", "lat": 54.3715, "lon": 18.6190, "pt": project(54.3715, 18.6190)},
        "galeria": {"name": "Galeria Bałtycka", "lat": 54.3822, "lon": 18.5989, "pt": project(54.3822, 18.5989)},
        "wrzeszcz": {"name": "Wrzeszcz PKP", "lat": 54.3812, "lon": 18.6044, "pt": project(54.3812, 18.6044)},
        "czarny_dwor": {"name": "Czarny Dwór", "lat": 54.4036, "lon": 18.6152, "pt": project(54.4036, 18.6152)},
        "brzezno": {"name": "Plaża w Brzeźnie", "lat": 54.4072, "lon": 18.6391, "pt": project(54.4072, 18.6391)},
        "molo": {"name": "Molo w Brzeźnie", "lat": 54.4126, "lon": 18.6335, "pt": project(54.4126, 18.6335)},
        "jelitkowo": {"name": "Plaża w Jelitkowie", "lat": 54.4234, "lon": 18.5937, "pt": project(54.4234, 18.5937)},
        "arena": {"name": "Polsat Plus Arena", "lat": 54.3900, "lon": 18.6403, "pt": project(54.3900, 18.6403)},
        "falowiec": {"name": "Zaspa / Przymorze", "lat": 54.4035, "lon": 18.5980, "pt": project(54.4035, 18.5980)},
        "ratusz": {"name": "Główne Miasto", "lat": 54.3490, "lon": 18.6532, "pt": project(54.3490, 18.6532)},
        "obc": {"name": "Olivia Business Centre", "lat": 54.4028, "lon": 18.5716, "pt": project(54.4028, 18.5716)},
        "olivia_star": {"name": "Olivia Star", "lat": 54.4037, "lon": 18.5706, "pt": project(54.4037, 18.5706)},
        "hala_olivia": {"name": "Hala Olivia", "lat": 54.40132, "lon": 18.57212, "pt": project(54.40132, 18.57212)},
        "mcdonalds": {"name": "McDonald's", "lat": 54.40022, "lon": 18.57351, "pt": project(54.40022, 18.57351)},
        "alchemia": {"name": "Alchemia", "lat": 54.39527, "lon": 18.57000, "pt": project(54.39527, 18.57000)},
        "ug": {"name": "Uniwersytet Gdański", "lat": 54.3994, "lon": 18.5686, "pt": project(54.3994, 18.5686)},
        "oliwa_aleja": {"name": "Oliwa · Al. Grunwaldzka", "lat": 54.4085, "lon": 18.5675, "pt": project(54.4085, 18.5675)},
        "dlugi_targ": {"name": "Długi Targ", "lat": 54.3487, "lon": 18.6540, "pt": project(54.3487, 18.6540)},
        "przymorze": {"name": "Przymorze · Falowiec", "lat": 54.4058, "lon": 18.5990, "pt": project(54.4058, 18.5990)},
        "nowy_port": {"name": "Nowy Port · Latarnia", "lat": 54.4063, "lon": 18.6612, "pt": project(54.4063, 18.6612)},
        "plac_solidarnosci": {"name": "Plac Solidarności", "lat": 54.3610, "lon": 18.6490, "pt": project(54.3610, 18.6490)},
        "siedlce": {"name": "Siedlce", "lat": 54.3480, "lon": 18.6230, "pt": project(54.3480, 18.6230)},
    }

    def query(
        org: str, dst: str, via: str | None = None, rules: list[Rule] | None = None, at: datetime | None = None
    ) -> list[dict[str, Any]]:
        when = at or dt
        res, _, _ = plan_journeys(
            cat,
            (places[org]["lat"], places[org]["lon"]),
            (places[dst]["lat"], places[dst]["lon"]),
            when,
            45,
            when,
            None,
            rules=rules,
            via=(places[via]["lat"], places[via]["lon"]) if via else None,
        )
        return [serialize_variant(v) for v in res.variants]

    journeys = {
        "wrzeszcz_brzezno": query("wrzeszcz", "brzezno"),
        "galeria_brzezno": query("galeria", "brzezno"),
        "galeria_brzezno_rule158": query(
            "galeria",
            "brzezno",
            rules=[Rule(kind="penalty", line="158", minutes=10, note="korek na Czarny Dwór")],
        ),
        "galeria_jelitkowo": query("galeria", "jelitkowo"),
        "dworzec_via_galeria_brzezno": query("dworzec", "brzezno", via="galeria"),
        "dworzec_brzezno": query("dworzec", "brzezno"),
        "brzezno_obc": query("brzezno", "obc"),
        "brzezno_oliwa": query("brzezno", "oliwa_aleja"),
        # Śródmieście jako punkt wyjścia (wersja z makietą Gdańska, 2026-11-15)
        "dlugi_przymorze": query("dlugi_targ", "przymorze"),
        "dworzec_obc": query("dworzec", "obc"),
        "dworzec_via_galeria_obc": query("dworzec", "obc", via="galeria"),
        "dlugi_obc": query("dlugi_targ", "obc"),
        "dlugi_obc_rule6": query(
            "dlugi_targ",
            "obc",
            rules=[Rule(kind="penalty", line="6", minutes=10, note="korek na Al. Grunwaldzkiej")],
        ),
        "dlugi_brzezno": query("dlugi_targ", "brzezno"),
        "dlugi_jelitkowo": query("dlugi_targ", "jelitkowo"),
        # Scena 2: ten sam tramwaj 3 do Nowego Portu (wyjście 7:46 albo 7:51); scena 7: przesiadka 7 -> 10 na Dworcu
        "dlugi_nowyport": query("dlugi_targ", "nowy_port", at=datetime(2026, 11, 16, 7, 45, tzinfo=ZoneInfo("Europe/Warsaw"))),
        "solidarnosci_siedlce": query("plac_solidarnosci", "siedlce"),
    }

    nb_raw = nearby_stops(cat, places["dlugi_targ"]["lat"], places["dlugi_targ"]["lon"], 600, 4, dt, dt, None)
    nearby = [
        {
            "name": s.name,
            "pt": project(s.lat, s.lon),
            "distance_m": s.distance_m,
            "walk_minutes": s.walk_minutes,
            "departures": [
                {
                    "line": d.line,
                    "kind": d.kind,
                    "headsign": d.headsign,
                    "minutes_until": d.minutes_until,
                    "time": d.expected_at.strftime("%H:%M"),
                }
                for d in s.departures[:2]
            ],
        }
        for s in nb_raw
    ]

    tt = cat.timetable("20261116")
    stops = [
        {"name": st.name, "pt": project(st.lat, st.lon)}
        for st in tt.stops.values()
        if in_box(st.lat, st.lon, BOUNDS)
    ]

    # Linia brzegowa Zatoki Gdańskiej oraz zarys Motławy/Kanału Portowego (współrzędne geograficzne)
    coastline_ll = [
        (54.448, 18.545), (54.438, 18.568), (54.432, 18.584), (54.426, 18.597), (54.419, 18.613),
        (54.414, 18.627), (54.411, 18.638), (54.407, 18.653), (54.405, 18.668),
        (54.407, 18.679), (54.415, 18.695), (54.448, 18.695), (54.448, 18.545),
    ]
    beach_ll = [
        (54.446, 18.550), (54.436, 18.574), (54.426, 18.597), (54.419, 18.613),
        (54.413, 18.627), (54.410, 18.638), (54.406, 18.653),
    ]
    canal_ll = [
        (54.342, 18.658), (54.349, 18.659), (54.356, 18.660),
        (54.365, 18.665), (54.377, 18.664), (54.391, 18.662),
        (54.405, 18.668),
    ]

    payload = {
        "meta": {"date": "2026-11-16", "time": "08:00", "center": [LAT0, LON0]},
        "places": places,
        "coast": {
            "sea": [project(la, lo) for la, lo in coastline_ll],
            "beach": [project(la, lo) for la, lo in beach_ll],
            "canal": [project(la, lo) for la, lo in canal_ll],
            "pier": [project(54.4117, 18.6326), project(54.4133, 18.6345)],
        },
        "roads": roads,
        "stops": stops,
        "nearby": nearby,
        "journeys": journeys,
    }
    cat.close()

    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, separators=(",", ":"))
    size_kb = out_path.stat().st_size / 1024
    print(
        f"Zapisano {out_path} ({size_kb:.0f} KB): "
        f"arterial={len(roads['arterial'])}, local={len(roads['local'])}, "
        f"foot={len(roads['foot'])}, stops={len(stops)}"
    )


if __name__ == "__main__":
    main()
