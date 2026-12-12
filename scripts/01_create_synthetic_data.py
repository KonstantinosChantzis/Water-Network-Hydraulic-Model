"""Erzeugt ein fiktives Wassernetz im Raum Essen (EPSG:25832).

Ausgabe: data/water_network.gpkg mit den Layern
  nodes      – Knoten mit Geländehöhe (Hochbehälter als Typ "reservoir")
  pipes      – Leitungen mit DN, Werkstoff, Baujahr
  buildings  – Gebäude mit Einwohnern bzw. Gewerbeverbrauch
  hydrants   – Hydranten

Eingebaute, bekannte Fälle:
  * Hügelzone im Nordosten, nur über DN 80 versorgt → Druckmangel bei Spitzenverbrauch
  * Stichleitungen am Rand → Stagnationsgefahr
  * Hydranten an DN 80 → zu wenig Löschwasser
"""
from pathlib import Path

import geopandas as gpd
import numpy as np
from shapely.geometry import LineString, Point

REPO = Path(__file__).resolve().parents[1]
OUT = REPO / "data" / "water_network.gpkg"
CRS = "EPSG:25832"

# Fiktiver Ursprung im Raum Essen
X0, Y0 = 363200.0, 5701400.0
DX, DY = 120.0, 110.0
NI, NJ = 8, 6  # Knoten in x- und y-Richtung


def node_id(i, j):
    return f"K{j:02d}{i:02d}"


def main():
    rng = np.random.default_rng(42)

    # --- Knoten -------------------------------------------------------
    nodes = []
    for j in range(NJ):
        for i in range(NI):
            x = X0 + i * DX + rng.uniform(-12, 12)
            y = Y0 + j * DY + rng.uniform(-10, 10)
            elev = 68.0 + 4.0 * i + 3.0 * j + rng.uniform(-1.5, 1.5)
            if i >= 6 and j >= 4:
                elev += 12.0  # Hügelzone
            nodes.append({"node_id": node_id(i, j), "node_type": "junction",
                          "elevation_m": round(elev, 2), "geometry": Point(x, y)})
    # Stichleitungen am Rand (Sackgassen)
    stubs = [("S01", 0, 5, -1, 0), ("S02", 7, 0, 1, 0), ("S03", 3, 0, 0, -1)]
    stub_edges = []
    for sid, i, j, di, dj in stubs:
        base = next(n for n in nodes if n["node_id"] == node_id(i, j))
        prev = base["node_id"]
        for k in (1, 2):
            nid = f"{sid}_{k}"
            x = base["geometry"].x + di * 95.0 * k
            y = base["geometry"].y + dj * 90.0 * k
            nodes.append({"node_id": nid, "node_type": "junction",
                          "elevation_m": round(base["elevation_m"] + rng.uniform(-1.0, 1.0), 2),
                          "geometry": Point(x, y)})
            stub_edges.append((prev, nid))
            prev = nid
    # Hochbehälter südwestlich, höher gelegen
    nodes.append({"node_id": "HB1", "node_type": "reservoir", "elevation_m": 145.0,
                  "geometry": Point(X0 - 520.0, Y0 - 380.0)})
    nodes_gdf = gpd.GeoDataFrame(nodes, crs=CRS)
    pos = {n["node_id"]: n["geometry"] for n in nodes}

    # --- Leitungen ----------------------------------------------------
    removed = {(node_id(2, 2), node_id(3, 2)), (node_id(4, 3), node_id(4, 4)),
               (node_id(1, 4), node_id(2, 4))}
    # Hügelzone: Zuleitungen in die Zone entfernen, bis auf eine DN 80
    hill = {node_id(i, j) for i in (6, 7) for j in (4, 5)}
    edges = []
    for j in range(NJ):
        for i in range(NI):
            if i + 1 < NI:
                edges.append((node_id(i, j), node_id(i + 1, j)))
            if j + 1 < NJ:
                edges.append((node_id(i, j), node_id(i, j + 1)))
    pipes = []
    for a, b in edges:
        if (a, b) in removed:
            continue
        crosses = (a in hill) != (b in hill)
        if crosses and (a, b) != (node_id(5, 4), node_id(6, 4)):
            continue  # nur eine Verbindung in die Hügelzone
        ia, ja = int(a[3:5]), int(a[1:3])
        ib, jb = int(b[3:5]), int(b[1:3])
        if a in hill or b in hill:
            dn, mat, year = 80, "GG", 1962
        elif ja == jb == 0 or ia == ib == 0 or ja == jb == 2:
            dn, mat, year = 200, "GGG", 1985
        elif ia == ib == 4 or ja == jb == 4:
            dn, mat, year = 150, "GGG", 1991
        else:
            dn, mat, year = 100, "PE", 2004
        pipes.append((a, b, dn, mat, year))
    for a, b in stub_edges:
        pipes.append((a, b, 100, "PE", 2008))
    # Zubringer vom Hochbehälter
    pipes.append(("HB1", node_id(0, 0), 300, "ST", 1978))

    pipe_rows = []
    for k, (a, b, dn, mat, year) in enumerate(pipes, start=1):
        geom = LineString([pos[a], pos[b]])
        pipe_rows.append({"pipe_id": f"L{k:03d}", "from_node": a, "to_node": b, "dn_mm": dn,
                          "material": mat, "year_built": year,
                          "length_m": round(geom.length, 1), "geometry": geom})
    pipes_gdf = gpd.GeoDataFrame(pipe_rows, crs=CRS)

    # --- Gebäude ------------------------------------------------------
    bld = []
    k = 0
    for j in range(NJ - 1):
        for i in range(NI - 1):
            cx = X0 + (i + 0.5) * DX
            cy = Y0 + (j + 0.5) * DY
            for _ in range(int(rng.integers(5, 9))):
                k += 1
                x = cx + rng.uniform(-40, 40)
                y = cy + rng.uniform(-35, 35)
                residents = int(rng.integers(6, 42))
                bld.append({"building_id": f"G{k:04d}", "use": "Wohnen", "residents": residents,
                            "demand_m3_day": 0.0, "geometry": Point(x, y)})
    # Gewerbe / öffentliche Gebäude mit festem Tagesverbrauch
    for name, (i, j), q in [("Schule", (2, 1), 18.0), ("Gewerbe", (5, 1), 60.0),
                            ("Pflegeheim", (6, 4), 30.0), ("Gewerbe", (1, 3), 45.0)]:
        k += 1
        bld.append({"building_id": f"G{k:04d}", "use": name, "residents": 0, "demand_m3_day": q,
                    "geometry": Point(X0 + (i + 0.5) * DX + 8, Y0 + (j + 0.5) * DY - 6)})
    bld_gdf = gpd.GeoDataFrame(bld, crs=CRS)

    # --- Hydranten ----------------------------------------------------
    hyd_nodes = [node_id(1, 0), node_id(4, 0), node_id(7, 0), node_id(0, 2), node_id(3, 2),
                 node_id(6, 2), node_id(2, 4), node_id(4, 4), node_id(6, 4), node_id(7, 5),
                 node_id(1, 5), node_id(4, 5), "S02_2", "S01_2"]
    hyd = []
    for n, nid in enumerate(hyd_nodes, start=1):
        p = pos[nid]
        hyd.append({"hydrant_id": f"H{n:02d}", "hydrant_type": "Unterflur",
                    "geometry": Point(p.x + 4.0, p.y + 3.0)})
    hyd_gdf = gpd.GeoDataFrame(hyd, crs=CRS)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    if OUT.exists():
        OUT.unlink()
    nodes_gdf.to_file(OUT, layer="nodes", driver="GPKG")
    pipes_gdf.to_file(OUT, layer="pipes", driver="GPKG")
    bld_gdf.to_file(OUT, layer="buildings", driver="GPKG")
    hyd_gdf.to_file(OUT, layer="hydrants", driver="GPKG")
    print(f"Knoten: {len(nodes_gdf)}, Leitungen: {len(pipes_gdf)}, "
          f"Gebäude: {len(bld_gdf)} ({int(bld_gdf['residents'].sum())} Einwohner), "
          f"Hydranten: {len(hyd_gdf)}")
    print(f"Gespeichert: {OUT.relative_to(REPO)}")


if __name__ == "__main__":
    main()
