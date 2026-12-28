"""FCFS multipath simulation for parameter files and the CAMADA paper."""

import argparse
import csv
from dataclasses import replace
import sys

import numpy as np

if __package__:
    from .experiments import paper_experiments
    from .scheduler import SchedulerFactory
    from .utils import Analyzer, ParamsParser
else:
    from experiments import paper_experiments
    from scheduler import SchedulerFactory
    from utils import Analyzer, ParamsParser


METRICS = ("distance", "entropy", "throughput", "allocation_error")


def analyze(route, paths, services):
    """Algorithm 1, evaluated in path order because the queues are independent."""
    counts = np.bincount(route, minlength=len(paths))
    arrivals = np.empty(len(route))
    for i, times in enumerate(services):
        # Packet positions for this path are in send order. The first starts at t=0.
        arrivals[route == i] = np.cumsum(times[:counts[i]])
    return Analyzer.from_arrivals(arrivals, counts)


def simulate(params, seed=1, case=0, paired=False, profiles=None):
    """Return a rounds × schedulers × metrics array. Paired order is BN, WRR."""
    policies = ("bn", "wrr") if paired else (params.scheduler,)
    settings = [replace(params, scheduler=name) for name in policies]
    n = params.numPackets
    result = np.empty((params.numRounds, len(policies), len(METRICS)))
    for r in range(params.numRounds):
        # Separate streams keep later path parameters independent of scheduler draws.
        streams = np.random.SeedSequence([seed, case, r]).spawn(params.numPaths + 2)
        network_rng = np.random.default_rng(streams[0])
        choice_rng = np.random.default_rng(streams[1])
        paths = sorted(params.getPaths(network_rng), key=lambda p: p.bandwidth())
        schedulers = [SchedulerFactory.getInstance(s, paths=paths, rng=choice_rng) for s in settings]
        routes = [scheduler.route(n) for scheduler in schedulers]
        needed = np.max([np.bincount(route, minlength=len(paths)) for route in routes], axis=0)
        # Both schedulers use the same j-th service time on a given path, even
        # when run separately with the same seed and case in two parameter files.
        services = [path.getDelay(count, np.random.default_rng(streams[i + 2]))
                    for i, (path, count) in enumerate(zip(paths, needed))]
        for j, route in enumerate(routes):
            analyzer = analyze(route, paths, services)
            shares = analyzer.counts / n
            result[r, j] = (analyzer.computeReorderingDistance(), analyzer.computeReorderEntropy(),
                            analyzer.computeAverageThroughput(),
                            0.5 * np.abs(shares - schedulers[j].probabilities).sum())
            if profiles is not None:
                for key, values in (("d", analyzer.reorderProbabilities()),
                                    ("f", analyzer.displacementProbabilities())):
                    label = f"case{case + 1}_{policies[j]}_{key}"
                    if label not in profiles:
                        profiles[label] = np.zeros_like(values)
                    profiles[label] += values / params.numRounds
    return result


def paper_rows(experiment, samples, seed):
    """Summarize trial dispersion separately from paired uncertainty."""
    from scipy.stats import t

    n = len(samples)
    critical = t.ppf(0.975, n - 1)
    for k, metric in enumerate(METRICS):
        bn, wrr = samples[:, :, k].T
        diff = wrr - bn
        half = critical * diff.std(ddof=1) / np.sqrt(n)
        yield dict(figure=experiment.figure, group=experiment.group, x=experiment.x,
                   paths=experiment.params.numPaths, rounds=n, seed=seed, metric=metric,
                   bn=bn.mean(), bn_sd=bn.std(ddof=1), wrr=wrr.mean(), wrr_sd=wrr.std(ddof=1),
                   wrr_minus_bn=diff.mean(), lo=diff.mean() - half, hi=diff.mean() + half)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--file", help="two-line simulation parameter file")
    source.add_argument("--paper", action="store_true", help="paired Figures 2–6 as CSV")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--rounds", type=int, help="override trial count (paper default 100)")
    parser.add_argument("--profiles", metavar="FILE.npz", help="save d_k and f_k estimates (slower)")
    parser.add_argument("--entropy", action="store_true", help="append entropy mean and SD in file mode")
    args = parser.parse_args(argv)
    if args.seed < 0 or (args.rounds is not None and args.rounds < (2 if args.paper else 1)):
        parser.error("Use a nonnegative seed and positive rounds (at least 2 for paired intervals)")
    profiles = {} if args.profiles else None
    if args.paper:
        writer = None
        for i, experiment in enumerate(paper_experiments(rounds=args.rounds)):
            samples = simulate(experiment.params, args.seed, i, paired=True, profiles=profiles)
            for row in paper_rows(experiment, samples, args.seed):
                if writer is None:
                    writer = csv.DictWriter(sys.stdout, fieldnames=row.keys(), lineterminator="\n")
                    writer.writeheader()
                writer.writerow(row)
    else:
        for i, params in enumerate(ParamsParser(args.file).simulations):
            if args.rounds:
                params = replace(params, numRounds=args.rounds)
            values = simulate(params, args.seed, i, profiles=profiles)[:, 0]
            means = values.mean(axis=0)
            sd = values.std(axis=0, ddof=1 if len(values) > 1 else 0)
            row = [params.numPaths, means[0], sd[0], means[2]]
            if args.entropy:
                row.extend([means[1], sd[1]])
            print(*row)
    if profiles is not None:
        np.savez_compressed(args.profiles, **profiles)


if __name__ == "__main__":
    main()
