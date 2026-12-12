"""Aufbau des EPANET-Modells mit WNTR aus GIS-Layern.

Erwartete Felder:
  nodes:     node_id, node_type ("junction" | "reservoir"), elevation_m
  pipes:     pipe_id, from_node, to_node, dn_mm, material, length_m
  buildings: building_id, residents, demand_m3_day
  hydrants:  hydrant_id
"""
import numpy as np
import pandas as pd
import wntr

from .config import DIURNAL_PATTERN, HAZEN_WILLIAMS_C, SETTINGS


def building_demand_lps(buildings, liter_per_resident_day=SETTINGS.liter_per_resident_day):
    """Mittlerer Verbrauch je Gebäude in l/s (Einwohner + fester Tagesverbrauch)."""
    litres_day = buildings["residents"].astype(float) * liter_per_resident_day
    litres_day = litres_day + buildings["demand_m3_day"].astype(float) * 1000.0
    return litres_day / 86400.0


def nearest_node(points_xy, nodes_xy, node_ids):
    """Gibt für jeden Punkt die ID und den Abstand des nächsten Knotens zurück."""
    pts = np.asarray(points_xy, dtype=float)
    nds = np.asarray(nodes_xy, dtype=float)
    d = np.sqrt(((pts[:, None, :] - nds[None, :, :]) ** 2).sum(axis=2))
    idx = d.argmin(axis=1)
    return [node_ids[i] for i in idx], d[np.arange(len(pts)), idx]


def allocate_demand(nodes, buildings):
    """Ordnet jedem Gebäude den nächsten Verbrauchsknoten zu.

    Rückgabe: (Tabelle je Gebäude, Summe je Knoten in l/s)
    """
    junctions = nodes[nodes["node_type"] == "junction"]
    ids = junctions["node_id"].tolist()
    nxy = np.column_stack([junctions.geometry.x, junctions.geometry.y])
    bxy = np.column_stack([buildings.geometry.x, buildings.geometry.y])
    node_of, dist = nearest_node(bxy, nxy, ids)
    table = pd.DataFrame({
        "building_id": buildings["building_id"].values,
        "use": buildings["use"].values,
        "residents": buildings["residents"].values,
        "demand_lps": building_demand_lps(buildings).values,
        "node_id": node_of,
        "distance_m": np.round(dist, 1),
    })
    per_node = table.groupby("node_id")["demand_lps"].sum()
    return table, per_node


def assign_hydrants(nodes, hydrants):
    """Ordnet jeden Hydranten dem nächsten Knoten zu."""
    junctions = nodes[nodes["node_type"] == "junction"]
    ids = junctions["node_id"].tolist()
    nxy = np.column_stack([junctions.geometry.x, junctions.geometry.y])
    hxy = np.column_stack([hydrants.geometry.x, hydrants.geometry.y])
    node_of, dist = nearest_node(hxy, nxy, ids)
    return pd.DataFrame({"hydrant_id": hydrants["hydrant_id"].values, "node_id": node_of,
                         "distance_m": np.round(dist, 1)})


def build_model(nodes, pipes, demand_per_node, settings=SETTINGS):
    """Erzeugt ein WNTR-WaterNetworkModel (Hazen-Williams, l/s)."""
    wn = wntr.network.WaterNetworkModel()
    wn.options.hydraulic.headloss = "H-W"
    wn.options.hydraulic.inpfile_units = "LPS"
    # Große Netze mit vielen kurzen Leitungen (z. B. aus OpenStreetMap) brauchen mehr Iterationen;
    # bei fehlender Konvergenz rechnet EPANET weiter, statt abzubrechen
    wn.options.hydraulic.trials = 200
    wn.options.hydraulic.unbalanced = "CONTINUE"
    wn.options.hydraulic.unbalanced_value = 10
    wn.options.time.duration = settings.duration_h * 3600
    wn.options.time.hydraulic_timestep = settings.hydraulic_step_h * 3600
    wn.options.time.pattern_timestep = 3600
    wn.options.time.report_timestep = settings.hydraulic_step_h * 3600
    wn.add_pattern("tagesgang", DIURNAL_PATTERN)

    for row in nodes.itertuples():
        xy = (row.geometry.x, row.geometry.y)
        if row.node_type == "reservoir":
            wn.add_reservoir(row.node_id, base_head=float(row.elevation_m), coordinates=xy)
        else:
            q = float(demand_per_node.get(row.node_id, 0.0)) / 1000.0  # m³/s
            wn.add_junction(row.node_id, base_demand=q, demand_pattern="tagesgang",
                            elevation=float(row.elevation_m), coordinates=xy)
    for row in pipes.itertuples():
        c = HAZEN_WILLIAMS_C.get(row.material, 110.0)
        length = max(float(row.length_m), 1.0)  # sehr kurze Leitungen auf mind. 1 m setzen
        wn.add_pipe(row.pipe_id, row.from_node, row.to_node, length=length,
                    diameter=float(row.dn_mm) / 1000.0, roughness=c, minor_loss=0.0)
    return wn
