"""Tests mit kleinen Netzen und den synthetischen Daten (bekannte, eingebaute Fälle)."""
import sys
from pathlib import Path

import geopandas as gpd
import pytest
from shapely.geometry import LineString, Point

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from water_model import analysis, model  # noqa: E402
from water_model.config import SETTINGS  # noqa: E402

CRS = "EPSG:25832"
DATA = REPO / "data" / "water_network.gpkg"


def small_network(dn_last=150):
    """Behälter → A → B → C (Linie), Gebäude an B und C."""
    nodes = gpd.GeoDataFrame([
        {"node_id": "R", "node_type": "reservoir", "elevation_m": 100.0, "geometry": Point(0, 0)},
        {"node_id": "A", "node_type": "junction", "elevation_m": 50.0, "geometry": Point(200, 0)},
        {"node_id": "B", "node_type": "junction", "elevation_m": 55.0, "geometry": Point(400, 0)},
        {"node_id": "C", "node_type": "junction", "elevation_m": 60.0, "geometry": Point(600, 0)},
    ], crs=CRS)
    pts = [("R", "A", 200), ("A", "B", 150), ("B", "C", dn_last)]
    pipes = gpd.GeoDataFrame([
        {"pipe_id": f"P{i}", "from_node": a, "to_node": b, "dn_mm": dn, "material": "PE",
         "length_m": 200.0,
         "geometry": LineString([nodes.set_index("node_id").geometry[a], nodes.set_index("node_id").geometry[b]])}
        for i, (a, b, dn) in enumerate(pts, start=1)
    ], crs=CRS)
    buildings = gpd.GeoDataFrame([
        {"building_id": "G1", "use": "Wohnen", "residents": 100, "demand_m3_day": 0.0, "geometry": Point(390, 20)},
        {"building_id": "G2", "use": "Gewerbe", "residents": 0, "demand_m3_day": 8.64, "geometry": Point(610, -15)},
    ], crs=CRS)
    return nodes, pipes, buildings


def test_building_demand():
    _, _, b = small_network()
    q = model.building_demand_lps(b)
    assert q.iloc[0] == pytest.approx(100 * 125 / 86400)
    assert q.iloc[1] == pytest.approx(0.1)


def test_allocate_demand_nearest_node():
    nodes, _, b = small_network()
    table, per_node = model.allocate_demand(nodes, b)
    assert table["node_id"].tolist() == ["B", "C"]
    assert "R" not in per_node.index
    assert per_node["C"] == pytest.approx(0.1)


def test_static_pressure_without_demand():
    nodes, pipes, b = small_network()
    b["residents"] = 0
    b["demand_m3_day"] = 0.0
    _, per_node = model.allocate_demand(nodes, b)
    wn = model.build_model(nodes, pipes, per_node)
    res = analysis.run(wn)
    p = res.node["pressure"].iloc[0]
    assert p["A"] == pytest.approx(50.0, abs=0.05)
    assert p["C"] == pytest.approx(40.0, abs=0.05)


def test_fire_flow_smaller_with_small_pipe():
    nodes, pipes, b = small_network(dn_last=150)
    _, per_node = model.allocate_demand(nodes, b)
    q_big = analysis.available_fire_flow(model.build_model(nodes, pipes, per_node), "C")
    nodes, pipes, b = small_network(dn_last=50)
    q_small = analysis.available_fire_flow(model.build_model(nodes, pipes, per_node), "C")
    assert q_small < q_big
    # Am gefundenen Wert ist der Restdruck erreicht
    wn = model.build_model(nodes, pipes, per_node)
    assert analysis.pressure_at_peak(wn, "C", q_small / 3.6) >= SETTINGS.fire_residual_pressure_m - 0.01


def test_fire_scenario_has_no_negative_pressure():
    nodes, pipes, b = small_network(dn_last=50)
    _, per_node = model.allocate_demand(nodes, b)
    wn = model.build_model(nodes, pipes, per_node)
    p, _, delivered = analysis.fire_scenario(wn, "C")
    assert p.min() > -0.5
    assert 0 < delivered < SETTINGS.fire_flow_m3h
    # Modell ist danach wieder bedarfsgesteuert
    assert wn.options.hydraulic.demand_model in ("DD", "DDA")


@pytest.mark.skipif(not DATA.exists(), reason="erst scripts/01_create_synthetic_data.py ausführen")
def test_synthetic_network_known_cases():
    nodes = gpd.read_file(DATA, layer="nodes")
    pipes = gpd.read_file(DATA, layer="pipes")
    bld = gpd.read_file(DATA, layer="buildings")
    hyd = gpd.read_file(DATA, layer="hydrants")
    _, per_node = model.allocate_demand(nodes, bld)
    wn = model.build_model(nodes, pipes, per_node)
    node_res, pipe_res, summary = analysis.evaluate_24h(wn, analysis.run(wn))
    low = set(node_res.loc[node_res["status"] == "Druckmangel", "node_id"])
    assert low == {"K0507", "K0407"}  # Hügelzone
    assert (node_res["status"] == "Überdruck").sum() == 0
    stag = set(pipe_res.loc[pipe_res["status"] == "Stagnationsgefahr", "pipe_id"])
    assert len(stag) == 14
    assert summary["Spitzenstunde"] == 7
    fire = analysis.fire_flow_table(wn, model.assign_hydrants(nodes, hyd))
    bad = set(fire.loc[fire["status"] != "ausreichend", "hydrant_id"])
    assert bad == {"H09", "H10"}  # Hydranten an DN 80
