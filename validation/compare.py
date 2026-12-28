"""Compare the corrected simulator with the published curves and independent runs."""

import csv

from matplotlib.backends.backend_pdf import PdfPages

from plot import BLUE, RED, HERE, data, page

DEST = HERE.parent / "output" / "camada"
SERIES = [
    ("published", "bn", "Paper BN", BLUE, "o"),
    ("published", "wrr", "Paper WRR", RED, "s"),
    ("simulator", "bn", "Simulator BN", BLUE, None),
    ("simulator", "wrr", "Simulator WRR", RED, None),
]


def comparison():
    published = data("published")
    assert len(published) == 256
    with (DEST / "comparison.csv").open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["rounds", "figure", "group", "x", "metric", "paper_bn", "paper_wrr",
                         "sim_bn", "sim_wrr", "reference_bn", "reference_wrr",
                         "paper_ranking_match", "reference_ranking_match", "paired_95pct"])
        for rounds, reference in [(100, "paper"), (500, "repeat")]:
            simulator = data(DEST / str(rounds))
            independent = data(reference)
            assert len(simulator) == len(independent) == 512
            for key, original in published.items():
                row = simulator[key]
                assert int(row["rounds"]) == rounds
                ref = independent[key]
                bn, wrr = float(row["bn"]), float(row["wrr"])
                better = bn < wrr
                paper_match = better == (float(original["bn"]) < float(original["wrr"]))
                ref_match = better == (float(ref["bn"]) < float(ref["floor"]))
                lower = ("BN" if float(row["lo"]) > 0 else
                         "WRR" if float(row["hi"]) < 0 else "uncertain")
                writer.writerow([rounds, *key, original["bn"], original["wrr"], bn, wrr,
                                 ref["bn"], ref["floor"], paper_match, ref_match, lower])


def plots():
    tables = {"published": data("published"), "simulator": data(DEST / "100")}
    with PdfPages(DEST / "comparison.pdf",
                  metadata={"Title": "CAMADA | Published results and corrected simulator"}) as pdf:
        for figure in range(2, 7):
            counts = []
            for metric in ("distance", "entropy"):
                rows = [r for (number, _, measure, _), r in tables["simulator"].items()
                        if number == figure and measure == metric]
                counts.append(sum(float(r["bn"]) < float(r["wrr"]) for r in rows))
            finding = (f"BN has lower mean distance in {counts[0]} of {len(rows)} cases "
                       f"and lower mean entropy in {counts[1]} of {len(rows)} cases.")
            pdf.savefig(page(figure, tables, series=SERIES, finding=finding, show_sd=True))


if __name__ == "__main__":
    comparison()
    plots()
