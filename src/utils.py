"""Packet metrics, per-stream path definitions and the two-line input format."""

from dataclasses import dataclass

import numpy as np

if __package__:
    from .delays import DelayFactory
else:
    from delays import DelayFactory


@dataclass
class Packet:
    sequence: int
    arrivalTimestamp: float
    pathIndex: int


class Analyzer:
    def __init__(self, packets):
        """Compatibility interface for Packet objects, including shuffled input."""
        self.packets = sorted(packets, key=lambda p: (p.arrivalTimestamp, p.sequence))
        self.sequence = np.array([p.sequence for p in self.packets], dtype=int)
        if not len(self.sequence) or not np.array_equal(np.sort(self.sequence), np.arange(len(packets))):
            raise ValueError("Expected a permutation of the packet indices 0 through N-1")
        self.completion = self.packets[-1].arrivalTimestamp
        self.arrivals = np.empty(len(self.sequence))
        self.arrivals[self.sequence] = [p.arrivalTimestamp for p in self.packets]
        self.counts = np.bincount([p.pathIndex for p in packets])

    @classmethod
    def from_arrivals(cls, arrivals, counts):
        """Fast path for timestamps indexed by send order. Break ties by send order."""
        obj = cls.__new__(cls)
        obj.arrivals = arrivals
        obj.sequence = np.argsort(arrivals, kind="stable")
        obj.completion = arrivals[obj.sequence[-1]]
        obj.counts = counts
        return obj

    def computeReorderingDistance(self):
        # For sent packet s, the rightmost earlier packet arrived at the latest
        # position among 0..s-1. Including s gives zero if none arrived later.
        positions = np.empty_like(self.sequence)
        positions[self.sequence] = np.arange(len(self.sequence))
        return float(np.mean(np.maximum.accumulate(positions) - positions))

    def displacementProbabilities(self):
        """Equation 3. Index k + N - 1 represents signed displacement k."""
        n = len(self.sequence)
        displacement = np.arange(n) - self.sequence
        return np.bincount(displacement + n - 1, minlength=2*n - 1) / n

    def computeReorderEntropy(self):
        f = self.displacementProbabilities()
        f = f[f > 0]
        return float(-np.sum(f * np.log(f)))

    def reorderProbabilities(self):
        """Equation 2. Index k-1 represents separation k, with N-k eligible pairs."""
        x = self.sequence
        return np.array([np.count_nonzero(x[:-k] > x[k:]) / (len(x) - k)
                         for k in range(1, len(x))])

    def computeAverageThroughput(self):
        if self.completion <= 0:
            raise ValueError("Throughput requires a positive stream duration")
        return 1500.0 * len(self.sequence) / self.completion

    def computeAvgNumberOfPacketsPerPath(self):
        return float(self.counts.mean())

    def computeStdNumberOfPacketsPerPath(self):
        return float(self.counts.std())

    def getSequence(self):
        return self.sequence.tolist()


class Path:
    def __init__(self, index, distribution, args, rng=np.random):
        self.index = index
        self.distribution = distribution
        self.delay = DelayFactory.get(distribution, args, rng)
        self.lastTimestamp = 0

    def pathIndex(self):
        return self.index

    def bandwidth(self):
        return 1.0 / self.delay.mean()

    def delayMean(self):
        return self.delay.mean()

    def getDelay(self, size=None, rng=np.random):
        return self.delay.generate(size, rng)

    def getLastTimestamp(self):
        return self.lastTimestamp

    def setLastTimestamp(self, ts):
        self.lastTimestamp = ts


@dataclass
class SimulationParams:
    numRounds: int = 1000
    numPackets: int = 1000
    numPaths: int = 2
    scheduler: str = "wrr"
    distribution: str = "exponential"
    twoPaths: bool = False
    distributionParams: tuple = (0.3, 0.3)
    # For the paper's two mixed families or slow/fast classes, each entry
    # contains a distribution name and its parameter ranges.
    pathSpecs: tuple = ()
    slowProbability: float | None = None

    def __post_init__(self):
        if min(self.numPaths, self.numRounds, self.numPackets) < 1:
            raise ValueError("Paths, rounds and packet counts must be positive")
        if self.scheduler not in ("bn", "wrr"):
            raise ValueError(f"Unknown scheduler {self.scheduler!r}")
        if self.slowProbability is not None:
            if not 0 <= self.slowProbability <= 1 or len(self.pathSpecs) != 2:
                raise ValueError("Specify slow and fast path types and a probability in [0, 1]")
        elif self.pathSpecs and len(self.pathSpecs) != self.numPaths:
            raise ValueError("Expected one specification for each path")
        if not self.pathSpecs:
            size = {"exponential": 2, "pareto": 4, "uniform": 4}.get(self.distribution)
            if not size or len(self.distributionParams) != size * (2 if self.twoPaths else 1):
                raise ValueError(f"Invalid {self.distribution!r} distribution parameters")

    def getNumPackets(self):
        return self.numPackets

    def getNumRounds(self):
        return self.numRounds

    def getNumPaths(self):
        return self.numPaths

    def getDistribution(self):
        return self.distributionParams

    def getSchedulerType(self):
        return self.scheduler

    def getPaths(self, rng=np.random):
        """A new independent network for each round. No persistent path clocks."""
        paths = []
        for i in range(self.numPaths):
            if self.slowProbability is not None:
                family, args = self.pathSpecs[int(rng.random() >= self.slowProbability)]
            elif self.pathSpecs:
                family, args = self.pathSpecs[i]
            else:
                family, args = self.distribution, self.distributionParams
                if self.twoPaths:
                    half = len(args) // 2
                    args = args[half:] if i % 2 else args[:half]
            paths.append(Path(i, family, args, rng))
        return paths


class ParamsParser:
    def __init__(self, file):
        self.simulations = []
        with open(file) as fd:
            lines = [line.split() for line in fd if line.strip()]
        if not lines or len(lines) % 2:
            raise ValueError("Expected pairs of counts and distribution lines")
        for counts, config in zip(lines[::2], lines[1::2]):
            paths, rounds, packets = map(int, counts)
            distribution, scheduler, *args = config
            two_paths = args[-1:] == ["2paths"]
            if two_paths:
                args.pop()
            self.simulations.append(SimulationParams(
                rounds, packets, paths, scheduler, distribution, two_paths, tuple(map(float, args))))

    def getNumberOfSimulations(self):
        return len(self.simulations)

    def getSimulationParams(self, index):
        return self.simulations[index]
