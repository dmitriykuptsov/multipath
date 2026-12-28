"""Rate-proportional Bernoulli and quantized, fixed-batch weighted round robin."""

import numpy as np


class GenericScheduler:
    def __init__(self, simulationParameters, *, paths=None, rng=np.random):
        self.params = simulationParameters
        self.paths = simulationParameters.getPaths() if paths is None else paths
        self.rng = rng
        self.rates = np.array([p.bandwidth() for p in self.paths], dtype=float)
        if not self.rates.size or not np.all(np.isfinite(self.rates) & (self.rates > 0)):
            raise ValueError("Scheduling requires positive rates and finite mean delays")
        self.totalBandwidth = self.rates.sum()
        self.probabilities = self.rates / self.totalBandwidth

    def getNextPath(self):
        return self.paths[self.route(1)[0]]


class WeightedRoundRobinScheduler(GenericScheduler):
    def __init__(self, simulationParameters, **kwargs):
        super().__init__(simulationParameters, **kwargs)
        # C = 1/min(p). Quantize each visit once, then repeat the same cycle.
        # Avoid flooring e.g. 0.3 / 0.1 to 2 due to representation error.
        ratios = self.rates / self.rates.min()
        nearest = np.rint(ratios)
        ratios = np.where(np.abs(ratios - nearest) <= 4 * np.spacing(ratios), nearest, ratios)
        self.batches = np.floor(ratios).astype(np.int64)
        self.cumulativeBatch = self.batches.cumsum()
        self.batchSize = int(self.cumulativeBatch[-1])
        self.counter = 0

    def route(self, count):
        """Indices in self.paths for the next count packets, including partial cycles."""
        offsets = (self.counter + np.arange(count)) % self.batchSize
        self.counter = (self.counter + count) % self.batchSize
        return np.searchsorted(self.cumulativeBatch, offsets, side="right")


class BernoulliScheduler(GenericScheduler):
    def __init__(self, simulationParameters, **kwargs):
        super().__init__(simulationParameters, **kwargs)
        self.cumulativeProbs = self.probabilities.cumsum()
        self.cumulativeProbs[-1] = 1.0

    def route(self, count):
        return np.searchsorted(self.cumulativeProbs, self.rng.random(count), side="right")


class SchedulerFactory:
    @staticmethod
    def getInstance(params, *, paths=None, rng=np.random):
        types = {"wrr": WeightedRoundRobinScheduler, "bn": BernoulliScheduler}
        name = params.getSchedulerType()
        if name not in types:
            raise ValueError(f"Unknown scheduler {name!r}")
        return types[name](params, paths=paths, rng=rng)
