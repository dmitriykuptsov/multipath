# Multipath packet reordering

The simulator compares rate-proportional Bernoulli scheduling (BN) with fixed, quantized weighted round robin (WRR) in parallel first-come, first-served queues.

**[CAMADA paper](CAMADA/packet_reordering.pdf)** · **[Paper inputs](input/camada.json)** · **[Paper comparison and results](output/camada/README.md)** · [Figures 2–6](output/camada/comparison.pdf) · [Implementation](src/simulator.py)

The **[reproduction report for Figures 1–6](report/camada/CAMADA_reproduction.pdf)** includes the network schematic, the 100- and 500-trial results, and paired confidence intervals for the slow/fast Pareto experiments. Run `python3 report/camada/generate.py` to rebuild the PDF from the archived CSVs. The individual plots for [Figure 5](output/camada/figure5.pdf) and [Figure 6](output/camada/figure6.pdf) each include both runs.

## Run the CAMADA experiments

Use Python 3.10 or newer with NumPy for simulation, SciPy for paired intervals and Matplotlib for the comparison plots. From the repository root, the following commands regenerate the corrected results in `output/camada/`.

```sh
mkdir -p output/camada
python3 src/simulator.py --paper --seed 1 > output/camada/100.csv
python3 src/simulator.py --paper --seed 2 --rounds 500 > output/camada/500.csv
python3 validation/compare.py
python3 -m unittest discover -s validation -v
```

The default paper run uses 100 paired streams of 10,000 packets per setting. The simulator reads [Tables I and II](input/camada.json) and [expands their ranges](src/experiments.py) into 128 settings. Exponential ranges give the rate bounds. Pareto ranges in Table I give the shape bounds followed by the minimum bounds. In Table II the two paths use different families. Each round starts at time zero with a newly sampled network. Both schedulers see the same paths and service times. WRR visits paths in ascending rate order and sends `floor(rate / minimum_rate)` consecutive packets per visit. Batches stay fixed for the entire stream.

Each CSV row gives a metric's means and sample standard deviations, plus the mean paired difference WRR minus BN and its 95% Student t interval. For distance and entropy, positive differences favor BN. For Figure 6, `x` is the one-based interval index in Table II. For Figures 2–5, it is the number of paths.

## Run an existing parameter file

```sh
python3 src/simulator.py --file input/params_wrr_similar.txt
python3 src/simulator.py --file input/params_bn_similar.txt --entropy
```

The [legacy input files](input/) are separate from the paper grid. In particular, both `params_pareto_*_similar.txt` files currently use a fixed shape of 2 and minimum of 10. Each case consists of a line with paths, rounds and packets followed by a line with the distribution, scheduler and parameter ranges. Exponential takes a rate interval. Pareto takes shape and minimum intervals. Uniform takes intervals for its lower and upper endpoints. The optional trailing `2paths` uses two parameter sets from the same family. Use `--paper` for the mixed-family experiment. Cases with the same seed, position and parameter ranges in separate BN and WRR files share random draws.

The four space-separated output columns are path count, mean distance, distance SD and mean throughput. Add `--entropy` for mean entropy and entropy SD. Throughput is 1,500 bytes per packet times the packet count divided by the final completion time. The original R scripts read historical tables in `output/`. The paper comparison uses `validation/compare.py`.

Both modes accept `--profiles results.npz` for the paper's additional probability estimates. This option compares all packet separations and takes quadratic time per stream. For one-based case number J and policy P, `caseJ_P_d` stores dₖ at index k−1 for k = 1,…,N−1, and `caseJ_P_f` stores fₖ at index k+N−1 for signed displacements. Both are averages over rounds.

[The independent validation](validation/README.md) includes the original source audit and separate sensitivity experiments. Only the quantized WRR scheduler is used in the corrected paper run.
