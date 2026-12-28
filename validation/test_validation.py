"""Cross-check the simulator with direct enumeration and the independent reconstruction."""

from collections import Counter
from itertools import permutations
from pathlib import Path
import math
import subprocess
import sys
import tempfile
import unittest

import numpy as np

from reproduce import assignments, distances, local_cases, measure, paper_cases, paths, simulate
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.delays import ExponentialDelay, ParetoDelay
from src.experiments import paper_experiments
from src.scheduler import SchedulerFactory
from src.simulator import analyze, simulate as run_simulator
from src.utils import Analyzer, Packet, ParamsParser, SimulationParams


class Checks(unittest.TestCase):
    def test_distances_exhaustive(self):
        for n in range(1, 8):
            for order in permutations(range(n)):
                expected = [max((j - i for j in range(i+1, n) if order[j] < x),
                                default=0) for i, x in enumerate(order)]
                actual = distances(np.array(order))
                self.assertEqual(actual[list(order)].tolist(), expected)
                analyzer = Analyzer([Packet(s, i+1, 0) for i, s in enumerate(order)])
                self.assertEqual(analyzer.computeReorderingDistance(), sum(expected)/n)

    def test_fcfs_and_metrics(self):
        rng = np.random.default_rng(7)
        for n in (2, 5, 19, 55):
            for route in assignments(np.array([1., 3., 4.2]), n, rng):
                times = rng.exponential(size=(3, n))
                last = [0., 0., 0.]
                counts = [0, 0, 0]
                arrivals = []
                for i in route:
                    last[i] += times[i, counts[i]]
                    counts[i] += 1
                    arrivals.append(last[i])
                order = sorted(range(n), key=arrivals.__getitem__)
                hist = Counter(j - x for j, x in enumerate(order))
                h = -sum((c/n)*math.log(c/n) for c in hist.values())
                d = sum(max([0] + [j-i for j in range(i+1, n) if order[j] < x])
                        for i, x in enumerate(order)) / n
                p = np.array([1, 3, 4.2])/8.2
                actual = measure(route, times.cumsum(axis=1), p)
                np.testing.assert_allclose(actual[:3], (d, h, n*1500/max(last)))
                analyzer = analyze(route, range(len(p)), times)
                np.testing.assert_array_equal(analyzer.arrivals, arrivals)
                self.assertEqual(analyzer.getSequence(), order)
                self.assertAlmostEqual(analyzer.computeReorderingDistance(), d)
                self.assertAlmostEqual(analyzer.computeReorderEntropy(), h)
                self.assertAlmostEqual(analyzer.computeAverageThroughput(), n*1500/max(last))
                np.testing.assert_array_equal(analyzer.counts, counts)

    def test_fixed_and_fractional_weights(self):
        rng = np.random.default_rng(6)
        for route in assignments(np.ones(3), 20, rng)[1:]:
            np.testing.assert_array_equal(route, np.arange(20) % 3)
        bn, floor, scaled, carry = assignments(np.array([1., 2.5]), 70_000, rng)
        np.testing.assert_array_equal(floor[:9], [0, 1, 1]*3)
        np.testing.assert_array_equal(scaled[:35], [0]*10 + [1]*25)
        np.testing.assert_array_equal(np.bincount(carry), [20_000, 50_000])
        self.assertAlmostEqual(bn.mean(), 5/7, delta=0.01)

    def test_input_grid(self):
        cases = list(paper_cases())
        self.assertEqual(len(cases), 128)
        self.assertEqual(len(list(local_cases())), 58)
        rng = np.random.default_rng(4)
        for fig, family, x, specs in cases:
            params = paths(rng, fig, family, specs)
            self.assertEqual(len(params), 2 if fig == "6" else x)
            self.assertGreater(params[0][0], 0)
            self.assertLess(params[-1][0] / params[0][0], 100)
            if fig == "6":
                self.assertEqual(sum(shape is None for _, shape, _ in params), 1)

    def test_delay_laws(self):
        # Check a robust quantile as well as the analytic means.
        np.random.seed(123)
        exp = ExponentialDelay([0.3, 0.3])
        pareto = ParetoDelay([2., 2., 10., 10.])
        self.assertAlmostEqual(exp.mean(), 1/0.3)
        self.assertEqual(pareto.mean(), 20)
        for dist, median in [(exp, math.log(2)/0.3), (pareto, 10*math.sqrt(2))]:
            samples = np.array([dist.generate() for _ in range(20000)])
            self.assertAlmostEqual(np.median(samples)/median, 1, delta=0.03)

    def test_reproducible(self):
        case = list(paper_cases())[75]
        np.testing.assert_array_equal(simulate(case, 75, 2), simulate(case, 75, 2))

    def test_file_cli(self):
        config = ("3 4 73\nexponential wrr 0.3 0.4\n"
                  "4 3 55\npareto bn 2 3 10 20\n"
                  "2 2 100\nexponential bn 1 2 0.3 0.5 2paths\n")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "small.txt")
            path.write_text(config)
            log = subprocess.check_output([sys.executable, "-B", ROOT / "src/simulator.py",
                                           "--file", path], text=True)
            rows = [list(map(float, line.split())) for line in log.splitlines()]
            self.assertEqual(np.shape(rows), (3, 4))
            for index, params in enumerate(ParamsParser(path).simulations):
                measurements = run_simulator(params, case=index)[:, 0]
                np.testing.assert_allclose(rows[index], [
                    params.numPaths, measurements[:, 0].mean(),
                    measurements[:, 0].std(ddof=1), measurements[:, 2].mean()])

    def test_quantized_visits(self):
        for rates, batches in [((0.3, 0.3, 0.3), [1, 1, 1]), ((2, 5), [1, 2]),
                               ((0.3, 0.1), [3, 1]), ((0.3, 0.4), [1, 1])]:
            specs = tuple(("exponential", (x, x)) for x in rates)
            params = SimulationParams(numPaths=len(rates), pathSpecs=specs)
            scheduler = SchedulerFactory.getInstance(params)
            np.testing.assert_array_equal(scheduler.batches, batches)
            expected = np.repeat(np.arange(len(rates)), batches)
            self.assertEqual(scheduler.batchSize, len(expected))
            self.assertEqual(scheduler.getNextPath().pathIndex(), expected[0])
            np.testing.assert_array_equal(scheduler.route(len(expected)*2-1),
                                          np.tile(expected, 2)[1:])

    def test_tables_and_scheduling_against_independent_code(self):
        cases = list(paper_cases())
        experiments = list(paper_experiments())
        self.assertEqual(len(experiments), len(cases))
        for i, (exp, (fig, family, x, specs)) in enumerate(zip(experiments, cases)):
            self.assertEqual((exp.figure, exp.group, exp.x), (int(fig), family, x))
            self.assertEqual((exp.params.numPackets, exp.params.numRounds), (10_000, 100))
            network = sorted(exp.params.getPaths(np.random.default_rng(i)), key=lambda p: p.bandwidth())
            independent = paths(np.random.default_rng(i), fig, family, specs)
            for path, (rate, shape, minimum) in zip(network, independent):
                self.assertAlmostEqual(path.bandwidth(), rate)
                self.assertEqual(getattr(path.delay, "a", None), shape)
                self.assertEqual(getattr(path.delay, "m", None), minimum)
            rates = np.array([r for r, _, _ in independent])
            routes = assignments(rates, 511, np.random.default_rng(i))
            for j, name in enumerate(("bn", "wrr")):
                scheduler = SchedulerFactory.getInstance(SimulationParams(scheduler=name),
                    paths=network, rng=np.random.default_rng(i))
                np.testing.assert_array_equal(scheduler.route(511), routes[j])

    def test_paired_and_separate_runs_agree(self):
        from dataclasses import replace
        params = list(paper_experiments(4, 127))[-1].params
        paired = run_simulator(params, seed=412, paired=True)
        for j, name in enumerate(("bn", "wrr")):
            single = run_simulator(replace(params, scheduler=name), seed=412)
            np.testing.assert_array_equal(single[:, 0], paired[:, j])
        first = run_simulator(replace(params, numRounds=1), seed=412, paired=True)
        np.testing.assert_array_equal(paired[:1], first)
        self.assertFalse(np.array_equal(paired[0], paired[1]))

    def test_profiles_and_ties(self):
        analyzer = Analyzer([Packet(0, 3, 0), Packet(2, 1, 1), Packet(1, 1, 2)])
        self.assertEqual(analyzer.getSequence(), [1, 2, 0])
        np.testing.assert_allclose(analyzer.reorderProbabilities(), [0.5, 1.0])
        np.testing.assert_allclose(analyzer.displacementProbabilities(), [0, 2/3, 0, 0, 1/3])
        profiles = {}
        run_simulator(SimulationParams(numRounds=3, numPackets=12), paired=True, profiles=profiles)
        for scheduler in ("bn", "wrr"):
            self.assertAlmostEqual(profiles[f"case1_{scheduler}_f"].sum(), 1)
            self.assertEqual(len(profiles[f"case1_{scheduler}_d"]), 11)

    def test_one_path_and_nonfinite_mean(self):
        params = SimulationParams(3, 20, 1, distribution="uniform", distributionParams=(2, 2, 2, 2))
        np.testing.assert_array_equal(run_simulator(params, paired=True),
                                      np.tile([0, 0, 750, 0], (3, 2, 1)))
        with self.assertRaises(ValueError):
            run_simulator(SimulationParams(1, 10, 2, distribution="pareto",
                                           distributionParams=(1, 1, 1, 1)))

    def test_paper_summary_uses_one_observation_per_stream(self):
        from src.simulator import paper_rows
        case = next(paper_experiments(3, 6))
        values = np.zeros((3, 2, 4))
        values[:, 0, 0] = [1, 2, 3]
        values[:, 1, 0] = [2, 3, 4]
        row = next(paper_rows(case, values, seed=1))
        self.assertEqual(row["bn"], 2)
        self.assertEqual(row["wrr"], 3)
        self.assertEqual(row["bn_sd"], 1)
        self.assertEqual(row["lo"], 1)
        self.assertEqual(row["hi"], 1)


if __name__ == "__main__":
    unittest.main()
