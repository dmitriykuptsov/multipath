"""Expand the CAMADA parameters into the cases plotted in Figures 2–6."""

from dataclasses import dataclass
import json
from pathlib import Path

if __package__:
    from .utils import SimulationParams
else:
    from utils import SimulationParams


PAPER_INPUT = Path(__file__).resolve().parents[1] / "input" / "camada.json"


@dataclass
class Experiment:
    figure: int
    group: str
    x: int
    params: SimulationParams


def paper_experiments(rounds=None, packets=None):
    config = json.loads(PAPER_INPUT.read_text())
    if rounds is None:
        rounds = config["rounds"]
    if packets is None:
        packets = config["packets"]

    table = config["table_i"]
    for figure in range(2, 6):
        for name in ("exponential", "pareto"):
            ranges = table[name]
            for m in table["path_counts"]:
                if figure <= 3:
                    pattern = "identical" if figure == 2 else "similar"
                    params = SimulationParams(rounds, packets, m, distribution=name,
                                              distributionParams=tuple(ranges[pattern]))
                else:
                    specs = tuple((name, tuple(ranges[k])) for k in ("slow", "fast"))
                    params = SimulationParams(rounds, packets, m, distribution=name,
                                              pathSpecs=specs,
                                              slowProbability=table["slow_probability"][str(figure)])
                yield Experiment(figure, "exp" if name == "exponential" else name, m, params)

    table = config["table_ii"]
    for group, intervals in (("exp", table["varied_rates"]), ("pareto", table["varied_shapes"])):
        for case, interval in enumerate(intervals, 1):
            rate = interval if group == "exp" else table["fixed_rate"]
            shape = interval if group == "pareto" else table["fixed_shape"]
            specs = (("exponential", tuple(rate)), ("pareto", (*shape, *table["pareto_minimum"])))
            yield Experiment(6, group, case, SimulationParams(rounds, packets, 2, pathSpecs=specs))
