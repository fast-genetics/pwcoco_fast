#!/usr/bin/env python3
"""The charts of docs/BENCHMARKS.md, light and dark, as SVG (matplotlib).

    plot.py [DERIVED_DIR] [OUT_DIR] [PNG_DIR]       (defaults: results/derived/ next to this script; ../../docs/img/; PNG copies only if given)

DERIVED_DIR is what summarise.py wrote. Estimates are drawn dashed with open markers, points from simulated cohorts with
open markers and a label, measured public data with filled markers. CPU time is user plus system seconds.
"""
import csv
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
D = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "results", "derived")
OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "..", "..", "docs", "img")
os.makedirs(OUT, exist_ok=True)
THEME = {"light": dict(bg="#ffffff", fg="#1f2328", sub="#59636e", grid="#e7e7e4", readme="#b5b2aa", o2="#6e6b64", port="#2a78d6", batch="#0b3d91", b8="#7fb2ee"),
         "dark": dict(bg="#0d1117", fg="#f0f6fc", sub="#9198a1", grid="#30363d", readme="#6e6b64", o2="#a3a099", port="#3987e5", batch="#9cc4f7", b8="#1f4f8f")}
matplotlib.rcParams["svg.fonttype"] = "none"
matplotlib.rcParams["font.family"] = ["DejaVu Sans"]


PNG = sys.argv[3] if len(sys.argv) > 3 else None


def save(fig, name, t):
    fig.savefig(os.path.join(OUT, name + ".svg"), facecolor=t["bg"])
    if PNG:
        os.makedirs(PNG, exist_ok=True)
        fig.savefig(os.path.join(PNG, name + ".png"), facecolor=t["bg"], dpi=110)


def read(name):
    p = os.path.join(D, name)
    return list(csv.DictReader(open(p), delimiter="\t")) if os.path.exists(p) else []


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def setup(t, w=7.6, h=4.2, n=1):
    matplotlib.rcParams["axes.titlecolor"] = t["fg"]
    fig, axs = plt.subplots(1, n, figsize=(w if n == 1 else w * 1.5, h), facecolor=t["bg"])
    axs = [axs] if n == 1 else list(axs)
    for ax in axs:
        ax.set_facecolor(t["bg"])
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        for s in ("left", "bottom"):
            ax.spines[s].set_color(t["sub"])
        ax.tick_params(which="both", colors=t["sub"], labelsize=9)
        ax.tick_params(which="minor", labelsize=0)
        ax.grid(True, color=t["grid"], linewidth=0.8, which="major")
        ax.set_axisbelow(True)
        ax.xaxis.label.set_color(t["sub"])
        ax.yaxis.label.set_color(t["sub"])
        ax.title.set_color(t["fg"])
    return fig, axs


def legend(ax, t, **kw):
    lg = ax.legend(frameon=False, fontsize=8.5, **kw)
    for tx in lg.get_texts():
        tx.set_color(t["fg"])


def line(ax, xs, ys, est, color, label, marker="o", ls="-"):
    pts = [(x, y, e) for x, y, e in zip(xs, ys, est) if y is not None]
    if not pts:
        return
    ax.plot([p[0] for p in pts], [p[1] for p in pts], ls, color=color, linewidth=1.8, label=label)
    for x, y, e in pts:
        ax.plot([x], [y], marker, color=color, markerfacecolor="none" if e else color, markersize=5)
    ex = [p for p in pts if p[2]]
    if ex:
        k = pts.index(ex[0])
        seg = pts[max(0, k - 1):]
        ax.plot([p[0] for p in seg], [p[1] for p in seg], "--", color=t_bg(ax), linewidth=2.2, zorder=3)


def t_bg(ax):
    return ax.get_facecolor()


def speedup(mode, t):
    rows = {r["N"]: r for r in read("batch_n_region.tsv")}
    r = rows.get("60")
    if not r:
        return
    items = [("original,\nREADME build", num(r["orig_readme_cpu"]), t["readme"], int(r["readme_est"])), ("original,\n-O2", num(r["orig_o2_cpu"]), t["o2"], 0),
             ("pwcoco_fast,\ntwo-file runs", num(r["port_two_default"]), t["port"], 0), ("pwcoco_fast,\nbatch, 1 thread", num(r["batch_default_1t"]), t["batch"], 0)]
    fig, (ax,) = setup(t, 6.6, 4.0)
    for i, (lab, v, c, est) in enumerate(items):
        if v is None:
            continue
        ax.bar(i, v, color=c, hatch="//" if est else None, edgecolor=t["bg"], width=0.62)
        ax.text(i, v * 1.12, (f"{v:,.0f} s" if v >= 10 else f"{v:.1f} s") + (" (est.)" if est else ""), ha="center", color=t["fg"], fontsize=9)
    ax.set_yscale("log")
    ax.set_xticks(range(len(items)))
    ax.set_xticklabels([i[0] for i in items], color=t["fg"], fontsize=9)
    ax.set_ylabel("CPU seconds, one thread (log scale)")
    ax.set_title("One region against 60 data sets (panel cut to the region)", loc="left", fontsize=11, color=t["fg"])
    ax.set_ylim(top=max(i[1] for i in items if i[1]) * 3)
    fig.tight_layout()
    save(fig, f"speedup-{mode}", t)
    plt.close(fig)


def scaling_n(mode, t):
    fig, axs = setup(t, 6.2, 4.2, 2)
    for ax, nm, title in ((axs[0], "region", "panel cut to the region"), (axs[1], "chrom", "panel of the whole chromosome 6")):
        rows = read(f"batch_n_{nm}.tsv")
        if not rows:
            continue
        xs = [float(r["N"]) for r in rows]
        e = lambda k: [int(r[k] or 0) for r in rows]
        line(ax, xs, [num(r["orig_readme_cpu"]) for r in rows], e("readme_est"), t["readme"], "original, README build")
        line(ax, xs, [num(r["orig_o2_cpu"]) for r in rows], e("o2_est"), t["o2"], "original, -O2")
        line(ax, xs, [num(r["port_two_default"]) for r in rows], e("port_two_est"), t["port"], "pwcoco_fast, two-file runs")
        line(ax, xs, [num(r["batch_default_1t"]) for r in rows], [0] * len(rows), t["batch"], "pwcoco_fast, batch, 1 thread")
        line(ax, xs, [num(r["batch_default_8t"]) for r in rows], [0] * len(rows), t["b8"], "pwcoco_fast, batch, 8 threads (CPU of all)")
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.set_xlabel("data sets against one region (N)")
        ax.set_title(title, loc="left", fontsize=10)
    axs[0].set_ylabel("CPU seconds (dashed, open markers: estimate)")
    legend(axs[0], t, loc="upper left")
    fig.tight_layout()
    save(fig, f"scaling_datasets-{mode}", t)
    plt.close(fig)
    # memory of the batch
    fig, (ax,) = setup(t, 6.0, 3.8)
    for nm, c, lab in (("region", t["port"], "region-cut panel"), ("chrom", t["batch"], "whole chromosome 6")):
        rows = read(f"batch_n_{nm}.tsv")
        line(ax, [float(r["N"]) for r in rows], [num(r["batch_default_1t_mem"]) for r in rows], [0] * len(rows), c, lab)
    ax.set_xscale("log")
    ax.set_xlabel("data sets against one region (N)")
    ax.set_ylabel("peak memory of the batch, MB")
    ax.set_title("Memory of one batch call", loc="left", fontsize=11)
    legend(ax, t, loc="center left")
    fig.tight_layout()
    save(fig, f"scaling_memory-{mode}", t)
    plt.close(fig)


def scaling_window(mode, t):
    rows = read("scaling_window.tsv")
    if not rows:
        return
    fig, axs = setup(t, 6.2, 4.0, 2)
    for ax, locus in zip(axs, ("sig1_1", "sig5_1")):
        rr = [r for r in rows if r["locus"] == locus]
        xs = [float(r["gwas_rows"]) for r in rr]
        line(ax, xs, [num(r["orig_readme"]) for r in rr], [0] * len(rr), t["readme"], "original, README build")
        line(ax, xs, [num(r["orig_o2"]) for r in rr], [0] * len(rr), t["o2"], "original, -O2")
        line(ax, xs, [num(r["port_exact"]) for r in rr], [0] * len(rr), t["port"], "pwcoco_fast --exact")
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.set_xticks(xs)
        ax.set_xticklabels([f"{int(x):,}" for x in xs], rotation=45, fontsize=7)
        ax.set_xlabel("rows of the GWAS table (windows of 0.1 to 4 Mb)")
        ax.set_title(f"locus with signal class {locus}", loc="left", fontsize=10)
    axs[0].set_ylabel("CPU seconds")
    legend(axs[0], t, loc="upper left")
    fig.tight_layout()
    save(fig, f"scaling_variants-{mode}", t)
    plt.close(fig)


def scaling_signals(mode, t):
    rows = read("pairs_all.tsv")
    if not rows:
        return
    fig, (ax,) = setup(t, 6.4, 4.0)
    xs = [int(r["n1"]) + int(r["n2"]) + 0.15 * ((hash(i) % 7) - 3) / 3 for i, r in enumerate(rows)]
    for k, c, lab in (("orig_readme_cpu", t["readme"], "original, README build"), ("orig_o2_cpu", t["o2"], "original, -O2"), ("port_exact_cpu", t["port"], "pwcoco_fast --exact")):
        ax.scatter([max(x, 0.5) for x in xs], [num(r[k]) for r in rows], s=7, color=c, alpha=0.6, label=lab, linewidths=0)
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("signals found in the two data sets together (0 drawn at 0.5)")
    ax.set_ylabel("CPU seconds, one pair")
    ax.set_title("The 1,063 pairs of the campaign", loc="left", fontsize=11)
    legend(ax, t, loc="upper left", markerscale=2)
    fig.tight_layout()
    save(fig, f"scaling_signals-{mode}", t)
    plt.close(fig)


def scaling_panel(mode, t):
    rows = read("scaling_panel.tsv")
    if not rows:
        return
    fig, (ax,) = setup(t, 6.4, 4.0)
    for k, c, lab in (("orig_readme", t["readme"], "original, README build"), ("orig_o2", t["o2"], "original, -O2"), ("port_exact", t["port"], "pwcoco_fast --exact")):
        for sim, ls in ((0, "-"), (1, ":")):
            rr = [r for r in rows if int(r["simulated"]) == sim and r["case"].startswith("sig1_1" if not sim else "simulated")]
            if not rr:
                continue
            xs = [float(r["people"]) for r in rr]
            ys = [num(r[k]) for r in rr]
            if sim:
                pre = [r for r in rows if r["case"].startswith("sig1_1") and r["people"] == "3202"]
                ax.plot(xs, ys, ls, color=c, linewidth=1.5)
                ax.plot(xs, ys, "o", color=c, markerfacecolor="none", markersize=6, label=(lab + " (simulated)") if k == "port_exact" else None)
            else:
                ax.plot(xs, ys, ls, color=c, linewidth=1.8, label=lab)
                ax.plot(xs, ys, "o", color=c, markersize=5)
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("people in the panel (open markers, dotted: simulated cohorts)")
    ax.set_ylabel("CPU seconds, one pair")
    ax.set_title("People in the reference panel", loc="left", fontsize=11)
    legend(ax, t, loc="upper left")
    fig.tight_layout()
    save(fig, f"scaling_panel-{mode}", t)
    plt.close(fig)


def scaling_threads(mode, t):
    rows = [r for r in read("scaling_threads.tsv") if r["mode"] == "default"]
    if not rows:
        return
    fig, (ax,) = setup(t, 6.0, 3.8)
    xs = [float(r["threads"]) for r in rows]
    ax.plot(xs, [float(r["wall_s"]) for r in rows], "-o", color=t["port"], linewidth=1.8, label="wall seconds")
    ax.plot(xs, [float(r["cpu_s"]) for r in rows], "-s", color=t["batch"], linewidth=1.8, label="CPU seconds, all threads")
    ax.set_xscale("log", base=2)
    ax.set_ylabel("seconds")
    ax.set_ylim(bottom=0)
    ax.set_xticks(xs)
    ax.set_xticklabels([str(int(x)) for x in xs])
    ax.set_xlabel("threads of the batch")
    ax.set_title("One region against 60 data sets", loc="left", fontsize=11)
    legend(ax, t, loc="lower left")
    fig.tight_layout()
    save(fig, f"scaling_threads-{mode}", t)
    plt.close(fig)


for mode, t in THEME.items():
    for fn in (speedup, scaling_n, scaling_window, scaling_signals, scaling_panel, scaling_threads):
        fn(mode, t)
print("charts in", os.path.abspath(OUT))
