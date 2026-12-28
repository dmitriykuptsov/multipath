# Corrected simulator versus the CAMADA paper

**The simulator reproduces the main rankings for identical paths, similar paths and the mixed two-path distance experiment. The broad claim that BN wins at every slow/fast setting does not hold.** The strongest disagreement occurs with many Pareto paths.

[Original and simulated curves](comparison.pdf) · [All comparisons](comparison.csv) · [100 trials](100.csv) · [500 trials](500.csv) · [Run instructions](../../README.md)

The target is Korzun, Kuptsov and Gurtov, *A Simulation Study of Stochastic Compensation for Packet Reordering in Multipath Data Streaming*, [CAMADA paper](../../CAMADA/packet_reordering.pdf). The paper describes a custom C++ program. Its source and seeds were unavailable. The comparison uses the published specification, Algorithm 1 and the [values read from the original vector plots](../../validation/published.csv). Those values are approximate.

## Implementation comparison

| Paper specification | Corrected Python simulator | Verification or remaining choice |
|---|---|---|
| Section II, Eq. 1. Normalize inverse mean service times. | [BN](../../src/scheduler.py) independently draws each path with probability proportional to its rate. | For identical network draws the routes agree with the independent implementation in all 128 tested cases. |
| Section II. WRR sends a fixed batch proportional to each normalized rate pᵢ. Section IV-A specifies one packet per identical path. | [WRR](../../src/scheduler.py) visits paths in ascending rate order. It sets C = 1/min(p) and sends floor(C pᵢ) consecutive packets on every visit. No fractional credit passes to the next cycle. | Quantization is an assumption. The PDF omits C and the integer rule. The draft in `problem.tex` suggests normalization by the slowest path. The 5-to-2 example in `analysis.tex` supports rounding down to 2 and 1. |
| Section III. Exponential and power-law service times. | [Delays](../../src/delays.py) use mean 1/λ and Type I Pareto with minimum m, shape a and mean am/(a−1). | The table uses Pareto shape a, one less than the power-law exponent. Sampling uses the specified ranges directly. |
| Table I, Figures 2–5. M = 2,…,15. | [Experiment grid](../../input/camada.json) covers both delay families, identical and similar parameters, and independent slow-path probabilities 0.75 and 0.25. | Each path's type and parameters are sampled once per stream. All-slow and all-fast draws are possible. |
| Table II, Figure 6. One exponential path and one Pareto path. | Vary one of eight rate or shape intervals while leaving the other interval fixed. Draw Pareto minima uniformly from 2 to 3. | The two sweeps have 16 settings. The repository's older `2paths` files use one common distribution family. |
| Algorithm 1. Initialize time to zero, accumulate service on the selected path, sort by arrival time. | [Queue calculation](../../src/simulator.py) uses a cumulative sum for each independent path and a stable sort by arrival. | A packet-by-packet reference test checks the same arrivals, order and metrics. Simultaneous arrivals retain send order. |
| Section II, Eqs. 2–3. Estimate dₖ and fₖ, mean maximum reorder distance and entropy. | [Analyzer](../../src/utils.py) counts all positions, computes signed displacement entropy in nats and supports full dₖ and fₖ via `--profiles`. | Figures 2–6 use distance and entropy. Full probability arrays were tested separately. Distance was checked on all permutations up to seven packets. |
| Section III. 100 samples per experiment, N = 10,000. | Seed 1 uses 100 paired trials per setting. Seed 2 repeats the grid with 500. | The paper leaves random seeds, pairing and redraw frequency open. Both policies use the same network and service draws per trial. Error bars show sample SD. Paired intervals are an added diagnostic. |

## Results

The counts below compare means. The last two columns count how often the lower mean belonged to the same scheduler as in the original plots, using the paper-sized run.

| Experiment | Settings | BN lower distance, 100 / 500 trials | BN lower entropy, 100 / 500 trials | Distance agreement | Entropy agreement |
|---|---:|---:|---:|---:|---:|
| Fig. 2, identical | 28 | 0 / 0 | 0 / 0 | 28 | 28 |
| Fig. 3, similar | 28 | 28 / 28 | 28 / 28 | 28 | 28 |
| Fig. 4, slow probability 75% | 28 | 20 / 20 | 28 / 28 | 20 | 28 |
| Fig. 5, slow probability 25% | 28 | 20 / 20 | 23 / 22 | 20 | 23 |
| Fig. 6, mixed pair | 16 | 16 / 16 | 11 / 11 | 15 | 15 |
| **Total** | **128** | **84 / 84** | **90 / 89** | **111** | **122** |

The 500-trial run agreed with the paper in 111 distance and 121 entropy rankings. It agreed with the [independent Python reconstruction](../../validation/repeat.csv) in all 128 settings for both measures. At 100 trials the two implementations agreed on 128 distance and 127 entropy rankings. The remaining entropy comparison at ten paths in Figure 5 was close to zero. These are directional comparisons. They do not imply equal numeric results.

- **Identical paths.** WRR reduced both measures for every path count and family. Distance grew approximately linearly. The four fits of distance against path count had R² between 0.983 and 0.989 in the 100-trial run.
- **Similar paths.** The published ten-path Pareto means were about 454 packets for BN and 1,128 for WRR. The corrected simulator gave 464 and 1,135 at 100 trials, then 453 and 1,142 at 500. The entropy gap shrank as M increased for both families.
- **Slow and fast paths.** BN reduced distance in all 28 exponential cases. In both Pareto groups the 500-trial intervals favored BN at 2–6 paths and WRR at 9–15. The intervals included zero at 7–8 paths. BN had lower distance SD in 46 of the 56 slow/fast settings at 500 trials. The claim of lower variability throughout also needs qualification.
- **Mixed pair.** BN lowered distance in all 16 settings. In the first exponential interval the original plotted means nearly coincide, with WRR slightly lower. The rerun favored BN. The broad WRR distance peak returned for rate intervals 0.1–0.2 and 0.3–0.5. Entropy favored WRR in five settings, so the ranking depends on the metric.

**A counterexample to the slow/fast claim** occurs at 15 Pareto paths and 75% slow probability. The paper shows about 736 packets for BN and 826 for WRR. The corrected simulator gave 1,084 and 843 at 100 trials and 1,084 and 814 at 500. The latter paired 95% interval puts BN 239–301 packets above WRR. This difference includes a substantial shift in the BN curve, which WRR rounding alone cannot explain. The cause remains unresolved.

## Scientific interpretation

The results support the claim that BN **can** reduce reordering relative to the specified quantized WRR baseline. They do not isolate stochastic compensation as the mechanism. Quantization also changes traffic shares. For rates 0.30 and 0.40, the intended shares are 43% and 57%, while the fixed integer batches split traffic equally. [The earlier controls](../../validation/README.md) varied allocation precision and shuffled assignments at fixed counts. The simulator here uses fixed quantized batches throughout.

For distance, the 500-trial paired 95% intervals favored BN in 82 settings and WRR in 42. Four included zero. These are pointwise Student t intervals with no multiple-comparison correction. Throughput and traffic share error are additional diagnostics outside the published figures. Neither is evidence of a general throughput improvement.
