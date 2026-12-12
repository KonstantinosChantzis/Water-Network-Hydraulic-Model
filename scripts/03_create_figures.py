"""Erzeugt die Ergebnisgrafiken in images/ aus results/hydraulic_results.gpkg."""
import json
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap, Normalize
from matplotlib.lines import Line2D

REPO = Path(__file__).resolve().parents[1]
RES = REPO / "results"
IMG = REPO / "images"
DATA = REPO / "data" / "water_network.gpkg"

BLUE = LinearSegmentedColormap.from_list("blau", ["#dbe9f6", "#6aaed6", "#08306b"])
RED = "#c0392b"
ORANGE = "#e67e22"
GREY = "#9aa5b1"
INK = "#1f2933"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.titleweight": "bold",
                     "axes.titlesize": 13, "axes.titlelocation": "left"})


def de(value, digits=1):
    """Zahl mit deutschem Dezimalkomma."""
    return f"{value:.{digits}f}".replace(".", ",")


def base_ax(ax, title):
    ax.set_title(title, loc="left", color=INK, pad=10)
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])
    ax.set_xlabel("")
    ax.set_ylabel("")
    for s in ax.spines.values():
        s.set_visible(False)


def load():
    nodes = gpd.read_file(RES / "hydraulic_results.gpkg", layer="knoten_druck")
    pipes = gpd.read_file(RES / "hydraulic_results.gpkg", layer="leitungen_geschwindigkeit")
    hyd = gpd.read_file(RES / "hydraulic_results.gpkg", layer="hydranten_loeschwasser")
    res = gpd.read_file(DATA, layer="nodes")
    res = res[res["node_type"] == "reservoir"]
    bld = gpd.read_file(DATA, layer="buildings")
    kz = pd.read_csv(RES / "kennzahlen.csv", sep=";")
    meta = json.loads((RES / "meta.json").read_text(encoding="utf-8"))
    return nodes, pipes, hyd, res, bld, kz, meta


def draw_pipes(ax, pipes, color="#7b8794", scale=0.022):
    pipes.plot(ax=ax, color=color, linewidth=pipes["dn_mm"] * scale, zorder=1)


def fig_network(nodes, pipes, hyd, res, bld):
    fig, ax = plt.subplots(figsize=(10, 7.2))
    draw_pipes(ax, pipes, "#52606d")
    bld.plot(ax=ax, color="#cbd2d9", markersize=10, zorder=2)
    nodes.plot(ax=ax, color="#2f80ed", markersize=8 + nodes["demand_mean_lps"] * 90, zorder=3,
               edgecolor="white", linewidth=0.6)
    hyd.plot(ax=ax, color=RED, marker="^", markersize=46, zorder=4)
    res.plot(ax=ax, color=INK, marker="s", markersize=120, zorder=5)
    r = res.iloc[0].geometry
    ax.annotate("Hochbehälter HB1\n145 m ü. NHN", (r.x, r.y), xytext=(12, -4), textcoords="offset points",
                fontsize=9, color=INK, va="top")
    handles = [Line2D([], [], color="#52606d", lw=6.6, label="DN 300"),
               Line2D([], [], color="#52606d", lw=4.4, label="DN 200"),
               Line2D([], [], color="#52606d", lw=3.3, label="DN 150"),
               Line2D([], [], color="#52606d", lw=2.2, label="DN 100"),
               Line2D([], [], color="#52606d", lw=1.8, label="DN 80"),
               Line2D([], [], marker="o", ls="", color="#2f80ed", label="Knoten (Größe = Verbrauch)"),
               Line2D([], [], marker="o", ls="", color="#cbd2d9", label="Gebäude"),
               Line2D([], [], marker="^", ls="", color=RED, label="Hydrant")]
    ax.legend(handles=handles, loc="upper left", frameon=False, fontsize=9, bbox_to_anchor=(0.0, 1.0))
    base_ax(ax, f"Netzmodell: {len(pipes)} Leitungen, {len(nodes)} Knoten, {len(bld)} Gebäude zugeordnet")
    fig.tight_layout()
    fig.savefig(IMG / "01_netzmodell_verbrauch.png", dpi=150)
    plt.close(fig)


def fig_pressure(ax, nodes, pipes, title, field="p_min_m", vmin=0, vmax=80, limit=25.0, cbar_label=""):
    draw_pipes(ax, pipes, "#b8c2cc")
    norm = Normalize(vmin=vmin, vmax=vmax)
    sc = ax.scatter(nodes.geometry.x, nodes.geometry.y, c=nodes[field], cmap=BLUE, norm=norm, s=70,
                    edgecolor="white", linewidth=0.8, zorder=3)
    bad = nodes[nodes[field] < limit]
    ax.scatter(bad.geometry.x, bad.geometry.y, s=230, facecolor="none", edgecolor=RED, linewidth=2.0, zorder=4)
    for row in bad.itertuples():
        ax.annotate(f"{row.node_id}\n{de(getattr(row, field))} m", (row.geometry.x, row.geometry.y),
                    xytext=(10, 8), textcoords="offset points", fontsize=8.5, color=RED, fontweight="bold")
    cax = ax.inset_axes([1.03, 0.12, 0.022, 0.7])
    cb = plt.colorbar(sc, cax=cax)
    cb.set_label(cbar_label)
    cb.outline.set_visible(False)
    base_ax(ax, title)


def fig_velocity(nodes, pipes):
    fig, ax = plt.subplots(figsize=(10, 7.2))
    ok = pipes[pipes["status"] == "ok"]
    stag = pipes[pipes["status"] == "Stagnationsgefahr"]
    fast = pipes[pipes["status"] == "zu schnell"]
    norm = Normalize(vmin=0, vmax=max(0.3, float(pipes["v_max_ms"].max())))
    for row in ok.itertuples():
        xs, ys = row.geometry.xy
        ax.plot(xs, ys, color=BLUE(norm(row.v_max_ms)), lw=1.2 + row.dn_mm * 0.018, solid_capstyle="round")
    stag.plot(ax=ax, color=ORANGE, linewidth=3.0, linestyle=(0, (2, 1.4)), zorder=3)
    if len(fast):
        fast.plot(ax=ax, color=RED, linewidth=3.5, zorder=4)
    sm = plt.cm.ScalarMappable(cmap=BLUE, norm=norm)
    cb = plt.colorbar(sm, ax=ax, shrink=0.7, pad=0.01)
    cb.set_label("größte Fließgeschwindigkeit in 24 h (m/s)")
    cb.outline.set_visible(False)
    handles = [Line2D([], [], color=ORANGE, lw=3, ls=(0, (2, 1.4)),
                      label=f"Stagnationsgefahr (< 0,02 m/s): {len(stag)} Leitungen"),
               Line2D([], [], color=RED, lw=3, label=f"zu schnell (> 1,5 m/s): {len(fast)} Leitungen")]
    ax.legend(handles=handles, loc="lower right", frameon=False, fontsize=9)
    base_ax(ax, f"Fließgeschwindigkeit: größter Wert {de(pipes['v_max_ms'].max(), 2)} m/s, "
                f"{len(stag)} Leitungen mit Stagnationsgefahr")
    fig.tight_layout()
    fig.savefig(IMG / "03_fliessgeschwindigkeit.png", dpi=150)
    plt.close(fig)


def fig_fire(nodes, pipes, hyd, meta):
    fig, ax = plt.subplots(figsize=(10, 7.2))
    draw_pipes(ax, pipes, "#cbd2d9")
    ok = hyd[hyd["status"] == "ausreichend"]
    bad = hyd[hyd["status"] != "ausreichend"]
    ax.scatter(ok.geometry.x, ok.geometry.y, marker="^", s=120, color="#2f80ed", edgecolor="white", zorder=3)
    ax.scatter(bad.geometry.x, bad.geometry.y, marker="^", s=170, color=RED, edgecolor="white", zorder=4)
    for row in hyd.itertuples():
        q = row.Q_verfuegbar_m3h
        txt = "≥ 200" if q >= 200 else f"{q:.0f}"
        col = RED if row.status != "ausreichend" else INK
        ax.annotate(f"{row.hydrant_id}: {txt} m³/h", (row.geometry.x, row.geometry.y), xytext=(8, -12),
                    textcoords="offset points", fontsize=8, color=col,
                    fontweight="bold" if col == RED else "normal")
    handles = [Line2D([], [], marker="^", ls="", ms=10, color="#2f80ed", label=f"ausreichend: {len(ok)}"),
               Line2D([], [], marker="^", ls="", ms=10, color=RED, label=f"nicht ausreichend: {len(bad)}")]
    ax.legend(handles=handles, loc="upper left", frameon=False, fontsize=9,
              title="Löschwasser 96 m³/h bei 1,5 bar", title_fontsize=9)
    base_ax(ax, f"Löschwasser je Hydrant: {len(ok)} von {len(hyd)} Hydranten liefern 96 m³/h")
    fig.tight_layout()
    fig.savefig(IMG / "04_loeschwasser_hydranten.png", dpi=150)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(10, 7.2))
    fig_pressure(ax, nodes, pipes,
                 f"Löschwasser-Szenario an {meta['loeschwasser_hydrant']}: "
                 f"nur {de(meta['loeschwasser_geliefert_m3h'])} von 96 m³/h, Druck im Netz",
                 field="p_loeschfall_m", limit=15.0, cbar_label="Druck im Löschfall (m)")
    fig.tight_layout()
    fig.savefig(IMG / "05_loeschwasser_szenario.png", dpi=150)
    plt.close(fig)


def fig_main(nodes, pipes, hyd, kz):
    fig, axes = plt.subplots(1, 2, figsize=(15, 6.6))
    n_low = int(kz.loc[kz["Kennzahl"].str.startswith("Knoten mit Druckmangel"), "Wert"].iloc[0])
    fig_pressure(axes[0], nodes, pipes, f"Mindestdruck in 24 h: {n_low} Knoten unter 2,5 bar",
                 cbar_label="kleinster Druck (m)")
    ax = axes[1]
    draw_pipes(ax, pipes, "#cbd2d9")
    ok = hyd[hyd["status"] == "ausreichend"]
    bad = hyd[hyd["status"] != "ausreichend"]
    ax.scatter(ok.geometry.x, ok.geometry.y, marker="^", s=110, color="#2f80ed", edgecolor="white", zorder=3,
               label=f"ausreichend: {len(ok)}")
    ax.scatter(bad.geometry.x, bad.geometry.y, marker="^", s=160, color=RED, edgecolor="white", zorder=4,
               label=f"nicht ausreichend: {len(bad)}")
    for row in bad.itertuples():
        ax.annotate(f"{row.hydrant_id}: {row.Q_verfuegbar_m3h:.0f} m³/h", (row.geometry.x, row.geometry.y),
                    xytext=(8, -14), textcoords="offset points", fontsize=8.5, color=RED, fontweight="bold")
    ax.legend(loc="upper left", frameon=False, fontsize=9, title="96 m³/h bei 1,5 bar", title_fontsize=9)
    base_ax(ax, f"Löschwasser: {len(bad)} von {len(hyd)} Hydranten nicht ausreichend")
    fig.suptitle("Hydraulisches Wassernetzmodell (EPANET / WNTR) – synthetisches Netz, Raum Essen",
                 x=0.012, ha="left", fontweight="bold", fontsize=15, color=INK)
    fig.tight_layout()
    fig.savefig(IMG / "00_testergebnis_vorschau.png", dpi=150)
    plt.close(fig)


def main():
    IMG.mkdir(exist_ok=True)
    nodes, pipes, hyd, res, bld, kz, meta = load()
    fig_main(nodes, pipes, hyd, kz)
    fig_network(nodes, pipes, hyd, res, bld)
    fig, ax = plt.subplots(figsize=(10, 7.2))
    n_low = int((nodes["p_min_m"] < 25).sum())
    fig_pressure(ax, nodes, pipes, f"Kleinster Druck in 24 h: {n_low} Knoten unter 25 m (2,5 bar)",
                 cbar_label="kleinster Druck (m)")
    fig.tight_layout()
    fig.savefig(IMG / "02_mindestdruck.png", dpi=150)
    plt.close(fig)
    fig_velocity(nodes, pipes)
    fig_fire(nodes, pipes, hyd, meta)
    print("Grafiken gespeichert in images/")


if __name__ == "__main__":
    main()
