"""Baut das EPANET-Modell, simuliert 24 h und rechnet das Löschwasser-Szenario.

Eingabe:  data/water_network.gpkg (oder eigene Daten mit denselben Feldern)
Ausgabe:  results/water_network.inp            – EPANET-Modell
          results/hydraulic_results.xlsx       – Kennzahlen, Knoten, Leitungen, Löschwasser, Gebäude
          results/hydraulic_results.gpkg       – Ergebnislayer für QGIS
          results/*.csv
          results/fire_scenario.csv            – Drücke im Löschwasser-Szenario
"""
import argparse
import json
import sys
from pathlib import Path

import geopandas as gpd
import pandas as pd
import wntr

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from water_model import analysis, model  # noqa: E402
from water_model.config import SETTINGS  # noqa: E402

DATA = REPO / "data" / "water_network.gpkg"
RES = REPO / "results"


def main(data_path=DATA):
    RES.mkdir(exist_ok=True)
    nodes = gpd.read_file(data_path, layer="nodes")
    pipes = gpd.read_file(data_path, layer="pipes")
    buildings = gpd.read_file(data_path, layer="buildings")
    hydrants = gpd.read_file(data_path, layer="hydrants")

    # 1) Verbrauchszuordnung Gebäude → nächster Knoten
    bld_table, per_node = model.allocate_demand(nodes, buildings)
    hyd_nodes = model.assign_hydrants(nodes, hydrants)

    # 2) Modell aufbauen und als EPANET-Datei schreiben
    wn = model.build_model(nodes, pipes, per_node)
    wntr.network.write_inpfile(wn, str(RES / "water_network.inp"), units="LPS")

    # 3) 24-h-Simulation
    results = analysis.run(wn)
    node_res, pipe_res, summary = analysis.evaluate_24h(wn, results)

    # 4) Löschwasser je Hydrant und Szenario am kritischsten Hydranten
    fire = analysis.fire_flow_table(wn, hyd_nodes)
    critical = fire.sort_values("Q_verfuegbar_m3h").iloc[0]
    p_fire, v_fire, q_delivered = analysis.fire_scenario(wn, critical["node_id"])
    fire_scen = pd.DataFrame({"node_id": p_fire.index, "p_loeschfall_m": p_fire.values})
    p_peak = analysis._steady_at_peak(wn).node["pressure"][wn.junction_name_list].iloc[0]
    fire_scen["p_spitze_m"] = p_peak.round(2).values
    fire_scen["druckabfall_m"] = (fire_scen["p_spitze_m"] - fire_scen["p_loeschfall_m"]).round(2)

    # --- Tabellen zusammenführen ---------------------------------------
    node_out = nodes[nodes["node_type"] == "junction"][["node_id", "elevation_m", "geometry"]]
    node_out = node_out.merge(node_res, on="node_id")
    node_out["demand_mean_lps"] = node_out["node_id"].map(per_node).fillna(0.0).round(3)
    node_out = node_out.merge(fire_scen[["node_id", "p_loeschfall_m"]], on="node_id")
    pipe_out = pipes.merge(pipe_res, on="pipe_id", how="left")
    pipe_out = pipe_out.merge(pd.DataFrame({"pipe_id": v_fire.index, "v_loeschfall_ms": v_fire.values}),
                              on="pipe_id", how="left")
    hyd_out = hydrants.merge(fire, on="hydrant_id")

    n_junction = len(node_out)
    kennzahlen = [
        ("Knoten (Verbrauch)", n_junction, ""),
        ("Leitungen", len(pipe_out), ""),
        ("Leitungslänge", round(float(pipe_out["length_m"].sum()) / 1000.0, 2), "km"),
        ("Gebäude zugeordnet", len(bld_table), ""),
        ("Einwohner", int(bld_table["residents"].sum()), ""),
        ("Tagesverbrauch", summary["Tagesverbrauch_m3"], "m³/d"),
        ("Mittlerer Verbrauch", summary["Q_mittel_lps"], "l/s"),
        ("Spitzenverbrauch", summary["Q_spitze_lps"], "l/s"),
        ("Spitzenstunde", summary["Spitzenstunde"], "Uhr"),
        ("Kleinster Druck", round(float(node_out["p_min_m"].min()), 2), "m"),
        ("Größter Druck", round(float(node_out["p_max_m"].max()), 2), "m"),
        (f"Knoten mit Druckmangel (< {SETTINGS.min_pressure_m:.0f} m)",
         int((node_out["status"] == "Druckmangel").sum()), ""),
        (f"Knoten mit Überdruck (> {SETTINGS.max_pressure_m:.0f} m)",
         int((node_out["status"] == "Überdruck").sum()), ""),
        ("Größte Geschwindigkeit", round(float(pipe_out["v_max_ms"].max()), 3), "m/s"),
        (f"Leitungen zu schnell (> {SETTINGS.max_velocity_ms} m/s)",
         int((pipe_out["status"] == "zu schnell").sum()), ""),
        (f"Leitungen mit Stagnationsgefahr (< {SETTINGS.stagnation_velocity_ms} m/s)",
         int((pipe_out["status"] == "Stagnationsgefahr").sum()), ""),
        ("Hydranten geprüft", len(fire), ""),
        (f"Hydranten ausreichend (≥ {SETTINGS.fire_flow_m3h:.0f} m³/h bei "
         f"{SETTINGS.fire_residual_pressure_m / 10:.1f} bar)", int((fire["status"] == "ausreichend").sum()), ""),
        ("Hydranten nicht ausreichend", int((fire["status"] != "ausreichend").sum()), ""),
        ("Löschwasser-Szenario am Hydranten", critical["hydrant_id"], ""),
        ("Löschwasser geliefert (Szenario, PDD)", q_delivered, "m³/h"),
        ("Kleinster Druck im Löschfall", round(float(fire_scen["p_loeschfall_m"].min()), 2), "m"),
        ("Knoten unter 1,5 bar im Löschfall",
         int((fire_scen["p_loeschfall_m"] < SETTINGS.fire_residual_pressure_m).sum()), ""),
    ]
    kz = pd.DataFrame(kennzahlen, columns=["Kennzahl", "Wert", "Einheit"])

    # --- Export ----------------------------------------------------------
    with pd.ExcelWriter(RES / "hydraulic_results.xlsx", engine="openpyxl") as xw:
        kz.to_excel(xw, sheet_name="Kennzahlen", index=False)
        node_out.drop(columns="geometry").to_excel(xw, sheet_name="Knoten", index=False)
        pipe_out.drop(columns="geometry").to_excel(xw, sheet_name="Leitungen", index=False)
        fire.to_excel(xw, sheet_name="Löschwasser", index=False)
        fire_scen.to_excel(xw, sheet_name="Löschwasser-Szenario", index=False)
        bld_table.to_excel(xw, sheet_name="Verbrauchszuordnung", index=False)
        for ws in xw.book.worksheets:
            for col in ws.columns:
                width = max(len(str(c.value)) if c.value is not None else 0 for c in col)
                ws.column_dimensions[col[0].column_letter].width = min(max(10, width + 2), 60)
            ws.freeze_panes = "A2"

    gpkg = RES / "hydraulic_results.gpkg"
    if gpkg.exists():
        gpkg.unlink()
    gpd.GeoDataFrame(node_out, crs=SETTINGS.crs).to_file(gpkg, layer="knoten_druck", driver="GPKG")
    gpd.GeoDataFrame(pipe_out, crs=SETTINGS.crs).to_file(gpkg, layer="leitungen_geschwindigkeit", driver="GPKG")
    gpd.GeoDataFrame(hyd_out, crs=SETTINGS.crs).to_file(gpkg, layer="hydranten_loeschwasser", driver="GPKG")

    kz.to_csv(RES / "kennzahlen.csv", index=False, sep=";", encoding="utf-8-sig")
    node_out.drop(columns="geometry").to_csv(RES / "knoten_druck.csv", index=False, sep=";", encoding="utf-8-sig")
    pipe_out.drop(columns="geometry").to_csv(RES / "leitungen_geschwindigkeit.csv", index=False, sep=";",
                                             encoding="utf-8-sig")
    fire.to_csv(RES / "hydranten_loeschwasser.csv", index=False, sep=";", encoding="utf-8-sig")
    fire_scen.to_csv(RES / "fire_scenario.csv", index=False, sep=";", encoding="utf-8-sig")

    # Zeitreihe Gesamtverbrauch und Druck am kritischsten Knoten (für Grafiken)
    worst = node_out.sort_values("p_min_m").iloc[0]["node_id"]
    ts = pd.DataFrame({
        "stunde": (results.node["demand"].index / 3600).astype(int),
        "verbrauch_lps": (results.node["demand"][wn.junction_name_list].sum(axis=1) * 1000).round(2).values,
        "druck_kritisch_m": results.node["pressure"][worst].round(2).values,
    })
    ts.to_csv(RES / "zeitreihe.csv", index=False, sep=";", encoding="utf-8-sig")
    meta = {"kritischer_knoten": worst, "loeschwasser_hydrant": critical["hydrant_id"],
            "loeschwasser_knoten": critical["node_id"], "loeschwasser_geliefert_m3h": q_delivered}
    (RES / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    print(kz.to_string(index=False))
    print()
    print(fire.to_string(index=False))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, default=DATA, help="GeoPackage mit nodes, pipes, buildings, hydrants")
    main(ap.parse_args().data)
