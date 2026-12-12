"""Simulation, Prüfungen und Löschwasser-Szenario."""
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
import wntr

from .config import DIURNAL_PATTERN, SETTINGS


def run(wn):
    """Startet EPANET über WNTR in einem temporären Ordner."""
    with tempfile.TemporaryDirectory() as tmp:
        sim = wntr.sim.EpanetSimulator(wn)
        return sim.run_sim(file_prefix=str(Path(tmp) / "sim"))


def peak_hour():
    """Stunde mit dem höchsten Faktor der Tagesganglinie."""
    return int(np.argmax(DIURNAL_PATTERN))


def evaluate_24h(wn, results, settings=SETTINGS):
    """Druck je Knoten und Geschwindigkeit je Leitung über 24 h auswerten."""
    pressure = results.node["pressure"][wn.junction_name_list]
    flow = results.link["flowrate"][wn.pipe_name_list]
    velocity = results.link["velocity"][wn.pipe_name_list].abs()
    demand = results.node["demand"]

    nodes = pd.DataFrame({
        "node_id": pressure.columns,
        "p_min_m": pressure.min().round(2).values,
        "p_max_m": pressure.max().round(2).values,
        "p_min_hour": (pressure.idxmin() / 3600).astype(int).values,
    })
    nodes["p_min_bar"] = (nodes["p_min_m"] / 10.0).round(2)
    nodes["p_max_bar"] = (nodes["p_max_m"] / 10.0).round(2)
    status = np.where(nodes["p_min_m"] < settings.min_pressure_m, "Druckmangel",
                      np.where(nodes["p_max_m"] > settings.max_pressure_m, "Überdruck", "ok"))
    nodes["status"] = status

    pipes = pd.DataFrame({
        "pipe_id": velocity.columns,
        "v_max_ms": velocity.max().round(3).values,
        "q_max_lps": (flow.abs().max() * 1000).round(2).values,
    })
    pipes["status"] = np.where(pipes["v_max_ms"] > settings.max_velocity_ms, "zu schnell",
                               np.where(pipes["v_max_ms"] < settings.stagnation_velocity_ms,
                                        "Stagnationsgefahr", "ok"))

    total = demand[wn.junction_name_list].sum(axis=1) * 1000.0
    summary = {
        "Q_mittel_lps": round(float(total.mean()), 2),
        "Q_spitze_lps": round(float(total.max()), 2),
        "Spitzenstunde": int(total.idxmax() / 3600),
        "Tagesverbrauch_m3": round(float(total.mean()) * 86.4, 1),
    }
    return nodes, pipes, summary


def _steady_at_peak(wn, extra_node=None, extra_lps=0.0):
    """Ein stationärer Lauf in der Spitzenstunde, optional mit Zusatzentnahme."""
    hour = peak_hour()
    duration = wn.options.time.duration
    start = wn.options.time.pattern_start
    wn.options.time.duration = 0
    wn.options.time.pattern_start = hour * 3600
    added = None
    if extra_node is not None and extra_lps > 0:
        junction = wn.get_node(extra_node)
        junction.demand_timeseries_list.append((extra_lps / 1000.0, None, "loeschwasser"))
        added = junction
    results = run(wn)
    if added is not None:
        added.demand_timeseries_list.remove_category("loeschwasser")
    wn.options.time.duration = duration
    wn.options.time.pattern_start = start
    return results


def pressure_at_peak(wn, node, extra_lps):
    """Druck am Knoten in der Spitzenstunde bei zusätzlicher Entnahme extra_lps."""
    res = _steady_at_peak(wn, node, extra_lps)
    return float(res.node["pressure"][node].iloc[0])


def available_fire_flow(wn, node, settings=SETTINGS, tol_m3h=0.5):
    """Größte Entnahme (m³/h) am Knoten, bei der der Restdruck noch erreicht wird."""
    target = settings.fire_residual_pressure_m
    hi = settings.fire_flow_search_max_m3h
    if pressure_at_peak(wn, node, hi / 3.6) >= target:
        return hi
    if pressure_at_peak(wn, node, 0.0) < target:
        return 0.0
    lo = 0.0
    while hi - lo > tol_m3h:
        mid = (lo + hi) / 2.0
        if pressure_at_peak(wn, node, mid / 3.6) >= target:
            lo = mid
        else:
            hi = mid
    return round(lo, 1)


def fire_flow_table(wn, hydrant_nodes, settings=SETTINGS):
    """Verfügbare Löschwassermenge und Restdruck je Hydrant."""
    rows = []
    q_req = settings.fire_flow_m3h
    for row in hydrant_nodes.itertuples():
        q_av = available_fire_flow(wn, row.node_id, settings)
        p_req = pressure_at_peak(wn, row.node_id, q_req / 3.6)
        rows.append({
            "hydrant_id": row.hydrant_id,
            "node_id": row.node_id,
            "Q_verfuegbar_m3h": q_av,
            "p_bei_bedarf_m": round(p_req, 2),
            "status": "ausreichend" if q_av >= q_req else "nicht ausreichend",
        })
    return pd.DataFrame(rows)


def fire_scenario(wn, node, settings=SETTINGS):
    """Löschwasser-Szenario in der Spitzenstunde mit druckabhängiger Entnahme (PDD).

    Der Löschwasserbedarf wird am Knoten angesetzt. Mit PDD liefert ein Knoten nur so viel,
    wie der Druck zulässt – es entstehen keine negativen Drücke, und man sieht,
    wie viel Löschwasser tatsächlich ankommt.
    Rückgabe: (Druck je Knoten, Geschwindigkeit je Leitung, gelieferte Löschwassermenge m³/h)
    """
    hyd = wn.options.hydraulic
    old = (hyd.demand_model, hyd.required_pressure, hyd.minimum_pressure, hyd.pressure_exponent)
    hyd.demand_model = "PDD"
    hyd.required_pressure = settings.fire_residual_pressure_m
    hyd.minimum_pressure = 0.0
    hyd.pressure_exponent = 0.5
    fire_lps = settings.fire_flow_m3h / 3.6
    base_lps = wn.get_node(node).demand_timeseries_list.at(peak_hour() * 3600) * 1000.0
    res = _steady_at_peak(wn, node, fire_lps)
    hyd.demand_model, hyd.required_pressure, hyd.minimum_pressure, hyd.pressure_exponent = old
    p = res.node["pressure"][wn.junction_name_list].iloc[0]
    v = res.link["velocity"][wn.pipe_name_list].iloc[0].abs()
    delivered_lps = float(res.node["demand"][node].iloc[0]) * 1000.0
    fire_delivered = delivered_lps * fire_lps / (fire_lps + base_lps) * 3.6
    return p.round(2), v.round(3), round(fire_delivered, 1)
