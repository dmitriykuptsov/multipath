"""Independent paired simulation for CAMADA Figs. 2–6 and the local parameter ranges."""

import csv
from pathlib import Path

import numpy as np
from scipy.stats import t

HERE = Path(__file__).resolve().parent
N = 10_000
ROUNDS = 100
SEED = 20261228
EXP = [(0.01, 0.02), (0.03, 0.05), (0.1, 0.2), (0.3, 0.5),
       (1, 2), (2.5, 3), (3, 3.5), (3.5, 4)]
PARETO = [(1.5, 1.8), (2, 2.3), (2.5, 2.8), (3, 3.3),
          (3.5, 3.8), (4, 4.3), (4.5, 4.8), (5, 5.3)]
POLICIES = ("bn", "floor", "scaled", "carry")
METRICS = ("distance", "entropy", "throughput", "allocation_error")


def paper_cases():
    for figure in range(2, 7):
        for family in ("exp", "pareto"):
            if figure == 6:
                for case, interval in enumerate(EXP if family == "exp" else PARETO, 1):
                    exp = interval if family == "exp" else (1, 2)
                    pareto = interval if family == "pareto" else (2.5, 2.7)
                    yield str(figure), family, case, [exp, (*pareto, 2, 3)]
            else:
                for m in range(2, 16):
                    if figure == 2:
                        params = (0.3, 0.3) if family == "exp" else (2.3, 2.3, 10, 10)
                    elif figure == 3:
                        params = (0.3, 0.4) if family == "exp" else (2, 3, 10, 20)
                    else:
                        params = None  # Slow/fast class is drawn for each path.
                    yield str(figure), family, m, [params] * m


def local_cases():
    """Read both scheduler configurations independently of the source parser."""
    for name in ("params_{}_identical", "params_{}_similar", "params_pareto_{}_similar",
                 "2paths_{}", "2paths_{}_pareto"):
        bn, wrr = [(HERE.parent / "input" / (name.format(scheduler) + ".txt")).read_text()
                   for scheduler in ("bn", "wrr")]
        assert bn.replace(" bn ", " wrr ").split() == wrr.split()
        lines = bn.strip().splitlines()
        for case, (counts, config) in enumerate(zip(lines[::2], lines[1::2]), 1):
            m, rounds, packets = map(int, counts.split())
            assert packets == N and rounds == 20
            family, _, *args = config.split()
            size = 2 if family == "exponential" else 4
            if args[-1] == "2paths":
                args.pop()
            values = list(map(float, args))
            specs = [tuple(values[i:i + size]) for i in range(0, len(values), size)]
            assert len(specs) in (1, m) and all(len(s) == size for s in specs)
            yield "local", name.format("bn"), case, specs * (m // len(specs))


def paths(rng, figure, family, specs):
    """Return (rate, Pareto shape or None, Pareto minimum or None) for each path."""
    params = []
    for spec in specs:
        if spec is None:
            slow = rng.random() < (0.75 if figure == "4" else 0.25)
            if family == "exp":
                spec = (0.1, 0.12) if slow else (0.3, 0.4)
            else:
                spec = (2, 2.3, 10, 30) if slow else (3.3, 3.4, 1, 5)
        x = rng.uniform(*spec[:2])
        if len(spec) == 2:
            params.append((x, None, None))
        else:
            minimum = rng.uniform(*spec[2:])
            params.append(((x - 1) / (x * minimum), x, minimum))
    return sorted(params, key=lambda p: p[0])


def assignments(rates, n, rng):
    """Compare integer WRR weights with a control that carries fractional visits."""
    p = rates / rates.sum()
    routes = [rng.choice(len(rates), n, p=p)]
    weights = rates / rates.min()
    ids = np.arange(len(rates))
    if np.all(weights == 1):
        rr = np.resize(ids, n)
        return [routes[0], rr, rr, rr]
    for batches in (np.floor(weights), np.rint(10 * weights)):
        cycle = np.repeat(ids, batches.astype(int))
        routes.append(np.resize(cycle, n))
    # Cumulative quota for path i after k complete passes is floor(k * weight_i).
    passes = int(np.ceil((n + len(ids)) / weights.sum()))
    quotas = np.floor(np.arange(passes + 1)[:, None] * weights).astype(int)
    visits = np.diff(quotas, axis=0)
    routes.append(np.repeat(np.tile(ids, passes), visits.ravel())[:n])
    return routes


def distances(order):
    """Distance to the last smaller sequence number, indexed by sent packet."""
    positions = np.empty(len(order), dtype=int)
    positions[order] = np.arange(len(order))
    return np.maximum.accumulate(positions) - positions


def measure(route, clocks, p):
    n = len(route)
    arrivals = np.empty(n)
    counts = np.bincount(route, minlength=len(p))
    for i, times in enumerate(clocks):
        arrivals[route == i] = times[:counts[i]]
    order = arrivals.argsort(kind="stable")
    freq = np.bincount(np.arange(n) - order + n - 1)
    f = freq[freq > 0] / n
    return (distances(order).mean(), -np.sum(f * np.log(f)),
            1500 * n / arrivals[order[-1]], 0.5 * np.abs(counts / n - p).sum())


def trial(params, choice_rng, delay_rng, n=N, shuffle_rng=None):
    rates = np.array([row[0] for row in params])
    routes = assignments(rates, n, choice_rng)
    needed = np.max([np.bincount(r, minlength=len(rates)) for r in routes], axis=0)
    # Every scheduler sees the same first j services on each path. Reset to t=0.
    clocks = []
    for (rate, shape, minimum), count in zip(params, needed):
        if shape is None:
            delays = delay_rng.exponential(1 / rate, count)
        else:
            delays = minimum * (1 + delay_rng.pareto(shape, count))
        clocks.append(np.cumsum(delays))
    p = rates / rates.sum()
    results = [measure(routes[0], clocks, p), measure(routes[1], clocks, p)]
    for route in routes[2:]:
        results.append(results[1] if route is routes[1] else measure(route, clocks, p))
    if shuffle_rng is not None:
        # Random order conditional on exactly the same path counts as floor WRR.
        shuffled = measure(shuffle_rng.permutation(routes[1]), clocks, p)
        assert shuffled[2:] == results[1][2:]
        results.append(shuffled)
    return results


def simulate(case, index, repeats, seed=SEED, shuffle=False):
    figure, family, _, specs = case
    streams = np.random.SeedSequence([seed, index]).spawn(3)
    path_rng, choice_rng, delay_rng = map(np.random.default_rng, streams)
    shuffle_rng = np.random.default_rng([4133, index]) if shuffle else None
    return np.array([trial(paths(path_rng, figure, family, specs), choice_rng, delay_rng,
                           shuffle_rng=shuffle_rng)
                     for _ in range(repeats)])


def summarize(case, samples):
    figure, group, x, specs = case
    n = len(samples)
    critical = t.ppf(0.975, n - 1)
    for k, metric in enumerate(METRICS):
        a = samples[:, :, k]
        row = dict(figure=figure, group=group, x=x, paths=len(specs), rounds=n, metric=metric)
        for j, name in enumerate((POLICIES + ("shuffle",))[:a.shape[1]]):
            row[name] = a[:, j].mean()
            row[name + "_sd"] = a[:, j].std(ddof=1)
            if j:
                reference = 1 if name == "shuffle" else 0
                delta = a[:, j] - a[:, reference]
                half = critical * delta.std(ddof=1) / np.sqrt(n)
                row[name + "_minus_" + POLICIES[reference]] = delta.mean()
                row[name + "_lo"] = delta.mean() - half
                row[name + "_hi"] = delta.mean() + half
        yield {key: round(float(v), 8) if isinstance(v, np.floating) else v
               for key, v in row.items()}


def run(cases, dest, repeats, offset, seed=SEED, shuffle=False):
    with (HERE / dest).open("w", newline="") as f:
        writer = None
        for index, case in enumerate(cases, offset):
            result = simulate(case, index, repeats, seed, shuffle)
            for row in summarize(case, result):
                if writer is None:
                    writer = csv.DictWriter(f, row.keys(), lineterminator="\n")
                    writer.writeheader()
                writer.writerow(row)
            f.flush()
            if case[2] in (1, 15):
                print(dest, *case[:3], flush=True)


if __name__ == "__main__":
    run(paper_cases(), "paper.csv", ROUNDS, 0, shuffle=True)
    run(local_cases(), "local.csv", 20, 1000)
    run(paper_cases(), "repeat.csv", 500, 0, seed=SEED + 1)
