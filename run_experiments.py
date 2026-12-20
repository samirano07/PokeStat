"""Reproducible nested grouped CV experiment runner for Pokémon Stat Lab."""
import json
import time
import hashlib
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import BaggingClassifier, GradientBoostingClassifier
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.neighbors import NearestNeighbors
from sklearn.tree import DecisionTreeClassifier
from sklearn.utils.class_weight import compute_sample_weight

ROOT = Path(__file__).resolve().parent
CSV_PATH = ROOT.parent / "Pokemon.csv"
LOG_PATH = ROOT / "artifacts" / "experiment_log.json"
STATS = ("HP", "Attack", "Defense", "Sp. Atk", "Sp. Def", "Speed")
SEED = 42
THRESHOLDS = tuple(round(0.15 + 0.05 * i, 2) for i in range(13))  # 0.15 .. 0.75
REF_THRESHOLDS = (0.2, 0.3, 0.4, 0.5, 0.6, 0.7)


def make_features(x: pd.DataFrame, feature_set: str) -> pd.DataFrame:
    if feature_set == "raw":
        return x
    total = x.sum(axis=1)
    if feature_set == "total":
        return x.assign(stat_total=total)
    if feature_set == "derived":
        return x.assign(
            stat_total=total,
            offense=x[["Attack", "Sp. Atk"]].max(axis=1),
            bulk=x["HP"] * x[["Defense", "Sp. Def"]].mean(axis=1),
            stat_spread=x.max(axis=1) - x.min(axis=1),
        )
    raise ValueError(f"Unknown feature_set: {feature_set}")


def fit_partition(estimator, x, y, groups, feature_set="raw", balance="plain", clean=True):
    if clean:
        keep = ~x.assign(group=groups, label=y).duplicated()
        x, y = x.loc[keep], y.loc[keep]
    xf = make_features(x, feature_set)
    if balance == "interpolation":
        minority = xf.loc[y == 1, list(STATS)].to_numpy()
        if len(minority) > 1:
            rng = np.random.default_rng(SEED)
            scale = minority.std(axis=0).clip(min=1)
            neighbors = NearestNeighbors(n_neighbors=min(6, len(minority)))
            neighbors.fit(minority / scale)
            indices = neighbors.kneighbors(minority / scale, return_distance=False)[:, 1:]
            count = max(0, int((y == 0).sum() * 0.5) - len(minority))
            anchors = rng.integers(len(minority), size=count)
            peers = indices[anchors, rng.integers(indices.shape[1], size=count)]
            synthetic = minority[anchors] + rng.random((count, 1)) * (minority[peers] - minority[anchors])
            extra = make_features(pd.DataFrame(np.rint(synthetic).astype(int), columns=list(STATS)), feature_set)
            xf = pd.concat([xf, extra], ignore_index=True)
            y = np.concatenate([y, np.ones(count, dtype=int)])
    model = clone(estimator)
    if balance == "weighted":
        return model.fit(xf, y, sample_weight=compute_sample_weight("balanced", y))
    return model.fit(xf, y)


def grouped_folds(x, y, groups, count):
    return list(StratifiedGroupKFold(n_splits=count, shuffle=True, random_state=SEED).split(x, y, groups))


def build_estimator(family: str, params: dict):
    if family == "Decision Tree":
        return DecisionTreeClassifier(
            max_depth=params["max_depth"],
            min_samples_leaf=params["min_samples_leaf"],
            random_state=SEED,
        )
    if family == "Bagging":
        return BaggingClassifier(
            estimator=DecisionTreeClassifier(
                max_depth=params["max_depth"],
                min_samples_leaf=params["min_samples_leaf"],
            ),
            n_estimators=params["n_estimators"],
            random_state=SEED,
        )
    if family == "Gradient Boosting":
        return GradientBoostingClassifier(
            max_depth=params["max_depth"],
            min_samples_leaf=params["min_samples_leaf"],
            n_estimators=params["n_estimators"],
            learning_rate=params["learning_rate"],
            subsample=params["subsample"],
            random_state=SEED,
        )
    raise ValueError(f"Unknown family: {family}")


def build_search_space():
    configs = []
    cid = 0
    for (depth, leaf), fs, bal in product(
        [(3, 4), (5, 4)], ("raw", "total", "derived"), ("plain", "weighted", "interpolation")
    ):
        cid += 1
        configs.append({
            "id": f"dt_{cid:03d}",
            "family": "Decision Tree",
            "params": {"max_depth": depth, "min_samples_leaf": leaf},
            "feature_set": fs,
            "balance": bal,
        })
    for (depth, leaf, n_est), fs, bal in product(
        [(3, 4, 32), (5, 4, 64)], ("raw", "total", "derived"), ("plain", "weighted", "interpolation")
    ):
        cid += 1
        configs.append({
            "id": f"bag_{cid:03d}",
            "family": "Bagging",
            "params": {"max_depth": depth, "min_samples_leaf": leaf, "n_estimators": n_est},
            "feature_set": fs,
            "balance": bal,
        })
    gb_specs = [
        (1, 1, 80, 0.1, 1.0),
        (2, 1, 80, 0.1, 1.0),  # incumbent reference
        (2, 3, 100, 0.05, 0.8),
        (2, 1, 120, 0.05, 0.8),
        (3, 3, 80, 0.05, 0.8),
        (3, 1, 100, 0.05, 1.0),
    ]
    for (depth, leaf, n_est, lr, sub), fs, bal in product(
        gb_specs, ("raw", "total", "derived"), ("plain", "weighted", "interpolation")
    ):
        cid += 1
        configs.append({
            "id": f"gb_{cid:03d}",
            "family": "Gradient Boosting",
            "params": {
                "max_depth": depth,
                "min_samples_leaf": leaf,
                "n_estimators": n_est,
                "learning_rate": lr,
                "subsample": sub,
            },
            "feature_set": fs,
            "balance": bal,
        })
    return configs


def eval_predictions(y_true, prob, threshold):
    pred = (prob >= threshold).astype(int)
    return {
        "f1": float(f1_score(y_true, pred, zero_division=0)),
        "precision": float(precision_score(y_true, pred, zero_division=0)),
        "recall": float(recall_score(y_true, pred, zero_division=0)),
        "accuracy": float(accuracy_score(y_true, pred)),
        "ap": float(average_precision_score(y_true, prob)),
    }


def summarize_folds(fold_metrics):
    out = {}
    for k in ("f1", "precision", "recall", "accuracy", "ap"):
        vals = [m[k] for m in fold_metrics]
        out[f"mean_{k}"] = float(np.mean(vals))
        out[f"sd_{k}"] = float(np.std(vals))
    out["fold_f1"] = [m["f1"] for m in fold_metrics]
    return out


def select_best(configs, x, y, groups, folds, thresholds):
    best_cfg = None
    best_thr = 0.5
    best_score = -1.0
    for cfg in configs:
        est = build_estimator(cfg["family"], cfg["params"])
        preds = []
        for fit_r, val_r in folds:
            m = fit_partition(est, x.iloc[fit_r], y.iloc[fit_r], groups.iloc[fit_r],
                              cfg["feature_set"], cfg["balance"], clean=True)
            p = m.predict_proba(make_features(x.iloc[val_r], cfg["feature_set"]))[:, 1]
            preds.append((y.iloc[val_r].to_numpy(), p))
        for thr in thresholds:
            sc = float(np.mean([f1_score(yt, pr >= thr, zero_division=0) for yt, pr in preds]))
            if sc > best_score:
                best_score = sc
                best_cfg = cfg
                best_thr = thr
    return best_cfg, best_thr, best_score


def main():
    t0 = time.time()
    data = pd.read_csv(CSV_PATH)
    x = data[list(STATS)].apply(pd.to_numeric, errors="raise")
    y = data["Legendary"].astype(str).str.strip().str.lower().map({"true": 1, "false": 0}).astype(int)
    groups = data["#"]

    train_rows, test_rows = grouped_folds(x, y, groups, 5)[0]
    x_train, x_test = x.iloc[train_rows], x.iloc[test_rows]
    y_train, y_test = y.iloc[train_rows], y.iloc[test_rows]
    g_train = groups.iloc[train_rows]
    outer_folds = grouped_folds(x_train, y_train, g_train, 5)

    # Step 1: Reproduce exact reference baseline (incumbent Gradient Boosting)
    print("=== Reproducing reference models on frozen 5 outer folds ===", flush=True)
    ref_fixed = {
        "Original Decision Tree": DecisionTreeClassifier(max_depth=5, min_samples_leaf=4, random_state=SEED),
        "Majority baseline": DummyClassifier(strategy="most_frequent"),
    }
    ref_gb_configs = [
        {"family": "Gradient Boosting", "params": {"max_depth": d, "min_samples_leaf": 1, "n_estimators": 80, "learning_rate": 0.1, "subsample": 1.0}, "feature_set": fs, "balance": bal}
        for d, fs, bal in product((1, 2), ("raw", "derived"), ("plain", "weighted", "interpolation"))
    ]
    ref_scores = {k: [] for k in [*ref_fixed, "Ref Gradient Boosting"]}
    for k, (fit_r, val_r) in enumerate(outer_folds, 1):
        xt, yt, gt = x_train.iloc[fit_r], y_train.iloc[fit_r], g_train.iloc[fit_r]
        xv, yv = x_train.iloc[val_r], y_train.iloc[val_r]
        inner = grouped_folds(xt, yt, gt, 4)
        for name, est in ref_fixed.items():
            m = fit_partition(est, xt, yt, gt, "raw", "plain", clean=False)
            p = m.predict_proba(xv)[:, 1]
            ref_scores[name].append(eval_predictions(yv, p, 0.5))
        cfg, thr, _ = select_best(ref_gb_configs, xt, yt, gt, inner, REF_THRESHOLDS)
        m = fit_partition(build_estimator(cfg["family"], cfg["params"]), xt, yt, gt, cfg["feature_set"], cfg["balance"], clean=True)
        p = m.predict_proba(make_features(xv, cfg["feature_set"]))[:, 1]
        ref_scores["Ref Gradient Boosting"].append(eval_predictions(yv, p, thr))
        print(f"  Ref fold {k}/5: GB f1={ref_scores['Ref Gradient Boosting'][-1]['f1']:.3f} (thr={thr}, {cfg['feature_set']}, {cfg['balance']}, d={cfg['params']['max_depth']})", flush=True)

    ref_summary = {k: summarize_folds(v) for k, v in ref_scores.items()}
    for k, s in ref_summary.items():
        print(f"  {k}: mean F1={s['mean_f1']:.4f} ± {s['sd_f1']:.4f} | AP={s['mean_ap']:.4f}", flush=True)

    # Step 2: Run full nested search over frozen 90-config space
    print("\n=== Running 90-configuration nested grouped search ===", flush=True)
    space = build_search_space()
    by_family = {}
    for cfg in space:
        by_family.setdefault(cfg["family"], []).append(cfg)

    family_outer = {fam: [] for fam in by_family}
    overall_outer = []
    outer_selections = []
    failed_trials = []

    for k, (fit_r, val_r) in enumerate(outer_folds, 1):
        xt, yt, gt = x_train.iloc[fit_r], y_train.iloc[fit_r], g_train.iloc[fit_r]
        xv, yv = x_train.iloc[val_r], y_train.iloc[val_r]
        inner = grouped_folds(xt, yt, gt, 4)

        fold_best_inner = -1.0
        fold_best_fam = None
        fold_best_cfg = None
        fold_best_thr = 0.5
        for fam, cfgs in by_family.items():
            cfg, thr, in_sc = select_best(cfgs, xt, yt, gt, inner, THRESHOLDS)
            m = fit_partition(build_estimator(cfg["family"], cfg["params"]), xt, yt, gt, cfg["feature_set"], cfg["balance"], clean=True)
            p = m.predict_proba(make_features(xv, cfg["feature_set"]))[:, 1]
            res = eval_predictions(yv, p, thr)
            family_outer[fam].append(res)
            if in_sc > fold_best_inner:
                fold_best_inner = in_sc
                fold_best_fam = fam
                fold_best_cfg = cfg
                fold_best_thr = thr
                fold_best_res = res
        overall_outer.append(fold_best_res)
        outer_selections.append({
            "fold": k,
            "family": fold_best_fam,
            "config_id": fold_best_cfg["id"],
            "params": fold_best_cfg["params"],
            "feature_set": fold_best_cfg["feature_set"],
            "balance": fold_best_cfg["balance"],
            "threshold": fold_best_thr,
            "inner_f1": fold_best_inner,
            "outer_f1": fold_best_res["f1"],
        })
        print(f"  Outer fold {k}/5: selected {fold_best_fam} ({fold_best_cfg['id']}, fs={fold_best_cfg['feature_set']}, bal={fold_best_cfg['balance']}, thr={fold_best_thr}) | inner={fold_best_inner:.3f} outer={fold_best_res['f1']:.3f}", flush=True)

    family_summary = {fam: summarize_folds(res) for fam, res in family_outer.items()}
    overall_summary = summarize_folds(overall_outer)
    print("\n=== Family-level nested outer CV results ===", flush=True)
    for fam, s in family_summary.items():
        print(f"  {fam}: F1={s['mean_f1']:.4f} ± {s['sd_f1']:.4f} | P={s['mean_precision']:.3f} R={s['mean_recall']:.3f} Acc={s['mean_accuracy']:.3f} AP={s['mean_ap']:.3f}", flush=True)
    print(f"  Full Selection Procedure: F1={overall_summary['mean_f1']:.4f} ± {overall_summary['sd_f1']:.4f}", flush=True)

    # Compare challenger against incumbent ref GB
    best_fam = max(family_summary, key=lambda f: family_summary[f]["mean_f1"])
    inc_folds = np.array(ref_summary["Ref Gradient Boosting"]["fold_f1"])
    chl_folds = np.array(family_summary[best_fam]["fold_f1"])
    paired_diff = chl_folds - inc_folds
    mean_diff = float(np.mean(paired_diff))
    positive_folds = int(np.sum(paired_diff > 0))
    promote = (mean_diff >= 0.01) and (positive_folds >= 2)
    print(f"\n=== Promotion check: {best_fam} vs Ref GB ===", flush=True)
    print(f"  Incumbent mean F1: {inc_folds.mean():.4f} | Challenger mean F1: {chl_folds.mean():.4f} | Delta: {mean_diff:+.4f}", flush=True)
    print(f"  Paired fold diffs: {[round(float(d), 4) for d in paired_diff]} | Positive folds: {positive_folds}/5", flush=True)
    print(f"  Promote challenger? {promote}", flush=True)

    # Step 3: Select final configuration on full 640 training rows using 5-fold grouped CV
    print("\n=== Selecting final settings on 640 training rows (5-fold grouped CV) ===", flush=True)
    final_cfg, final_thr, final_cv_f1 = select_best(by_family[best_fam], x_train, y_train, g_train, outer_folds, THRESHOLDS)
    print(f"  Final candidate: {final_cfg} | thr={final_thr} | 5-fold CV F1={final_cv_f1:.4f}", flush=True)

    # Step 4: One-factor-at-a-time ablation around incumbent GB reference (depth=2, derived, plain, thr=0.20)
    print("\n=== One-factor-at-a-time ablation around incumbent (GB d=2, derived, plain, thr=0.20) ===", flush=True)
    def cv_eval_fixed(cfg, thr):
        ms = []
        for fit_r, val_r in outer_folds:
            m = fit_partition(build_estimator(cfg["family"], cfg["params"]), x_train.iloc[fit_r], y_train.iloc[fit_r], g_train.iloc[fit_r], cfg["feature_set"], cfg["balance"], clean=True)
            p = m.predict_proba(make_features(x_train.iloc[val_r], cfg["feature_set"]))[:, 1]
            ms.append(eval_predictions(y_train.iloc[val_r], p, thr))
        return summarize_folds(ms)

    base_ab = {"family": "Gradient Boosting", "params": {"max_depth": 2, "min_samples_leaf": 1, "n_estimators": 80, "learning_rate": 0.1, "subsample": 1.0}, "feature_set": "derived", "balance": "plain"}
    ablations = [
        ("Incumbent (derived, plain, thr=0.20)", base_ab, 0.20),
        ("Default threshold (thr=0.50)", base_ab, 0.50),
        ("Raw stats only (raw, plain, thr=0.20)", {**base_ab, "feature_set": "raw"}, 0.20),
        ("Stat total only (total, plain, thr=0.20)", {**base_ab, "feature_set": "total"}, 0.20),
        ("Class weighted (derived, weighted, thr=0.20)", {**base_ab, "balance": "weighted"}, 0.20),
        ("Synthetic interp (derived, interpolation, thr=0.20)", {**base_ab, "balance": "interpolation"}, 0.20),
    ]
    ablation_results = []
    for label, cfg, thr in ablations:
        s = cv_eval_fixed(cfg, thr)
        ablation_results.append({"variant": label, **s})
        print(f"  {label}: F1={s['mean_f1']:.4f} ± {s['sd_f1']:.4f} | P={s['mean_precision']:.3f} R={s['mean_recall']:.3f} AP={s['mean_ap']:.3f}", flush=True)

    # Step 5: Evaluate frozen final candidate ONCE on reused 160-row holdout
    final_model = fit_partition(build_estimator(final_cfg["family"], final_cfg["params"]), x_train, y_train, g_train, final_cfg["feature_set"], final_cfg["balance"], clean=True)
    holdout_prob = final_model.predict_proba(make_features(x_test, final_cfg["feature_set"]))[:, 1]
    holdout_metrics = eval_predictions(y_test, holdout_prob, final_thr)
    holdout_cm = confusion_matrix(y_test, (holdout_prob >= final_thr).astype(int), labels=[0, 1]).tolist()
    print(f"\n=== Reused holdout (160 rows, 13 Legendary) ===", flush=True)
    print(f"  Final candidate holdout: F1={holdout_metrics['f1']:.4f} P={holdout_metrics['precision']:.3f} R={holdout_metrics['recall']:.3f} Acc={holdout_metrics['accuracy']:.4f} AP={holdout_metrics['ap']:.3f} CM={holdout_cm}", flush=True)

    elapsed = time.time() - t0
    log = {
        "seed": SEED,
        "dataset_sha256": hashlib.sha256(CSV_PATH.read_bytes()).hexdigest(),
        "budget_configs_max": 120,
        "configs_evaluated": len(space),
        "elapsed_seconds": round(elapsed, 2),
        "stopping_reason": "Completed full frozen 90-configuration search space within budget (90/120 configs, < 90 min).",
        "reference_summary": ref_summary,
        "family_summary": family_summary,
        "overall_selection_summary": overall_summary,
        "outer_selections": outer_selections,
        "paired_diff_vs_incumbent": {
            "challenger_family": best_fam,
            "incumbent_fold_f1": [float(v) for v in inc_folds],
            "challenger_fold_f1": [float(v) for v in chl_folds],
            "paired_delta": [float(v) for v in paired_diff],
            "mean_delta": mean_diff,
            "positive_folds": positive_folds,
            "promoted": promote,
        },
        "final_candidate_5fold_selection": {
            "config": final_cfg,
            "threshold": final_thr,
            "cv_f1_5fold": final_cv_f1,
        },
        "ablations": ablation_results,
        "reused_holdout_metrics": holdout_metrics,
        "reused_holdout_confusion_matrix": holdout_cm,
        "failed_trials": failed_trials,
    }
    LOG_PATH.parent.mkdir(exist_ok=True)
    LOG_PATH.write_text(json.dumps(log, indent=2) + "\n", encoding="utf-8")
    print(f"\nSaved experiment log to {LOG_PATH} (elapsed: {elapsed:.1f}s)", flush=True)


if __name__ == "__main__":
    main()
