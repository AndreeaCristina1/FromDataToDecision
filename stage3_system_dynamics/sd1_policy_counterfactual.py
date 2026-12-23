# -*- coding: utf-8 -*-
"""How far can the "no public-policy channel" counterfactual of Model 1 be trusted? (Section 4.3 of the article)

The policy ramp of Model 1 (Equation 13) is a hypothesis: its midpoint and its slope are fixed, not estimated. For each
combination of midpoint (2005-2018) and slope (0.2-1.2) the other parameters are recalibrated on the INS series
(random search + Nelder-Mead, as in sd1_calibrate.py, --wide bounds) and the counterfactual is then simulated with the
policy channel switched off (delta = 0), keeping all the other recalibrated parameters.

Usage:  python stage3_system_dynamics/sd1_policy_counterfactual.py        (a few minutes; uses all processor cores)
Output: results/policy_counterfactual_grid.csv, results/policy_counterfactual_summary.json
"""
import csv
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common.paths import SD_RESULTS, ensure, write_json

SLOPES = (0.2, 0.3, 0.4, 0.6, 0.8, 1.2)
MIDPOINTS = tuple(range(2005, 2019))       # calendar year of the midpoint of the ramp
N_RANDOM, N_STARTS = 30000, 10             # same search effort as the base calibration


def run(task):
    slope, year = task
    sys.argv = [sys.argv[0], "--wide"]
    import sd1_calibrate as C
    import sd1_model as M
    X = M.real_series()
    M.PARAMS["pol_mid"] = float(year - 2001); M.PARAMS["pol_k"] = float(slope)
    seed = int(1000 * slope) + year
    value, params = C.search(np.random.default_rng(seed), N_RANDOM, N_STARTS)
    base = M.simulate(params, horizon=59)
    nop = M.simulate({**params, "delta": 0.0}, horizon=59)
    obs = float(X["CA"][24])
    return {"slope": slope, "midpoint_year": year, "error": value, "delta": params["delta"], "KA": params["KA"],
            "CA_2025_calibrated": float(base["CA"][24]), "r2_capacity": M.r2(X["CA"], base["CA"][:25]),
            "CA_no_policy_2045": float(nop["CA"][44]), "CA_no_policy_max": float(nop["CA"].max()),
            "ratio_observed_to_no_policy": obs / float(nop["CA"][44])}


def main():
    out = ensure(SD_RESULTS)
    tasks = [(k, y) for k in SLOPES for y in MIDPOINTS]
    with ProcessPoolExecutor() as ex:
        rows = list(ex.map(run, tasks))
    with open(out / "policy_counterfactual_grid.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader()
        w.writerows([{k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()} for r in rows])

    ref = next(r for r in rows if r["slope"] == 0.4 and r["midpoint_year"] == 2013)   # base setting (midpoint mid-2013)
    best = min(r["error"] for r in rows)
    summary = {"settings": len(rows), "best_error": best, "reference_error_slope0.4_mid2013": ref["error"]}
    for label, tol in (("within_1.5pct_of_best", 0.015), ("within_3pct_of_best", 0.03), ("all", None)):
        sel = [r for r in rows if tol is None or r["error"] <= best * (1 + tol)]
        q = [r["ratio_observed_to_no_policy"] for r in sel]; lvl = [r["CA_no_policy_2045"] for r in sel]
        summary[label] = {"n": len(sel), "ratio_min": min(q), "ratio_median": float(np.median(q)), "ratio_max": max(q),
                          "no_policy_capacity_min": min(lvl), "no_policy_capacity_max": max(lvl)}
    write_json(out / "policy_counterfactual_summary.json", summary)
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
