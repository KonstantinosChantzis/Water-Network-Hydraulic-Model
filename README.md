# Water Network Hydraulic Model

[English](#english) | [Deutsch](#deutsch)

<a id="english"></a>

Python workflow that turns a GIS water network into a hydraulic **EPANET model with WNTR** and checks it:
**GIS layers (nodes, pipes, buildings, hydrants)** → **demand allocation per building** → **EPANET model (.inp)** →
**24 h simulation (pressures, velocities)** → **fire flow check per hydrant** → **fire scenario** →
**result maps, GeoPackage and Excel**.

![Test result](images/00_testergebnis_vorschau.png)

---

## Key results

Synthetic test network (fictitious, EPSG:25832, Essen area) with known built-in problems: a hill zone supplied only
by one DN 80 pipe, dead-end pipes at the edge and hydrants on DN 80.

| | |
|---|---|
| Network | 54 junctions, 83 pipes, 9.92 km, 1 elevated reservoir (145 m a.s.l.) |
| Demand allocation | 221 buildings, 5,174 residents → 764.6 m³/day, mean 8.85 l/s, peak 15.27 l/s at 7 am |
| Pressure range (24 h) | 21.04 m to 75.91 m |
| Low pressure (< 25 m / 2.5 bar) | **2 junctions**: K0507 (21.0 m), K0407 (23.9 m) – both in the hill zone |
| High pressure (> 80 m / 8 bar) | 0 junctions |
| Velocity (24 h) | max. 0.28 m/s (DN 80 into the hill zone), 0 pipes > 1.5 m/s |
| Stagnation risk (v < 0.02 m/s) | **14 pipes** (6 dead-end pipes, 8 pipes inside the grid) |
| Fire flow 96 m³/h at 1.5 bar | **12 of 14 hydrants** sufficient; H09: 30.5 m³/h, H10: 15.2 m³/h (both on DN 80) |
| Fire scenario at H10 (pressure-driven) | only 33.2 of 96 m³/h delivered, lowest pressure 1.79 m, 4 junctions below 15 m, 2.04 m/s in the DN 80 pipe |

**Interpretation:** The network works under normal operation, but the hill zone is supplied by one DN 80 pipe only.
It shows low pressure at peak demand and does not provide the fire flow. Possible measures for an engineer to check:
a second connection or a larger diameter (DN 150) into the hill zone, or a pressure booster. The dead-end pipes should
be checked for flushing or looping because of stagnation.

![Network model](images/01_netzmodell_verbrauch.png)

![Minimum pressure](images/02_mindestdruck.png)

![Velocity](images/03_fliessgeschwindigkeit.png)

![Fire flow per hydrant](images/04_loeschwasser_hydranten.png)

![Fire scenario](images/05_loeschwasser_szenario.png)

---

## Workflow

| Step | Content |
|---|---|
| 1. Data | GeoPackage with layers `nodes` (node_id, node_type, elevation_m), `pipes` (pipe_id, from_node, to_node, dn_mm, material, length_m), `buildings` (residents, demand_m3_day), `hydrants` |
| 2. Demand allocation | Each building → nearest junction; 125 l per resident and day plus fixed demand for commercial buildings |
| 3. EPANET model | WNTR `WaterNetworkModel`: junctions, reservoir, pipes (Hazen-Williams C by material), diurnal pattern; exported as `results/water_network.inp` |
| 4. 24 h simulation | EPANET via WNTR, 1 h time step: min./max. pressure per junction, max. velocity per pipe |
| 5. Checks | Pressure < 25 m or > 80 m, velocity > 1.5 m/s, stagnation < 0.02 m/s (all values in `src/water_model/config.py`) |
| 6. Fire flow | Per hydrant at peak hour: largest flow that still keeps 1.5 bar residual pressure (bisection, demand-driven), compared to 96 m³/h |
| 7. Fire scenario | 96 m³/h at the weakest hydrant with pressure-driven demand (PDD): delivered flow and pressure in the whole network |
| 8. Export | Excel (6 sheets), CSV, GeoPackage for QGIS, maps (Matplotlib) |

## Limitations

- Synthetic data: the network, elevations, buildings and residents are fictitious. Real water networks are not open data.
- `scripts/00_download_real_data.py` builds a network skeleton from OpenStreetMap streets and hydrants (internet needed,
  not tested in this environment); pipe diameters, the reservoir and the buildings are assumptions and must be replaced
  with real data.
- The check values are typical planning values (oriented to DVGW W 400 / W 405) and must be adjusted to the actual
  network and regulations. The model is not calibrated with measurements.
- The column `p_bei_bedarf_m` is demand-driven: a negative value means that 96 m³/h cannot be delivered at this hydrant.

---

## Repository structure

```
Water-Network-Hydraulic-Model/
├── data/
│   └── water_network.gpkg            # synthetic network: nodes, pipes, buildings, hydrants
├── scripts/
│   ├── 00_download_real_data.py      # optional: network skeleton from OpenStreetMap (+ DGM)
│   ├── 01_create_synthetic_data.py   # creates the synthetic test network
│   ├── 02_run_model.py               # model, 24 h simulation, checks, fire flow, export
│   └── 03_create_figures.py          # maps in images/
├── src/water_model/
│   ├── config.py                     # check values, diurnal pattern, Hazen-Williams C
│   ├── model.py                      # demand allocation and EPANET model with WNTR
│   └── analysis.py                   # simulation, checks, fire flow, fire scenario
├── results/
│   ├── water_network.inp             # EPANET model (opens in EPANET 2.2)
│   ├── hydraulic_results.xlsx        # Kennzahlen, Knoten, Leitungen, Löschwasser, Szenario, Verbrauchszuordnung
│   ├── hydraulic_results.gpkg        # result layers for QGIS
│   └── *.csv
├── images/                           # result maps
├── tests/test_model.py               # pytest
├── requirements.txt
├── LICENSE
└── README.md
```

**Run:**

```bash
pip install -r requirements.txt
python scripts/01_create_synthetic_data.py
python scripts/02_run_model.py            # or: --data data/own_network.gpkg
python scripts/03_create_figures.py
pytest -q                                 # 6 tests
```

## Tools

Python · WNTR · EPANET 2.2 · GeoPandas · Shapely · pandas · NumPy · networkx · Matplotlib · openpyxl · GeoPackage · pytest

## Data sources

- Synthetic test data (fictitious network in the Essen area, EPSG:25832), created with `scripts/01_create_synthetic_data.py`
- Optional: © OpenStreetMap contributors (ODbL) via Overpass API; DGM1 from OpenGeodata.NRW (dl-de/zero-2-0)

## License

MIT License – see [LICENSE](LICENSE)

---
---

<a id="deutsch"></a>

# Deutsch

# Hydraulisches Wassernetzmodell

Python-Ablauf, der ein Wassernetz aus GIS-Daten in ein hydraulisches **EPANET-Modell mit WNTR** umwandelt und prüft:
**GIS-Layer (Knoten, Leitungen, Gebäude, Hydranten)** → **Verbrauchszuordnung je Gebäude** → **EPANET-Modell (.inp)** →
**24-h-Simulation (Drücke, Geschwindigkeiten)** → **Löschwasserprüfung je Hydrant** → **Löschwasser-Szenario** →
**Ergebniskarten, GeoPackage und Excel**.

![Testergebnis](images/00_testergebnis_vorschau.png)

---

## Wichtige Ergebnisse

Synthetisches Testnetz (fiktiv, EPSG:25832, Raum Essen) mit bekannten eingebauten Problemen: eine Hügelzone, die nur
über eine DN-80-Leitung versorgt wird, Stichleitungen am Rand und Hydranten an DN 80.

| | |
|---|---|
| Netz | 54 Knoten, 83 Leitungen, 9,92 km, 1 Hochbehälter (145 m ü. NHN) |
| Verbrauchszuordnung | 221 Gebäude, 5.174 Einwohner → 764,6 m³/Tag, im Mittel 8,85 l/s, Spitze 15,27 l/s um 7 Uhr |
| Druckbereich (24 h) | 21,04 m bis 75,91 m |
| Druckmangel (< 25 m / 2,5 bar) | **2 Knoten**: K0507 (21,0 m), K0407 (23,9 m) – beide in der Hügelzone |
| Überdruck (> 80 m / 8 bar) | 0 Knoten |
| Fließgeschwindigkeit (24 h) | höchstens 0,28 m/s (DN 80 in die Hügelzone), 0 Leitungen > 1,5 m/s |
| Stagnationsgefahr (v < 0,02 m/s) | **14 Leitungen** (6 Stichleitungen, 8 Leitungen im Netz) |
| Löschwasser 96 m³/h bei 1,5 bar | **12 von 14 Hydranten** ausreichend; H09: 30,5 m³/h, H10: 15,2 m³/h (beide an DN 80) |
| Löschwasser-Szenario an H10 (druckabhängig) | nur 33,2 von 96 m³/h geliefert, kleinster Druck 1,79 m, 4 Knoten unter 15 m, 2,04 m/s in der DN-80-Leitung |

**Interpretation:** Im Normalbetrieb funktioniert das Netz, aber die Hügelzone hängt nur an einer DN-80-Leitung.
Dort gibt es bei Spitzenverbrauch Druckmangel, und die Löschwassermenge wird nicht erreicht. Mögliche Maßnahmen,
die ein Planer prüfen sollte: eine zweite Einspeisung oder ein größerer Durchmesser (DN 150) in die Hügelzone oder eine
Druckerhöhung. Die Stichleitungen sollten wegen Stagnation auf Spülung oder Ringschluss geprüft werden.

![Netzmodell](images/01_netzmodell_verbrauch.png)

![Mindestdruck](images/02_mindestdruck.png)

![Fließgeschwindigkeit](images/03_fliessgeschwindigkeit.png)

![Löschwasser je Hydrant](images/04_loeschwasser_hydranten.png)

![Löschwasser-Szenario](images/05_loeschwasser_szenario.png)

---

## Ablauf

| Schritt | Inhalt |
|---|---|
| 1. Daten | GeoPackage mit den Layern `nodes` (node_id, node_type, elevation_m), `pipes` (pipe_id, from_node, to_node, dn_mm, material, length_m), `buildings` (residents, demand_m3_day), `hydrants` |
| 2. Verbrauchszuordnung | Jedes Gebäude → nächster Knoten; 125 l je Einwohner und Tag plus fester Verbrauch für Gewerbe |
| 3. EPANET-Modell | WNTR `WaterNetworkModel`: Knoten, Hochbehälter, Leitungen (Hazen-Williams-C je Werkstoff), Tagesganglinie; Export als `results/water_network.inp` |
| 4. 24-h-Simulation | EPANET über WNTR, Zeitschritt 1 h: kleinster/größter Druck je Knoten, größte Geschwindigkeit je Leitung |
| 5. Prüfungen | Druck < 25 m oder > 80 m, Geschwindigkeit > 1,5 m/s, Stagnation < 0,02 m/s (alle Werte in `src/water_model/config.py`) |
| 6. Löschwasser | Je Hydrant in der Spitzenstunde: größte Entnahme, bei der noch 1,5 bar Restdruck bleiben (Bisektion, bedarfsgesteuert), Vergleich mit 96 m³/h |
| 7. Löschwasser-Szenario | 96 m³/h am schwächsten Hydranten mit druckabhängiger Entnahme (PDD): gelieferte Menge und Druck im ganzen Netz |
| 8. Export | Excel (6 Blätter), CSV, GeoPackage für QGIS, Karten (Matplotlib) |

## Grenzen

- Synthetische Daten: Netz, Höhen, Gebäude und Einwohner sind fiktiv. Echte Wassernetze sind keine offenen Daten.
- `scripts/00_download_real_data.py` baut ein Netz-Gerüst aus OpenStreetMap-Straßen und -Hydranten (Internet nötig,
  in dieser Umgebung nicht getestet); Durchmesser, Hochbehälter und Gebäude sind Annahmen und müssen durch echte Daten
  ersetzt werden.
- Die Prüfwerte sind übliche Planungswerte (orientiert an DVGW W 400 / W 405) und müssen an das echte Netz und das
  Regelwerk angepasst werden. Das Modell ist nicht mit Messwerten kalibriert.
- Die Spalte `p_bei_bedarf_m` ist bedarfsgesteuert: ein negativer Wert bedeutet, dass 96 m³/h an diesem Hydranten
  nicht geliefert werden können.

**Ausführen:**

```bash
pip install -r requirements.txt
python scripts/01_create_synthetic_data.py
python scripts/02_run_model.py            # oder: --data data/eigenes_netz.gpkg
python scripts/03_create_figures.py
pytest -q                                 # 6 Tests
```

## Werkzeuge

Python · WNTR · EPANET 2.2 · GeoPandas · Shapely · pandas · NumPy · networkx · Matplotlib · openpyxl · GeoPackage · pytest

## Datenquellen

- Synthetische Testdaten (fiktives Netz im Raum Essen, EPSG:25832), erzeugt mit `scripts/01_create_synthetic_data.py`
- Optional: © OpenStreetMap-Mitwirkende (ODbL) über die Overpass API; DGM1 von OpenGeodata.NRW (dl-de/zero-2-0)

## Lizenz

MIT-Lizenz – siehe [LICENSE](LICENSE)
