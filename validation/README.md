# Independent reconstruction and historical audit

See the [corrected simulator comparison](../output/camada/README.md) for the current results. The audit below describes revision `ca420f2` before the simulator fixes.

**The paper's result depends on how WRR converts rates into packet counts.** Bernoulli scheduling (BN) reduced reordering in several experiments against weighted round robin (WRR) with small integer batches. The runs give little support to the explanation that randomizing packet order itself compensates for random delays.

[Compare the original curves with the rerun](comparison.pdf) · [100 paired trials](paper.csv) · [500-trial repeat](repeat.csv) · [Local results](local.csv) · [Saved output audit](replay.csv)

## CAMADA reproduction

The target is Korzun, Kuptsov and Gurtov, *A Simulation Study of Stochastic Compensation for Packet Reordering in Multipath Data Streaming*, [CAMADA paper](../CAMADA/packet_reordering.pdf), Tables I–II, Algorithm 1 and Figures 2–6. The [published values](published.csv) are estimates extracted from the 20 original R plot PDFs referenced in the accompanying `experiment.tex`. They are plotted means and error bars, with limited precision. The original C++ simulator, trial records and seeds were unavailable in the supplied materials.

I simulated all 128 settings with 100 independent streams of 10,000 packets each, then repeated them with another seed and 500 streams per setting. Each comparison uses the same path parameters and per-path service times. Both runs gave the same ranking in each setting for mean distance and entropy with the reconstructed WRR rule. Comparing those rankings with the plotted means gives agreement in **111/128 distance comparisons and 121/128 entropy comparisons**. These counts describe direction only. Small differences can fall within sampling error.

| Paper experiment | Settings | BN lower mean distance | BN lower mean entropy | What reproduced |
|---|---:|---:|---:|---|
| Fig. 2, identical | 28 | 0 | 0 | WRR wins throughout. Distance grows roughly linearly with path count. |
| Fig. 3, similar | 28 | 28 | 28 | BN wins throughout with rounded-down weights. Its distance advantage is larger for Pareto paths. |
| Fig. 4, 75% probability of a slow path | 28 | 20 | 28 | BN wins on exponential paths. With Pareto delays the distance ranking reverses at eight paths. |
| Fig. 5, 25% probability of a slow path | 28 | 20 | 22 | The Pareto distance ranking again reverses at eight paths. The entropy ranking reverses at ten. |
| Fig. 6, one exponential and one Pareto path | 16 | 16 | 11 | The WRR distance peak returns when varying the exponential rate. The two measures sometimes favor different schedulers. |

**Figures 4 and 5 need qualification.** For 15 paths with 75% slow probability and Pareto delays, the published BN and WRR distances were about 736 and 826 packets. The 100-trial rerun gave 1,037 and 810. The 500-trial repeat gave 1,086 and 809, with a paired 95% interval of 242 to 313 packets for BN minus WRR. This discrepancy involves BN itself, so WRR rounding alone cannot explain it. The exact source of the discrepancy is unresolved. The 100-trial run also put BN's distance standard deviation below WRR's in 42 of the 56 slow/fast settings. The claim of consistently lower variability did not hold.

For Figure 6 the first exponential interval produced a near tie in the published plot. The 100-trial interval for WRR minus BN included zero (−4.6 to 66.4 packets). The 500-trial interval favored BN (31.8 to 58.2). For Figure 2 the four linear fits of mean distance against path count had R² from 0.979 to 0.990. Both schedulers had greater average distance variability under Pareto delays.

Two mathematical details in the paper merit correction. In Section III, the expression labeled as the finite Pareto variance is the second moment. Subtracting the squared mean gives variance `a m² / ((a−1)² (a−2))` for Pareto shape a > 2 and minimum m. This gives SD 21.3 for the identical paths, consistent with Table I. In Section II, displacement has 2N−1 possible values. A single stream of N packets has at most N observed values, so its empirical entropy cannot exceed ln N, about 9.21 nats for 10,000 packets. Neither correction changes the simulation draws.

## Why the scheduler comparison changes

The paper specifies fixed batches of size `C p_i` and one packet per path when rates agree. It omits the general value of C and the rule for fractional packets. An unpublished draft in `CAMADA/problem.tex` uses rates relative to the slowest path. The 5-to-2 example in `CAMADA/analysis.tex` assigns weights 2 and 1. I therefore used **floor(rate / minimum rate)** as the primary reconstruction. This is an inference about the experiment. The PDF alone does not uniquely specify the historical algorithm.

For example, two paths of rates 0.30 and 0.40 should get about 43% and 57% of packets. Rounding the relative weights down gives one packet to each, splitting the load 50/50. The slower path falls behind. BN approximates the intended shares over a long stream.

| Policy in the 100-trial run | How batches are assigned | Settings where BN had lower mean distance |
|---|---|---:|
| `floor` | Round each rate ratio down to a whole packet. | 84/128 |
| `scaled` | Round ten times each ratio to the nearest integer. Keep one packet per path for equal rates. | 24/128 |
| `carry` | Keep each fractional remainder for the next pass. After k passes the total on path i is floor(k × rate ratio). | 0/128 |

Scaling also changes burst length. Carrying the remainder is a separate deterministic control with variable batches. In the repeat, all 128 paired intervals favored this control over BN for distance and entropy. These controls test sensitivity to implementation choices. They do not establish that a single scheduler wins in every network.

**An example from Figure 3** uses ten exponential paths. Mean distance was 422 packets for BN and 664 for rounded-down WRR. It fell to 356 with scaled weights and 302 with fractional carry. The mean traffic share error was 1.17%, 3.29%, 0.93% and 0.02% respectively. The paired 95% interval for the rounded-down WRR excess over BN was 206 to 278 packets.

A further control randomly permuted each rounded-down WRR assignment sequence while preserving all per-path counts and service times. Shuffling increased mean distance in 123/128 settings. The paired 95% interval was entirely positive in 98 cases and entirely negative in none. This isolates order at fixed counts. Ordinary BN also changes the counts. The evidence is consistent with an advantage from better allocation when integer weights are coarse.

## Historical repository audit at `ca420f2`

The repository report's sentence favoring WRR on “similar” paths conflates two cases. With one packet per visit WRR won all 14 identical exponential cases in the local rerun. With rates in 0.3–0.4, BN won all 14 distance comparisons against rounded-down WRR. WRR with fractional carry won all 14 against BN. The two slow/fast experiments and the mixed-family experiment require the paper reconstruction.

The [replay](replay.csv) covers the 116 rows in the ten saved numeric tables and six additional cases in `test_params.txt`. Only **15 of 116** match the archived simulator with the audited inputs, including every row of `bn_similar.csv` and the first row of `wrr_similar.csv`. Exact matches still inherit the model defects.

- WRR (`scheduler.py`, lines 23–34) computes total bandwidth divided by path bandwidth. In the first two-path exponential case, the faster path has rate 1.417 versus 0.0172. It receives **1 of 84 packets** instead of about 83. Mixing rounded-up boundaries with a rounded-down cycle length also gives the last path zero packets in the 12-path similar exponential case. Equal rates should give one packet per visit.
- Round state (`utils.py`, lines 134–147) persists on cached paths. The simulation loop (`simulator.py`, lines 24–40) resets the scheduler and sequence numbers while retaining old completion times. Then it inserts a zero for every measurement, halving the mean distance and corrupting its standard deviation. One global seed also fails to pair later path draws because BN consumes additional random numbers.
- Distance (`utils.py`, lines 23–33) skips the penultimate arrival. Arrival order `[1, 0]` gives zero instead of 0.5. This affects 436 of 872 permutations of lengths 2–6 but changes a 10,000-packet distance by at most 0.0001. The timestamp sort works for distinct arrivals. Both loops take quadratic time.
- Delay generation (`delays.py`, lines 18–53) has the correct exponential and Type I Pareto transforms and means for these inputs. Pareto produces one-element arrays. The audited Pareto “similar” files actually specify identical paths with shape 2 and minimum 10. Their variance is infinite. The paper uses shape 2.3 for identical Pareto paths and ranges 2–3 and 10–20 for similar paths.
- The repository uses 20 rounds, has no slow/fast class draws and uses the **same distribution family on both paths** in its two-path inputs. It never computes reorder entropy. Its [plot script](../scripts/plot_reordering.R#L7-L19) clips error bars to the range of the means and labels the eight fixed-two-path cases as path counts. The two-path debug lines also prevent direct use of simulator stdout as a numeric table.
- [The macOS script](../scripts/run_analysis_mac_os.sh) replots existing tables without running the simulator. [The throughput plot](../scripts/plot_throughput.R#L7-L11) requires a fourth column, which only the two similar exponential tables supply.
- Throughput (`utils.py`, lines 35–38) includes all N packets over the interval from the first arrival to the last. The independent runs measure from time zero to the last completion. Throughput is an extra claim in the repository report, outside the CAMADA metrics. With similar exponential paths in [the 20-round local rerun](local.csv), BN had higher mean throughput than rounded-down WRR for all 14 path counts, and lower mean throughput than fractional carry for all 14. With counts and service times held fixed, shuffling never changes completion time in this model. A general BN throughput gain is unsupported.

### Why the saved results differ

The `variant` columns in [replay.csv](replay.csv) check specific historical differences. Restoring the pre-`ca420f2` WRR rounding rule in memory recovers all 14 similar exponential WRR rows. Restoring the earlier shape interval 2–3 with minimum 10, removing inserted zeros and using the old WRR rule recovers 28 Pareto rows. Removing the zeros alone recovers 30/32 two-path rows. Together with the direct matches this accounts for 86 distinct rows. The identical-path tables and two exponential two-path rows remain unmatched. In particular, case 3 in `2paths_bn_exponential.txt` gives 826.46052 before zero padding. Commit `00f0acb` changed the recorded mean to 150.46052 while leaving its standard deviation unchanged.

## Methods and rerun instructions

The [independent implementation](reproduce.py) draws a new network per trial, with uniform draws on table intervals and independent slow/fast classification per path. A draw may contain only one class. For Figure 6 the fixed path keeps the table's parameter range. Only the other path's range changes across cases. The simulator orders paths by increasing rate, starts all queues at zero and accumulates independent service times on each path. The original seed and whether networks were redrawn between samples are unspecified.

- `distance` is the mean over all arrivals of the distance to the last later arrival with a smaller sequence number, or zero. For a packet with send index s and arrival position P[s], the distance equals the largest P through s minus P[s].
- `entropy` is the empirical entropy of signed displacement within each stream, in nats. `throughput` assumes 1,500 bytes per packet and uses bytes per simulation time unit. `allocation_error` is half the sum of the absolute deviations between realized and intended path shares.
- The paired tables report means and sample SDs across streams. `_lo` and `_hi` are pointwise paired 95% Student t intervals for the named policy minus BN. For `shuffle` they compare against `floor`. No multiple-comparison correction is applied. The published bars represent spread across streams. They are distinct from intervals for the mean difference.
- `x` is the path count for Figures 2–5 and the one-based interval index for Figure 6. Local rows use the input case index. Seeds are 20261228 for the main and local runs, 20261229 for the repeat, and 4133 for shuffling, each combined with a case index. The local run uses separate case indices.

From the repository root with Python 3.13, NumPy 2.2.3, SciPy 1.15.2 and Matplotlib 3.10.0, run the following commands. They write only validation results.

```sh
python3 -B -m unittest discover -s validation -v
python3 -B validation/replay.py
python3 -B validation/reproduce.py
python3 -B validation/plot.py
```

The replay runs the simulator from Git revision `ca420f2` in a temporary directory with only sorting and distance calculation accelerated in memory. It preserves the omitted comparison and rejects timestamp ties. The shortcut was checked against the original analyzer on 872 permutations, a small mixed input and two full 20-round CLI cases. The independent metric was checked against direct enumeration through seven packets. The test suite now also checks the corrected simulator against the independent reconstruction.

The original plot estimates are included. To re-extract them, run `python3 -B validation/read_figures.py /path/to/thesis/CAMADA` with the accompanying TeX and figure files. The extractor reads vector markers and vertical bars against the axis tick positions.
