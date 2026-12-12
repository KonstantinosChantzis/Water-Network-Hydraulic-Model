"""Lädt echte offene Daten (OpenStreetMap) für einen Ausschnitt und baut daraus
ein Netz-Gerüst im selben Format wie data/water_network.gpkg.

Echte Wassernetze sind nicht öffentlich. Dieses Skript nutzt deshalb:
  * Straßen aus OpenStreetMap  → Leitungen entlang der Straßen (Annahme DN 100/150)
  * Hydranten aus OpenStreetMap (emergency=fire_hydrant)
  * optional ein DGM als GeoTIFF (z. B. DGM1 von OpenGeodata.NRW) für die Geländehöhen
Die Gebäude (Einwohner) und den Hochbehälter musst du selbst ergänzen oder anpassen.

Aufruf (Internet nötig):
  python scripts/00_download_real_data.py --bbox 7.08 51.46 7.10 51.47 --dgm dgm1.tif
Danach:
  python scripts/02_run_model.py   (vorher DATA-Pfad auf data/osm_network.gpkg setzen)
"""
import argparse
import json
import urllib.parse
import urllib.request
from pathlib import Path

import geopandas as gpd
import networkx as nx
from shapely.geometry import LineString, Point

REPO = Path(__file__).resolve().parents[1]
OUT = REPO / "data" / "osm_network.gpkg"
OVERPASS = "https://overpass-api.de/api/interpreter"
CRS = "EPSG:25832"


def overpass(query):
    data = urllib.parse.urlencode({"data": query}).encode()
    req = urllib.request.Request(OVERPASS, data=data, headers={"User-Agent": "Water-Network-Hydraulic-Model"})
    with urllib.request.urlopen(req, timeout=180) as resp:  # nosec B310 - feste HTTPS-Adresse
        return json.loads(resp.read().decode("utf-8"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bbox", nargs=4, type=float, required=True, metavar=("LON_MIN", "LAT_MIN", "LON_MAX", "LAT_MAX"))
    ap.add_argument("--dgm", type=Path, default=None, help="optional: DGM als GeoTIFF in EPSG:25832")
    ap.add_argument("--reservoir-head", type=float, default=145.0, help="Wasserspiegel Hochbehälter (m ü. NHN)")
    args = ap.parse_args()
    w, s, e, n = args.bbox
    bbox = f"{s},{w},{n},{e}"
    q = (f'[out:json][timeout:120];(way["highway"~"residential|tertiary|secondary|primary|unclassified|living_street"]'
         f'({bbox});node["emergency"="fire_hydrant"]({bbox}););out geom;')
    osm = overpass(q)

    g = nx.Graph()
    hydrants = []
    for el in osm["elements"]:
        if el["type"] == "way":
            coords = [(p["lon"], p["lat"]) for p in el["geometry"]]
            main_road = el.get("tags", {}).get("highway") in ("primary", "secondary", "tertiary")
            for a, b in zip(coords[:-1], coords[1:]):
                g.add_edge(a, b, dn=150 if main_road else 100)
        elif el["type"] == "node":
            hydrants.append(Point(el["lon"], el["lat"]))

    # Nur der größte zusammenhängende Teil, Zwischenpunkte bleiben als Knoten
    g = g.subgraph(max(nx.connected_components(g), key=len)).copy()
    pts = gpd.GeoSeries([Point(c) for c in g.nodes], crs="EPSG:4326").to_crs(CRS)
    ids = {c: f"N{i:05d}" for i, c in enumerate(g.nodes)}
    xy = dict(zip(g.nodes, pts))

    elev = {c: 80.0 for c in g.nodes}
    if args.dgm is not None:
        import rasterio
        with rasterio.open(args.dgm) as src:
            for c, v in zip(g.nodes, src.sample([(p.x, p.y) for p in pts])):
                elev[c] = round(float(v[0]), 2)

    nodes = gpd.GeoDataFrame([{"node_id": ids[c], "node_type": "junction", "elevation_m": elev[c],
                               "geometry": xy[c]} for c in g.nodes], crs=CRS)
    # Hochbehälter: Platzhalter am höchsten Knoten, bitte anpassen
    top = max(g.nodes, key=lambda c: elev[c])
    res_pt = Point(xy[top].x + 50, xy[top].y + 50)
    nodes.loc[len(nodes)] = {"node_id": "HB1", "node_type": "reservoir", "elevation_m": args.reservoir_head,
                             "geometry": res_pt}
    rows = []
    for k, (a, b, d) in enumerate(g.edges(data=True), start=1):
        geom = LineString([xy[a], xy[b]])
        rows.append({"pipe_id": f"L{k:05d}", "from_node": ids[a], "to_node": ids[b], "dn_mm": d["dn"],
                     "material": "GGG", "year_built": 1990, "length_m": round(geom.length, 1), "geometry": geom})
    rows.append({"pipe_id": "L_HB1", "from_node": "HB1", "to_node": ids[top], "dn_mm": 300, "material": "ST",
                 "year_built": 1980, "length_m": 70.7, "geometry": LineString([res_pt, xy[top]])})
    pipes = gpd.GeoDataFrame(rows, crs=CRS)
    hyd = gpd.GeoDataFrame({"hydrant_id": [f"H{i:03d}" for i in range(1, len(hydrants) + 1)],
                            "hydrant_type": "OSM"}, geometry=hydrants, crs="EPSG:4326").to_crs(CRS)
    # Gebäude: leere Vorlage – mit eigenen Daten (z. B. Hausumringe + Einwohner) füllen
    bld = gpd.GeoDataFrame({"building_id": [], "use": [], "residents": [], "demand_m3_day": []},
                           geometry=[], crs=CRS)

    if OUT.exists():
        OUT.unlink()
    nodes.to_file(OUT, layer="nodes", driver="GPKG")
    pipes.to_file(OUT, layer="pipes", driver="GPKG")
    hyd.to_file(OUT, layer="hydrants", driver="GPKG")
    bld.to_file(OUT, layer="buildings", driver="GPKG")
    print(f"Knoten {len(nodes)}, Leitungen {len(pipes)}, Hydranten {len(hyd)} → {OUT.relative_to(REPO)}")


if __name__ == "__main__":
    main()
