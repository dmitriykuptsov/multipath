"""Replay the historical simulator at ca420f2 against the saved tables."""

import csv
import io
import runpy
import subprocess
import sys
from contextlib import redirect_stdout
from itertools import permutations
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from reproduce import distances

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
REVISION = "ca420f2cee7021be8c04feea78a6790fbb5c9987"


def fast_sort(analyzer):
    analyzer.packets.sort(key=lambda p: p.arrivalTimestamp)
    ts = np.asarray([p.arrivalTimestamp for p in analyzer.packets]).reshape(-1)
    if not np.isfinite(ts).all() or not np.all(np.diff(ts) > 0):
        raise ValueError("Ties or invalid timestamps require the original sort")
    return [p.sequence for p in analyzer.packets]


def current_distance(analyzer):
    order = np.asarray(analyzer.sequence)
    # Preserve the skipped penultimate position in src/utils.py for this replay.
    return (int(distances(order).sum()) - int(order[-2] > order[-1])) / len(order)


def cross_check():
    wrong = total = 0
    for n in range(2, 7):
        for order in permutations(range(n)):
            packets = [Packet(i, order.index(i), 0) for i in range(n)]
            analyzer = Analyzer(packets.copy())
            assert tuple(analyzer.getSequence()) == order
            analyzer.packets = packets
            assert tuple(fast_sort(analyzer)) == order
            measured = analyzer.computeReorderingDistance()
            assert measured == current_distance(analyzer)
            exact = sum(max((j - i for j in range(i + 1, n) if order[j] < x),
                            default=0) for i, x in enumerate(order)) / n
            assert exact == distances(np.array(order)).mean()
            wrong += measured != exact
            total += 1
    print(f"Replay agrees with Analyzer on {total} permutations. "
          f"Analyzer differs from the paper on {wrong}.", flush=True)


def files():
    for scheduler in ("bn", "wrr"):
        for kind in ("identical", "similar"):
            yield f"params_{scheduler}_{kind}.txt", f"{scheduler}_{kind}.csv"
        yield f"params_pareto_{scheduler}_similar.txt", f"{scheduler}_pareto_similar.csv"
        yield f"2paths_{scheduler}.txt", f"2paths_{scheduler}_exponential.txt"
        yield f"2paths_{scheduler}_pareto.txt", f"2paths_{scheduler}_pareto.txt"
    yield "test_params.txt", None


def rerun(source):
    stream = io.StringIO()
    script = str(SOURCE / "simulator.py")
    with patch.object(Analyzer, "__sort__", fast_sort), \
            patch.object(Analyzer, "computeReorderingDistance", current_distance), \
            patch.object(sys, "argv", [script, "--file", str(source)]), \
            redirect_stdout(stream):
        runpy.run_path(script, run_name="__main__")
    return np.array([[float(x) for x in row.split()] for row in stream.getvalue().splitlines()
                     if row and not row.startswith("Scheduler ")])


def earlier_variant(source, rows):
    """Check traceable historical differences without changing the working tree."""
    name = source.name
    if name.endswith("_identical.txt") or name in ("params_bn_similar.txt", "test_params.txt"):
        return "", None
    variant = []
    if name.startswith("params_"):
        config = source.read_text()
        if "pareto" in name:
            config = config.replace(" 2 2 10 10", " 2 3 10 10")
            variant.append("shape 2-3")
        if "wrr" in name:
            variant.append("pre-ca420f2 WRR")
        with TemporaryDirectory() as directory:
            old = Path(directory) / name
            old.write_text(config)
            with patch.object(scheduler, "math", SimpleNamespace(ceil=int)):
                rows = rerun(old)
    if name != "params_wrr_similar.txt":
        variant.append("no extra zeros")
        # For equal numbers of measurements and zeros, Var(X) = 2*(Var(Y)-E[Y]^2).
        rows = rows[:, :3].copy()
        rows[:, 2] = np.sqrt(2 * (rows[:, 2] ** 2 - rows[:, 1] ** 2))
        rows[:, 1] *= 2
    return " + ".join(variant), rows


def main():
    cross_check()
    with (HERE / "replay.csv").open("w", newline="") as output:
        writer = csv.writer(output, lineterminator="\n")
        writer.writerow(["input", "case", "paths", "scheduler", "mean", "sd", "throughput",
                         "saved_file", "saved_mean", "saved_sd", "saved_throughput", "match",
                         "variant", "variant_mean", "variant_sd", "variant_throughput", "variant_match"])
        for name, saved in files():
            source = ROOT / "input" / name
            params = ParamsParser(source).simulations
            rows = rerun(source)
            variant, earlier = earlier_variant(source, rows)
            old = np.loadtxt(ROOT / "output" / saved) if saved else None
            assert len(rows) == len(params) and (old is None or len(old) == len(rows))
            matches = 0
            for i, (p, row) in enumerate(zip(params, rows), start=1):
                assert row[0] == p.numPaths
                previous = []
                match = ""
                if saved:
                    # Fixed two-path tables use case numbers, not path counts.
                    assert old[i - 1, 0] == (i if p.twoPaths else p.numPaths)
                    previous = list(old[i - 1, 1:])
                    match = bool(np.allclose(row[1:1 + len(previous)], previous,
                                             rtol=1e-10, atol=1e-9))
                    matches += match
                other = list(earlier[i-1, 1:]) if variant else []
                other_match = (bool(np.allclose(other, previous, rtol=1e-9, atol=1e-7))
                               if variant else "")
                writer.writerow([name, i, int(row[0]), p.scheduler, *row[1:], saved,
                                 *previous, *([""] * (3 - len(previous))), match,
                                 variant, *other, *([""] * (3 - len(other))), other_match])
            output.flush()
            print(name, f"{matches}/{len(rows)} match" if saved else "no saved data", flush=True)


if __name__ == "__main__":
    # Keep the original audit reproducible after correcting the live simulator.
    with TemporaryDirectory() as directory:
        SOURCE = Path(directory)
        for name in ("simulator.py", "scheduler.py", "utils.py", "delays.py"):
            contents = subprocess.check_output(["git", "show", f"{REVISION}:src/{name}"], cwd=ROOT)
            (SOURCE / name).write_bytes(contents)
        sys.path.insert(0, directory)
        import scheduler
        from utils import Analyzer, Packet, ParamsParser
        main()
