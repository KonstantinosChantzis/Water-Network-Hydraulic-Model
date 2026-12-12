"""Prüfwerte und Einstellungen für das hydraulische Wassernetzmodell.

Die Werte orientieren sich an üblichen Planungswerten (DVGW W 400 / W 405)
und können hier an das eigene Netz und Regelwerk angepasst werden.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    # Koordinatensystem der Eingangsdaten
    crs: str = "EPSG:25832"
    # Verbrauch je Einwohner in Liter pro Tag
    liter_per_resident_day: float = 125.0
    # Simulationsdauer und Zeitschritt (Stunden)
    duration_h: int = 24
    hydraulic_step_h: int = 1
    # Mindestdruck bei Spitzenverbrauch (m Wassersäule, 25 m = 2,5 bar)
    min_pressure_m: float = 25.0
    # Höchstdruck (m Wassersäule, 80 m = 8,0 bar)
    max_pressure_m: float = 80.0
    # Höchstgeschwindigkeit im Normalbetrieb (m/s)
    max_velocity_ms: float = 1.5
    # Unter dieser Höchstgeschwindigkeit über 24 h: Stagnationsgefahr (m/s)
    stagnation_velocity_ms: float = 0.02
    # Löschwasserbedarf (m³/h) und Restdruck am Hydranten (m, 15 m = 1,5 bar)
    fire_flow_m3h: float = 96.0
    fire_residual_pressure_m: float = 15.0
    # Obergrenze für die Suche der verfügbaren Löschwassermenge (m³/h)
    fire_flow_search_max_m3h: float = 200.0
    # Dauer des Löschwasser-Szenarios (Stunden)
    fire_duration_h: int = 2


SETTINGS = Settings()

# Tagesganglinie (Faktor je Stunde 0–23, Mittelwert = 1,0)
DIURNAL_PATTERN = [
    0.45, 0.35, 0.30, 0.30, 0.40, 0.65,
    1.20, 1.65, 1.55, 1.25, 1.10, 1.10,
    1.20, 1.15, 1.00, 0.95, 1.00, 1.15,
    1.40, 1.55, 1.35, 1.05, 0.80, 0.55,
]

# Rauheit nach Hazen-Williams (C-Wert) je Werkstoff
HAZEN_WILLIAMS_C = {
    "PE": 140.0,
    "PVC": 140.0,
    "GGG": 120.0,
    "GG": 95.0,
    "ST": 110.0,
}
