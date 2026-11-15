"""Pobiera z Nominatim (OSM) współrzędne i obrysy charakterystycznych budynków Gdańska. Użycie: python3 -I osm_fetch_landmarks.py <katalog>/landmarks.json"""
import json
import sys
import time
import urllib.parse
import urllib.request

QUERIES = {
    "mariacka": "Bazylika Mariacka, Gdańsk",
    "zuraw": "Żuraw, Gdańsk",
    "zielona_brama": "Zielona Brama, Gdańsk",
    "zlota_brama": "Złota Brama, Gdańsk",
    "brama_wyzynna": "Brama Wyżynna, Gdańsk",
    "katownia": "Katownia, Gdańsk",
    "dwor_artusa": "Dwór Artusa, Gdańsk",
    "ratusz_gm": "Ratusz Głównego Miasta, Gdańsk",
    "katarzyna": "Kościół św. Katarzyny, Gdańsk",
    "brygida": "Kościół św. Brygidy, Gdańsk",
    "wielki_mlyn": "Wielki Młyn, Gdańsk",
    "hala_targowa": "Hala Targowa, Gdańsk",
    "teatr_szekspirowski": "Gdański Teatr Szekspirowski",
    "muzeum_iiws": "Muzeum II Wojny Światowej, Gdańsk",
    "ecs": "Europejskie Centrum Solidarności, Gdańsk",
    "pomnik_stoczniowcow": "Pomnik Poległych Stoczniowców, Gdańsk",
    "filharmonia": "Polska Filharmonia Bałtycka, Gdańsk",
    "amber_sky": "AmberSky, Gdańsk",
    "forum": "Forum Gdańsk",
    "dworzec": "Gdańsk Główny, dworzec",
    "latarnia": "Latarnia Morska Gdańsk Nowy Port",
    "katedra_oliwska": "Archikatedra Oliwska, Gdańsk",
    "politechnika": "Gmach Główny Politechniki Gdańskiej",
    "stadion": "Polsat Plus Arena Gdańsk",
    "amberexpo": "AmberExpo, Gdańsk",
    "opera": "Opera Bałtycka, Gdańsk",
    "manhattan": "Centrum Handlowe Manhattan, Gdańsk",
    "garnizon": "Garnizon Kultury, Gdańsk",
    "galeria_baltycka": "Galeria Bałtycka, Gdańsk",
    "falowiec": "Falowiec, Obrońców Wybrzeża, Gdańsk",
    "ug_biblioteka": "Biblioteka Uniwersytetu Gdańskiego",
    "ergo_arena": "Ergo Arena, Gdańsk",
    "zieleniak": "Zieleniak, Gdańsk Wrzeszcz",
    "kosciol_wrzeszcz": "Kościół Najświętszego Serca Pana Jezusa, Gdańsk Wrzeszcz",
    "spichlerze": "Spichlerz Błękitny Baranek, Gdańsk",
    "brama_stoczni": "Brama nr 2 Stoczni Gdańskiej",
    "hevelianum": "Hevelianum, Gdańsk",
    "baszta_lazienna": "Wieża Więzienna, Gdańsk",
}

out = {}
for key, q in QUERIES.items():
    url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(
        {"q": q, "format": "jsonv2", "limit": 3, "polygon_geojson": 1, "countrycodes": "pl"}
    )
    req = urllib.request.Request(url, headers={"User-Agent": "gogdansk-video-landmarks/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            res = json.load(r)
    except Exception as exc:  # noqa: BLE001
        print(key, "ERR", exc, file=sys.stderr)
        res = []
    best = None
    for item in res:
        if "Gdańsk" in item.get("display_name", ""):
            best = item
            break
    if best:
        geo = best.get("geojson", {})
        out[key] = {
            "query": q,
            "name": best.get("name"),
            "lat": float(best["lat"]),
            "lon": float(best["lon"]),
            "type": f"{best.get('category')}/{best.get('type')}",
            "geom_type": geo.get("type"),
            "geom": geo.get("coordinates"),
        }
        print(f"{key:22s} {best['lat']:>11} {best['lon']:>11} {geo.get('type'):12} {best.get('name')}")
    else:
        print(f"{key:22s} BRAK")
    time.sleep(1.1)

json.dump(out, open(sys.argv[1], "w"), ensure_ascii=False)
