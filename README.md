# Cohort Sentinel

**Same row counts. A different conclusion.**

A biomedical data science portfolio prototype about checking whether an observational cohort is fit for a particular analysis. It uses two synthetic 100-row hospital feeds, an adaptive audit agent, and an evidence trail a human reviewer can inspect. It does not accept patient records and is not a clinical or regulatory tool.

## Run it

Requires Python 3.10+ and no Python dependencies.

```sh
python3 sentinel.py --scenario compound
python3 sentinel.py --scenario feed-dropout
python3 sentinel.py --benchmark
python3 -m unittest -v
```

Open `demo.html` locally in a browser to explore six audit replays, with per-site evidence, denominators and expandable JSON traces. The HTML is self-contained. Rebuild it with `python3 build_demo.py`.

The CLI also supports structured tool selection with an **optional locally installed Ollama model**. Run Ollama locally and supply the name of a model you already installed:

```sh
python3 sentinel.py --scenario compound --ollama YOUR_INSTALLED_MODEL
```

The default offline planner runs without inference. In optional model mode, the model sees aggregate evidence and can reorder the next allowable tool. It cannot issue SQL, skip checks, set thresholds, write records or decide the final hold. The adapter is tested with a mocked server response; live model performance is not part of the benchmark. Invalid actions or a failed model connection switch to the offline planner and are labeled in the output.

## What it shows

Consider a study estimating the fraction of eligible encounters with a recorded follow-up flag within 30 days. A feed can deliver exactly 100 rows and still drop flags disproportionately among follow-up-positive rows. Mapping drift, shifted dates, and join fan-out can further change which rows survive eligibility filtering. The prototype shows the **numerator and denominator** next to every reported rate.

On the default compound fixture, South goes from **39/100 (39%) to 5/10 (50%)**, while its physical row count remains 100. The 50% is deliberately labeled a **biased illustrative complete-case rate**, not a finding a researcher should report.

### Evidence before recommendations

1. Compare row counts with the reference feed.
2. Screen for missing outcomes, out-of-window event dates, unmapped codes and duplicate synthetic encounter identifiers.
3. Drill into each flagged signal by site and retain flagged counts and denominators. Duplicate evidence counts every row that shares a duplicate identifier, including the original.
4. Hold if a site reaches the 10% fixture threshold for any check. Always show the tool trace and require a human to interpret what happened. “Clear” means only that these four checks did not hit the demonstration gate.

This draws on the [OHDSI data quality framework](https://www.ohdsi.org/data-standards/), specifically completeness, plausibility and conformance. It does **not** implement OMOP CDM or replace the OHDSI Data Quality Dashboard.

### Reproducible fixture benchmark

Five seeds × six scenarios: clean, feed dropout, shifted dates, code drift, join fan-out, and all four faults together. The baseline flags a change in row counts per site. All four fault types are intentionally count-preserving.

| Comparator | Fault runs held | Clean runs cleared |
|---|---:|---:|
| Row count per site | 0/25 | 5/5 |
| Offline audit agent | 25/25 | 5/5 |

The agent recovered the exact planted check categories in 30/30 runs. The checks were designed around these faults, so this is regression evidence, **not** a generalization result or a claim that model planning beats deterministic checks. The benchmark does not evaluate Ollama. Real-world validation would need unfamiliar defects, legitimate site/time shifts, reviewed thresholds, and a baseline that runs the same checks without adaptive planning.

## Research extension

**Question:** When does adaptive site-level follow-up save reviewer effort without missing important cohort shifts? Compare against checking all site/check combinations on held-out synthetic fault families, then measure false holds, missed shifts, inspections per actionable finding, and time to a reproducible reviewer decision. Keep model planning separate from the evidence gate.

Built as an AI-assisted portfolio prototype. Test fixtures are generated from code; there are no EHR extracts, identifiers from real systems, secrets or external data downloads.
