"""Per-path parameters are sampled once per stream. Service times are IID."""

import math
import numpy as np


def _interval(args, rng):
    low, high = args
    if not (math.isfinite(low) and math.isfinite(high) and 0 <= low <= high):
        raise ValueError(f"Invalid parameter interval {args}")
    return rng.uniform(low, high)


class GenericDelay:
    def generate(self, size=None, rng=None):
        raise NotImplementedError

    def mean(self):
        raise NotImplementedError


class ExponentialDelay(GenericDelay):
    def __init__(self, args, rng=np.random):
        self.lambda_ = _interval(args, rng)
        if args[0] <= 0:
            raise ValueError("Exponential rates must be positive")
        self.scale = 1.0 / self.lambda_

    def generate(self, size=None, rng=np.random):
        return rng.exponential(self.scale, size=size)

    def mean(self):
        return self.scale


class UniformDelay(GenericDelay):
    def __init__(self, args, rng=np.random):
        self.a = _interval(args[:2], rng)
        self.b = _interval(args[2:], rng)
        if self.a > self.b or self.b <= 0:
            raise ValueError("Uniform delays require 0 <= a <= b and b > 0")

    def generate(self, size=None, rng=np.random):
        return rng.uniform(self.a, self.b, size=size)

    def mean(self):
        return (self.a + self.b) / 2


class ParetoDelay(GenericDelay):
    def __init__(self, args, rng=np.random):
        self.a = _interval(args[:2], rng)
        self.m = _interval(args[2:], rng)
        if args[0] <= 0 or args[2] <= 0:
            raise ValueError("Pareto shape and minimum must be positive")

    def generate(self, size=None, rng=np.random):
        # NumPy's pareto variate has lower endpoint zero. Type I starts at m.
        return (rng.pareto(self.a, size=size) + 1) * self.m

    def mean(self):
        if self.a <= 1:
            return math.inf
        return self.a * self.m / (self.a - 1)


class DelayFactory:
    @staticmethod
    def get(distribution, args, rng=np.random):
        types = {"exponential": ExponentialDelay, "pareto": ParetoDelay, "uniform": UniformDelay}
        if distribution not in types:
            raise ValueError(f"Unsupported delay distribution {distribution!r}")
        return types[distribution](args, rng)
