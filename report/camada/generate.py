"""Build the CAMADA reproduction report from the archived simulation runs."""

import csv
import json
from pathlib import Path

import numpy as np
from matplotlib import rc_context
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import FancyArrowPatch, Rectangle

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUTPUT = ROOT / "output" / "camada"
CONFIG = json.loads((ROOT / "input" / "camada.json").read_text())
RUNS = {100: 1, 500: 2}
METRICS = ("distance", "entropy")
FAMILIES = ("exp", "pareto")
TITLES = {
    2: "Identical paths",
    3: "Similar paths",
    4: "Each path has a 75% probability of being slow",
    5: "Each path has a 25% probability of being slow",
    6: "One exponential and one Pareto path",
}

# A4 landscape. All coordinates below are in points from the top left.
W, H = 842, 595
INK, MUTED, RULE = "#142E43", "#455D70", "#D8E3EA"
TEAL, LIGHT, BLUE, RED = "#02746F", "#EAF6F4", "#175FB9", "#BC3F16"


def read_results(path, rounds=None):
    data = {}
    with path.open() as f:
        for r in csv.DictReader(f):
            if r["metric"] not in METRICS:
                continue
            key = (int(r["figure"]), r["group"], r["metric"], int(r["x"]))
            if key in data:
                raise ValueError(f"Duplicate {key} in {path}")
            if rounds and (int(r["rounds"]), int(r["seed"])) != (rounds, RUNS[rounds]):
                raise ValueError(f"Unexpected trial count or seed in {path}")
            columns = ["bn", "wrr", "bn_sd", "wrr_sd"]
            if rounds:
                columns += ["wrr_minus_bn", "lo", "hi"]
            data[key] = {k: float(r[k]) for k in columns}
    expected = {(fig, group, metric, x) for fig in TITLES
                for group in FAMILIES for metric in METRICS for x in settings(fig)}
    if data.keys() != expected:
        raise ValueError(f"Unexpected experiment grid in {path}")
    return data


def settings(number):
    return range(1, 9) if number == 6 else CONFIG["table_i"]["path_counts"]


def text(fig, x, y, value, size=11, color=INK, bold=False, align="left"):
    fig.text(x / W, 1 - y / H, value, va="top", ha=align, fontsize=size,
             weight="bold" if bold else "normal", color=color, linespacing=1.42)


def box(fig, x, y, w, h, color):
    fig.add_artist(Rectangle((x / W, 1 - (y + h) / H), w / W, h / H,
                             transform=fig.transFigure, facecolor=color, edgecolor="none"))


def page(number, section, title, subtitle, tag=""):
    fig = Figure(figsize=(W / 72, H / 72), facecolor="white")
    text(fig, 42, 26, "CAMADA     /     " + section, 10, TEAL, True)
    text(fig, 800, 26, tag, 10, MUTED, True, "right")
    text(fig, 42, 48, title, 23, INK, True)
    text(fig, 42, 83, subtitle, 11.2, MUTED)
    box(fig, 42, 554, 758, 0.8, RULE)
    text(fig, 42, 564, "Multipath packet reordering     /     Reproduction report", 9, MUTED)
    text(fig, 800, 564, f"{number:02}    /    14", 9, TEAL, True, "right")
    return fig


def table(fig, y, xs, headers, rows, height, total=False):
    """Left-align the row label and center each numeric column."""
    for i, row in enumerate([headers, *rows]):
        top = y + i * height
        last = total and i == len(rows)
        if i == 0 or last:
            box(fig, 42, top, 758, height, INK if not i else LIGHT)
        else:
            box(fig, 42, top + height, 758, .65, RULE)
        for j, (x, cell) in enumerate(zip(xs, row)):
            text(fig, x, top + (height - 11) / 2 - 1, str(cell), 10 if not i else 11,
                 "white" if not i else INK, not i or last, "center" if j else "left")


def overview(paper, sims):
    fig = page(1, "REPRODUCTION REPORT", "Packet reordering in multipath streaming",
               "The simulator reproduces the advantage of WRR on identical paths and of BN on similar paths.",
               "FIGURES 1–6")
    box(fig, 42, 116, 3, 59, TEAL)
    text(fig, 56, 116, "The paper overstates BN’s advantage on slow and fast paths.", 14, INK, True)
    text(fig, 56, 140, "In both slow/fast experiments, Bernoulli scheduling (BN) lowers mean maximum distance on exponential paths.\n"
         "With 9–15 Pareto paths, quantized weighted round robin (WRR) has the lower distance in the 500-trial repeat.", 11)
    text(fig, 42, 200, "How often did the simulation agree with the paper?", 14, INK, True)
    text(fig, 42, 223, "Each pair gives counts for 100 / 500 trials. Agreement means the same scheduler had the lower mean.", 10.8, MUTED)

    def lower(row):
        return row["bn"] < row["wrr"]

    rows = []
    for number, label in [(2, "2    Identical"), (3, "3    Similar"), (4, "4    Slow path probability 75%"),
                          (5, "5    Slow path probability 25%"), (6, "6    Mixed pair"), (None, "All settings")]:
        keys = [k for k in paper if number is None or k[0] == number]
        counts = []
        for agreement in (False, True):
            for metric in METRICS:
                cases = [k for k in keys if k[2] == metric]
                values = []
                for run in sims.values():
                    if agreement:
                        values.append(sum(lower(run[k]) == lower(paper[k]) for k in cases))
                    else:
                        values.append(sum(lower(run[k]) for k in cases))
                counts.append(" / ".join(map(str, values)))
        rows.append([label, len(keys) // 2, *counts])
    table(fig, 249, [54, 272, 364, 479, 610, 737],
          ["Figure and setting", "Cases", "BN lower distance", "BN lower entropy",
           "Distance agrees", "Entropy agrees"], rows, 26, total=True)
    text(fig, 42, 448, "The counts compare means, even for close results. Page 9 examines the uncertainty in the slow/fast experiments.", 10.4, MUTED)
    text(fig, 42, 475, "Model and inputs   2–3      •      100 trials   4–8      •      Interpretation   9      •      500 trials   10–14", 10.6, TEAL, True)
    text(fig, 42, 508, "Source     D. Korzun, D. Kuptsov and A. Gurtov, A Simulation Study of Stochastic Compensation for Packet Reordering\n"
         "in Multipath Data Streaming. The manuscript is included in CAMADA/packet_reordering.pdf.", 10, MUTED)
    return fig


def schematic():
    fig = page(2, "FIGURE 1", "How packets arrive out of order",
               "Each path preserves the order of its packets. Across paths, different service times can change the arrival order.",
               "RECONSTRUCTED SCHEMATIC")

    def arrow(x, end, y):
        fig.add_artist(FancyArrowPatch((x / W, 1 - y / H), (end / W, 1 - y / H),
                                      transform=fig.transFigure, arrowstyle="-|>", lw=1.2,
                                      shrinkA=0, shrinkB=0, mutation_scale=10, color=MUTED))

    text(fig, 42, 164, "Send order", 11, MUTED, True)
    text(fig, 627, 164, "Arrival order", 11, MUTED, True)
    text(fig, 417, 114, "Parallel first-come, first-served queues", 11, TEAL, True, "center")
    arrow(42, 202, 211)
    arrow(594, 773, 211)
    for x, label in [(202, "A"), (773, "B")]:
        box(fig, x, 197, 27, 28, INK)
        text(fig, x + 13.5, 203, label, 13, "white", True, "center")
    for x, label in [(53, "1"), (80, "2"), (115, "…"), (149, "n"), (177, "…"),
                     (607, "$x_1$"), (634, "$x_2$"), (663, "…"), (690, "$x_n$"),
                     (718, "$x_m$"), (742, "…"), (760, "$x_N$")]:
        if label != "…":
            box(fig, x - 2.5, 204, 5, 14, TEAL)
        text(fig, x, 226, label, 11, INK, False, "center")
    box(fig, 229, 210.4, 30, 1.2, MUTED)
    for x in [258, 593]:
        box(fig, x, 150, 1.2, 122, MUTED)
    for y, name, count in [(150, "M", 6), (187, "j", 4), (235, "i", 2), (272, "1", 5)]:
        arrow(259, 285, y)
        box(fig, 285, y - 13, 281, 26, LIGHT)
        text(fig, 298, y - 7, f"Path  ${name}$", 11)
        for i in range(count):
            box(fig, 545 - i * 13, y - 9, 9, 18, TEAL)
        arrow(566, 593, y)
    text(fig, 425, 199, "⋮", 16, MUTED, False, "center")
    text(fig, 42, 309, r"Packet $x_n$ occupies position $n$ at the destination. When $n<m$ and $x_n>x_m$, the pair is out of order by $m-n$ positions.", 11.4)
    box(fig, 42, 342, 758, 38, LIGHT)
    text(fig, 56, 353, "Example", 11.5, TEAL, True)
    text(fig, 144, 353, "Sent     1   2   3   4", 11.5, INK, True)
    text(fig, 317, 353, "Received     1   3   2   4", 11.5, INK, True)
    text(fig, 530, 353, "Packet 3 arrives before packet 2.", 11.5)
    text(fig, 42, 402, "Mean maximum distance", 14, INK, True)
    text(fig, 433, 402, "Reorder entropy", 14, INK, True)
    text(fig, 42, 428, "Find the most distant later arrival with a smaller packet\n"
         "number. Record the gap in positions, or zero if there is\n"
         "no such packet. Average the gaps over all positions.", 11)
    text(fig, 433, 428, "For each packet, subtract its send position from its arrival\n"
         "position. Let f(k) be the fraction with displacement k.\n"
         "Entropy is the sum of −f(k) ln f(k) over nonzero frequencies.", 11)
    text(fig, 42, 499, "The gaps are 0, 1, 0, 0. The mean is 0.25 packets.", 10.6, TEAL, True)
    text(fig, 433, 499, "Displacements 0, −1, +1, 0 give 1.04 nats.", 10.6, TEAL, True)
    text(fig, 42, 531, "Redrawn from Figure 1 and Section II of the manuscript. The four-packet example illustrates the two measures.", 9.8, MUTED)
    return fig


def bounds(values):
    a, b = values
    return f"{a:g}" if a == b else f"{a:g}–{b:g}"


def methods():
    fig = page(3, "SIMULATION DESIGN", "What the two runs compare",
               "Each setting uses 10,000 packets per stream. The first run uses 100 paired trials (seed 1), the repeat 500 (seed 2).",
               "128 SETTINGS")
    text(fig, 42, 121, "Bernoulli scheduling", 13, BLUE, True)
    text(fig, 434, 121, "Quantized weighted round robin", 13, RED, True)
    text(fig, 42, 146, "A path’s rate is the inverse of its mean service time.\n"
         "BN chooses a path independently for every packet.\n"
         "Each probability equals the path rate divided by the\n"
         "sum of all rates.", 11)
    text(fig, 434, 146, "WRR cycles from the slowest to the fastest path. Each\n"
         "visit sends floor(path rate / slowest rate) packets. The\n"
         "batch stays fixed throughout the stream. The manuscript\n"
         "leaves the scale and rounding rule open.", 11)
    text(fig, 42, 227, "Figures 2–5   /   2 to 15 paths from one delay family", 13, INK, True)
    inputs = CONFIG["table_i"]
    rows = []
    for name in ("identical", "similar", "slow", "fast"):
        shape = inputs["pareto"][name]
        rows.append([name.capitalize(), bounds(inputs["exponential"][name]),
                     bounds(shape[:2]), bounds(shape[2:])])
    table(fig, 251, [55, 307, 512, 709],
          ["Path type", "Exponential rate λ", "Pareto shape a", "Pareto minimum m"], rows, 22)
    text(fig, 42, 373, "Each range denotes a uniform draw. Mean service time is 1/λ for exponential delays and am/(a − 1) for Pareto delays.\n"
         "In Figures 4 and 5, each path independently has a 75% or 25% chance of being slow, respectively.", 10.7, MUTED)
    text(fig, 42, 416, "Figure 6   /   Two paths from different families", 13, INK, True)
    text(fig, 42, 439, "One sweep varies the exponential rate with Pareto shape in 2.5–2.7. The other varies Pareto shape with rate in 1–2.\n"
         "The Pareto minimum ranges from 2 to 3. The eight intervals for each sweep appear on the horizontal axes.", 10.7)
    text(fig, 42, 482, "Simulation choices for pairing and arrival times", 13, INK, True)
    text(fig, 42, 505, "Each trial draws fresh paths and shares the same per-path service draws between schedulers. Each queue starts at zero.\n"
         "Service times accumulate within a queue. Sorting by completion time gives arrival order, with ties resolved by send order.", 10.7)
    return fig


# The same axes are used in the original-sized run and the larger repeat.
SCALES = {
    2: [(0, 800, 200), (4.5, 7.5, .75), (0, 1000, 250), (4.5, 7.5, .75)],
    3: [(0, 1000, 250), (4.5, 8.5, 1), (0, 1800, 450), (4.5, 8.5, 1)],
    4: [(0, 1200, 300), (4, 8, 1), (-110, 1800, 450), (4, 8, 1)],
    5: [(0, 1200, 300), (4, 8, 1), (-110, 1800, 450), (4, 8, 1)],
    6: [(-75, 1200, 300), (3, 9, 1.5), (-220, 800, 200), (4, 7, .75)],
}
FINDINGS = {
    100: {
        2: "WRR has lower distance and entropy at every path count. Distance grows nearly linearly for both schedulers.",
        3: "BN has lower distance and entropy in all 28 settings. The largest distance gaps occur with Pareto delays.",
        4: "BN has lower entropy throughout. On Pareto paths, its mean distance rises above WRR’s at eight paths.",
        5: "With Pareto delays, the ranking reverses first for distance and then for entropy as the number of paths grows.",
        6: "BN lowers distance in all 16 settings. WRR has lower entropy in five, including the lowest rate and shape intervals.",
    },
    500: {
        2: "All 28 settings still favor WRR on both measures. With equal rates, WRR sends one packet per visit.",
        6: "The paper shows a near tie in the first rate interval. BN has lower mean distance in all 16 settings in the repeat.",
    },
}


def axes(fig, x, top, width, height, title):
    ax = fig.add_axes((x / W, 1 - (top + height) / H, width / W, height / H))
    ax.set_title(title, loc="left", pad=10, fontsize=10.8, color=INK, weight="bold")
    ax.spines[:].set_visible(False)
    ax.tick_params(colors=MUTED, labelsize=9.1, length=0, pad=5)
    ax.set_axisbelow(True)
    ax.grid(axis="y", lw=.75, color=RULE)
    return ax


def results(number, rounds, paper, sim):
    repeat = rounds == 500
    if repeat and number in (3, 4, 5):
        paths = 10 if number == 3 else 15
        key = (number, "pareto", "distance", paths)
        finding = (f"At {paths} Pareto paths, BN averages {sim[key]['bn']:,.0f} packets and WRR averages "
                   f"{sim[key]['wrr']:,.0f}. The paper shows about {paper[key]['bn']:,.0f} and {paper[key]['wrr']:,.0f}.")
    else:
        finding = FINDINGS[rounds][number]
    fig = page(number + (8 if repeat else 2), f"FIGURE {number}", TITLES[number],
               finding, f"{rounds} PAIRED TRIALS    /    SEED {RUNS[rounds]}")
    styles = [("BN simulation", BLUE, None), ("Quantized WRR simulation", RED, None),
              ("BN in paper", BLUE, "o"), ("WRR in paper", RED, "s")]
    handles = [Line2D([], [], color=c, label=label, marker=mark, markerfacecolor="white",
                      markersize=5.4, markeredgewidth=1.3, lw=2.3, ls="none" if mark else "-")
               for label, c, mark in styles]
    fig.legend(handles=handles, loc="upper left", bbox_to_anchor=(40 / W, 1 - 106 / H),
               labelcolor=INK, ncol=4, columnspacing=2.6, frameon=False, fontsize=10)
    xs = np.array(settings(number))
    mixed = number == 6
    for i, group in enumerate(FAMILIES):
        row = ("Vary rate λ", "Vary shape a")[i] if mixed else ("Exponential", "Pareto")[i]
        for j, metric in enumerate(METRICS):
            label = ("Mean maximum distance (packets)", "Reorder entropy (nats)")[j]
            width, height = 336, 116 if mixed else 124
            ax = axes(fig, 73 + j * 388, 166 + 187 * i, width, height,
                      f"{row}   /   {label}")
            ax.set_xlim(xs[0] - .32, xs[-1] + .32)
            low, high, step = SCALES[number][2 * i + j]
            ax.set_ylim(low, high)
            ax.set_yticks(np.arange(low if low > 0 else np.ceil(low / step) * step, high + .001, step))
            if mixed:
                intervals = CONFIG["table_ii"][("varied_rates", "varied_shapes")[i]]
                ax.set_xticks(xs, [bounds(v) for v in intervals], rotation=24, ha="right",
                              rotation_mode="anchor", fontsize=8.3)
            else:
                ax.set_xticks(xs)
                ax.set_xlabel("Number of paths", labelpad=4, color=MUTED, fontsize=9.8)

            def values(data, col):
                return np.array([data[number, group, metric, x][col] for x in xs])

            # Separate paper symbols only when the two means would obscure each other.
            overlap = np.abs(values(paper, "bn") - values(paper, "wrr")) < 6 * (high - low) / height
            offset = overlap * 3.5 * np.ptp(ax.get_xlim()) / width
            for k, (policy, color, mark) in enumerate([("bn", BLUE, "o"), ("wrr", RED, "s")]):
                y, sd = values(sim, policy), values(sim, policy + "_sd")
                original = values(paper, policy)
                if min((y - sd).min(), original.min()) < low or max((y + sd).max(), original.max()) > high:
                    raise ValueError(f"Clipped values in Figure {number}, {group} {metric}")
                ax.errorbar(xs + (k - .5) * .105, y, yerr=sd, fmt="none", color=color,
                            alpha=.5, linewidth=.9, capsize=2, zorder=1)
                ax.plot(xs, y, color=color, lw=2.1, zorder=2)
                ax.plot(xs + (offset if k else -offset), original, ls="none", marker=mark,
                        markersize=5, markeredgewidth=1.25, color=color, markerfacecolor="white", zorder=3)
    text(fig, 42, 513, "Lines show means with ±1 sample standard deviation. Open symbols show estimated paper means, offset where they overlap.", 10, MUTED)
    if mixed:
        note = "Rate sweep with shape in 2.5–2.7. Shape sweep with rate in 1–2. The horizontal axis lists intervals in Table II order."
    elif number >= 4:
        note = "Both delay families use independent slow/fast draws. The lower error bar can fall below zero even though distance is nonnegative."
    else:
        note = "Each point summarizes streams of 10,000 packets. The left and right panels use the same streams."
    text(fig, 42, 530, note, 10, MUTED)
    return fig


def interpretation(sim):
    fig = page(9, "INTERPRETATION", "Where the distance ranking reverses",
               "For Pareto paths in Figures 4 and 5, the intervals favor BN at 2–6 paths and WRR at 9–15. They include zero at 7–8.",
               "500 PAIRED TRIALS")
    text(fig, 42, 119, "Mean distance difference in packets, WRR minus BN", 11, INK, True)
    text(fig, 800, 119, "Positive favors BN     /     Negative favors WRR", 10.5, TEAL, True, "right")
    for i, number in enumerate((4, 5)):
        ax = axes(fig, 73 + 388 * i, 178, 336, 123,
                  f"Figure {number}   /   {75 - 50 * i}% probability of a slow path")
        xs = settings(number)
        rows = [sim[number, "pareto", "distance", x] for x in xs]
        ax.set_xlim(1.6, 15.4)
        ax.set_xticks(xs)
        ax.set_xlabel("Number of Pareto paths", labelpad=4, color=MUTED, fontsize=9.8)
        ax.set_ylim(-440, 450)
        ax.set_yticks([-400, -200, 0, 200, 400])
        ax.axhline(0, c=INK, lw=1)
        ax.plot(xs, [r["wrr_minus_bn"] for r in rows], c=MUTED, lw=1.2)
        for x, row in zip(xs, rows):
            color = BLUE if row["lo"] > 0 else RED if row["hi"] < 0 else MUTED
            y = row["wrr_minus_bn"]
            ax.errorbar(x, y, yerr=[[y - row["lo"]], [row["hi"] - y]], fmt="o",
                        color=color, ms=4, capsize=2.5, lw=1.3)
    text(fig, 42, 351, "Bars here are pointwise 95% Student t intervals for paired mean differences. They have no multiple-comparison correction.", 10, MUTED)
    text(fig, 42, 381, "A counterexample to the paper’s claim", 13, INK, True)
    text(fig, 434, 381, "What the comparison establishes", 13, INK, True)
    text(fig, 42, 406, "At 15 paths in Figure 4, the paper puts BN about 90\n"
         "packets below WRR. The repeat puts BN 270 packets\n"
         "above WRR (95% interval, 239–301). The BN curve itself\n"
         "shifts, so WRR rounding alone cannot explain the gap.\n"
         "The cause remains unresolved.", 10.8)
    text(fig, 434, 406, "BN can reduce reordering relative to quantized WRR.\n"
         "Randomness and traffic shares both change. At rates of\n"
         "0.3 and 0.4, BN targets 43% and 57% of traffic. Fixed\n"
         "batches assign 50% to each. The comparison cannot\n"
         "isolate the effect of randomization.", 10.8)
    box(fig, 42, 496, 758, .8, RULE)
    text(fig, 42, 509, "The original C++ code and random seeds were unavailable. The Python runs use input/camada.json and output/camada/{100,500}.csv.\n"
         "The paper’s means come from its vector plots via validation/published.csv. Close rankings are sensitive to digitization and sampling.", 9.6, MUTED)
    return fig


def main():
    paper = read_results(ROOT / "validation" / "published.csv")
    sims = {n: read_results(OUTPUT / f"{n}.csv", n) for n in RUNS}
    metadata = {"Title": "Multipath packet reordering | CAMADA reproduction, Figures 1–6",
                "Subject": "Bernoulli scheduling and quantized weighted round robin",
                "CreationDate": None}
    with rc_context({"pdf.fonttype": 42, "font.family": "DejaVu Sans"}), \
            PdfPages(HERE / "CAMADA_reproduction.pdf", metadata=metadata) as pdf:
        pdf.savefig(overview(paper, sims))
        pdf.savefig(schematic())
        pdf.savefig(methods())
        for rounds, sim in sims.items():
            if rounds == 500:
                pdf.savefig(interpretation(sim))
            for number in TITLES:
                pdf.savefig(results(number, rounds, paper, sim))


if __name__ == "__main__":
    main()
