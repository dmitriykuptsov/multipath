"""Read approximate plotted means and SDs from the R PDFs used in experiment.tex."""

import csv
import re
import sys
import zlib
from pathlib import Path

import numpy as np


def read_panel(pdf, n):
    # These particular R PDFs use one compressed ASCII graphics stream per panel.
    for raw in re.findall(rb"stream\r?\n(.*?)\r?\n?endstream", pdf.read_bytes(), re.S):
        try:
            data = zlib.decompress(raw).decode("ascii")
        except (UnicodeError, zlib.error):
            continue
        if "(WRR)" in data and "(BN)" in data:
            break
    else:
        raise ValueError(f"No panel in {pdf}")

    # The tick marks are 10.8 points long. Use the tick lines, not text baselines.
    lines = np.array(re.findall(r"^([\d.]+) ([-\d.]+) m ([\d.]+) ([-\d.]+) l S", data, re.M),
                     dtype=float)
    x1, y1, x2, y2 = lines.T
    ticks = y1[np.isclose(x1 - x2, 10.8) & (y1 == y2)]
    # R omits some text labels to prevent overlaps, but keeps the tick marks.
    printed = np.array(re.findall(r"Tf 0.00 .*? Tm \(([0-9.]+)\) Tj", data), dtype=float)
    labels = printed[0] + np.arange(len(ticks)) * (printed[1] - printed[0])
    assert np.isin(printed, labels).all(), pdf
    scale, intercept = np.polyfit(ticks, labels, 1)
    assert np.max(abs(ticks * scale + intercept - labels)) < 0.03, pdf

    # Squares mark WRR means. BN uses the centroid of each triangle. Skip legends.
    squares = re.findall(r"^[\d.]+ ([\d.]+) ([\d.]+) \2 re S", data, re.M)
    triangles = re.findall(r"^([\d.]+) ([\d.]+) m\n[\d.]+ ([\d.]+) l\n"
                           r"[\d.]+ ([\d.]+) l\n\1 \2 l\nS", data, re.M)
    wrr = [float(y) + float(h)/2 for y, h in squares[-n:]]
    bn = [np.mean([float(y) for y in tri[1:]]) for tri in triangles[-n:]]
    centers = np.array(wrr + bn)
    assert len(centers) == 2*n, pdf
    # A few bars hit the page edge. The uncut half gives the full SD.
    bars = lines[(x1 == x2) & (y1 > y2)][:2*n]
    assert np.allclose(bars[:n, 0], bars[n:, 0]) and np.all(np.diff(bars[:n, 0]) > 0)
    up, down = bars[:, 1] - centers, centers - bars[:, 3]
    assert np.all((np.abs(up - down) < 0.03) | (bars[:, 1] == 504) | (bars[:, 3] == 0)), pdf
    means = centers * scale + intercept
    sds = np.maximum(up, down) * scale
    return zip(means[n:], sds[n:], means[:n], sds[:n])


def main(folder):
    panels = re.findall(r"\\includegraphics\[.*?\]\{(resources/.*?pdf)\}",
                        (folder / "experiment.tex").read_text())
    assert len(panels) == 20
    rows = []
    for i, panel in enumerate(panels):
        fig = 2 + i // 4
        group = "exp" if i % 4 < 2 else "pareto"
        metric = "entropy" if i % 2 else "distance"
        n, start = (8, 1) if fig == 6 else (14, 2)
        for x, values in enumerate(read_panel(folder / panel, n), start):
            rows.append([fig, group, x, metric, *[round(v, 4) for v in values]])
    with Path(__file__).with_name("published.csv").open("w", newline="") as output:
        writer = csv.writer(output, lineterminator="\n")
        writer.writerow(["figure", "group", "x", "metric", "bn", "bn_sd", "wrr", "wrr_sd"])
        writer.writerows(rows)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
