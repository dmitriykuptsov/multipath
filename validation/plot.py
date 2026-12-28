"""Create a five-page comparison of the paper's plots with the paired simulations."""

import csv
from pathlib import Path

from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator

from reproduce import EXP, PARETO

HERE = Path(__file__).resolve().parent
INK, MUTED, GRID = "#102d42", "#4b6275", "#d8e3e7"
BLUE, RED, TEAL = "#185db4", "#bf401d", "#00786c"
TITLES = [
    ("Identical paths", "With equal rates, WRR sends one packet per path. It lowers both measures in every case."),
    ("Similar paths", "BN beats WRR when weights round down. Carrying the fractional remainder reverses the ranking."),
    ("Slow and fast paths   /   75% slow", "The Pareto distance curves cross. BN has higher mean distance from eight paths onward."),
    ("Slow and fast paths   /   25% slow", "The Pareto distance curves cross again. The entropy advantage also reverses at ten paths."),
    ("One exponential and one Pareto path", "The first distance comparison is inconclusive at 100 trials. Distance and entropy can favor different schedulers."),
]
SERIES = [
    ("published", "bn", "Paper BN", BLUE, "o"),
    ("published", "wrr", "Paper WRR", RED, "s"),
    ("paper", "bn", "Rerun BN", BLUE, None),
    ("paper", "floor", "WRR, rounded down", RED, None),
    ("paper", "carry", "Fractional carry", TEAL, None),
]


def data(name):
    with (HERE / f"{name}.csv").open() as f:
        return {(int(row["figure"]), row["group"], row["metric"], int(row["x"])): row
                for row in csv.DictReader(f)}


def style(color, marker):
    if marker:
        return dict(color=color, marker=marker, markersize=5, markerfacecolor="white",
                    markeredgewidth=1.2, linestyle="none", zorder=4)
    return dict(color=color, linewidth=2.1, linestyle="--" if color == TEAL else "-")


def page(number, tables, *, series=None, finding=None, show_sd=False):
    title, default_finding = TITLES[number - 2]
    finding = finding or default_finding
    fig = Figure(figsize=(11.7, 8.3), facecolor="white")
    fig.text(.075, .939, f"CAMADA    /    FIGURE {number}     •     REPRODUCTION", color=TEAL,
             size=10, weight="bold")
    fig.text(.075, .878, title, size=23, color=INK, weight="bold")
    fig.text(.075, .833, finding, size=11, color=MUTED)
    if series is None:
        series = SERIES[:-1] if number == 2 else SERIES
    handles = [Line2D([], [], label=label, **style(c, m)) for _, _, label, c, m in series]
    fig.legend(handles=handles, loc="upper left", bbox_to_anchor=(.069, .805),
               labelcolor=INK, ncol=len(series), columnspacing=2, frameon=False,
               borderaxespad=0, fontsize=10)
    axes = fig.subplots(2, 2)
    fig.subplots_adjust(left=.077, right=.961, top=.696, bottom=.15, hspace=.60, wspace=.22)
    for i, group in enumerate(("exp", "pareto")):
        family = ("Exponential", "Pareto")[i]
        for j, metric in enumerate(("distance", "entropy")):
            ax = axes[i, j]
            label = ("Mean maximum distance (packets)", "Displacement entropy (nats)")[j]
            title = ("Vary exponential rate", "Vary Pareto shape")[i] if number == 6 else family
            ax.set_title(f"{title}   /   {label}", color=INK, size=10.5, loc="left",
                         weight="bold", pad=10)
            x = list(range(1, 9) if number == 6 else range(2, 16))
            for source, policy, _, color, mark in series:
                y = [float(tables[source][number, group, metric, k][policy]) for k in x]
                ax.plot(x, y, **style(color, mark))
                if show_sd and source == "simulator":
                    sd = [float(tables[source][number, group, metric, k][policy+"_sd"]) for k in x]
                    ax.errorbar(x, y, yerr=sd, fmt="none", color=color, alpha=.42,
                                linewidth=.8, capsize=2, zorder=1)
            ax.set_axisbelow(True)
            ax.grid(axis="y", color=GRID, lw=.7)
            ax.spines[:].set_visible(False)
            ax.tick_params(colors=MUTED, length=0, pad=6, labelsize=9)
            ax.yaxis.set_major_locator(MaxNLocator(5))
            ax.margins(x=.02, y=.10)
            if j == 0 and not show_sd:
                ax.set_ylim(bottom=0)
            elif j == 0:
                ax.set_ylim(bottom=min(0, ax.get_ylim()[0]))
            if number == 6:
                labels = [f"{a:g}–{b:g}" for a, b in (EXP if i == 0 else PARETO)]
                ax.set_xticks(x, labels, rotation=28, ha="right", fontsize=8)
            else:
                ax.set_xticks([2, 4, 6, 8, 10, 12, 15])
                ax.set_xlabel("Number of paths", color=MUTED, size=9, labelpad=5)
    fig.text(.075, .057, "Points show the original figure means. Lines show means over 100 paired streams of 10,000 packets each.",
             size=9, color=INK)
    note = ("Bars show one sample standard deviation in the corrected simulator. Lower values indicate less reordering."
            if show_sd else "Lower values indicate less reordering. The data tables include standard deviations and paired intervals.")
    fig.text(.075, .033, note,
             size=9, color=MUTED)
    fig.text(.958, .043, f"{number - 1} / 5", ha="right", color=TEAL, weight="bold", size=10)
    return fig


if __name__ == "__main__":
    tables = {name: data(name) for name in ("published", "paper")}
    with PdfPages(HERE / "comparison.pdf",
                  metadata={"Title": "Multipath packet reordering | CAMADA reproduction"}) as pdf:
        for figure in range(2, 7):
            pdf.savefig(page(figure, tables))
