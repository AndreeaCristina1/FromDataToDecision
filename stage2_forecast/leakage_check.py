# -*- coding: utf-8 -*-
"""Robustness check: county overnight stays of the forecast year versus of the previous year as a feature (Section 4.2).

The county total of the forecast year includes the overnight stays of the locality being forecast and is not known at the
forecasting date. The main specification therefore uses the previous year. This script re-estimates the gradient boosting
model and the 14-variable regression with the contemporaneous county total, to show how much the choice matters.

Usage:  python stage2_forecast/leakage_check.py      (run after train_gbm.py)
Output: results/leakage_check.json
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common.paths import STAGE2_RESULTS, ensure, utf8_console, write_json
import features as F
import train_gbm as T
from ml_core import ols_fit, ols_predict, rmse

TEST_YEARS = list(range(2020, 2026))


def evaluate(county_overnight):
    rows = F.build_panel(county_overnight=county_overnight)
    year = np.array([r["year"] for r in rows]); y = np.array([r["y"] for r in rows]); N = np.array([r["N"] for r in rows])
    itr = year <= F.TRAIN_LAST_YEAR; ite = ~itr
    gbm_es, n_trees, val = T.fit_early_stopping(rows)
    gbm, X, _ = T.fit_final(rows, n_trees)
    p = gbm.predict(X)
    actual = np.array([N[year == k].sum() for k in TEST_YEARS])
    county = np.array([np.expm1(p[year == k]).sum() for k in TEST_YEARS])
    coef = ols_fit(X[itr], y[itr]); q = ols_predict(X, coef)
    county_ols = np.array([np.expm1(q[year == k]).sum() for k in TEST_YEARS])
    importance = dict(zip(F.FEATURES, (float(v) for v in gbm.feature_importances_)))
    return {"county_overnight_feature": county_overnight, "n_trees": int(n_trees), "validation_r2": val["r2_val"],
            "gbm": {"training": T.metrics(y[itr], p[itr]), "test": T.metrics(y[ite], p[ite]), "county_rmse": rmse(actual, county)},
            "regression_14": {"test": T.metrics(y[ite], q[ite]), "county_rmse": rmse(actual, county_ols)},
            "importance_county_overnight": importance["log_overnight_county_lag1"],
            "importance_capacity": importance["log_capacity_agro"]}


def main():
    utf8_console()
    out = {k: evaluate(k) for k in ("contemporaneous", "lagged")}
    write_json(ensure(STAGE2_RESULTS) / "leakage_check.json", out)
    for k, v in out.items():
        t = v["gbm"]["test"]
        print(f"{k:<16} trees {v['n_trees']:>3} | GBM test R2 {t['r2_log']:.3f} RMSE log {t['rmse_log']:.3f} RMSE nights {t['rmse_nights']:.0f} "
              f"| county RMSE {v['gbm']['county_rmse']:.0f} | OLS-14 RMSE log {v['regression_14']['test']['rmse_log']:.3f}")


if __name__ == "__main__":
    main()
