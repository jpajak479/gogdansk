#!/usr/bin/env bash
# Pobiera z Overpass obrysy wód (drogi i relacje) oraz brakujące obrysy landmarków do katalogu $1.
set -euo pipefail
D="$1"; mkdir -p "$D"
BB="54.342,18.552,54.432,18.675"
q() { curl -sf -A "gogdansk-video/1.0" --data-urlencode "data=$1" https://overpass-api.de/api/interpreter -o "$2"; }
q "[out:json][timeout:120];(way[\"natural\"=\"water\"]($BB);way[\"waterway\"=\"riverbank\"]($BB););out tags geom;" "$D/water.json"
sleep 5
q "[out:json][timeout:120];(relation[\"natural\"=\"water\"]($BB);relation[\"waterway\"=\"riverbank\"]($BB);relation[\"landuse\"=\"basin\"]($BB););out body geom;" "$D/water_rel.json"
sleep 5
q "[out:json][timeout:60];(way(96702317);way(60064091);way(60147322);way(88442684);way(168908193);way(67810600);way(67850723););out tags geom;" "$D/over.json"
