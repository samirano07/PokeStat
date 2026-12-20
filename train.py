"""Evaluate Legendary classifiers using nested, Pokédex-grouped validation."""
import argparse
import hashlib
import json
from itertools import product
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import BaggingClassifier, GradientBoostingClassifier
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_score, recall_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.neighbors import NearestNeighbors
from sklearn.tree import DecisionTreeClassifier
from sklearn.utils.class_weight import compute_sample_weight

ROOT = Path(__file__).resolve().parent
STATS = ("HP", "Attack", "Defense", "Sp. Atk", "Sp. Def", "Speed")
SEED = 42
THRESHOLDS = (.2, .3, .4, .5, .6, .7)
BASELINE = "Original Decision Tree"
MAJORITY = "Majority baseline"


def features(x, derived):
    if not derived:
        return x
    total = x.sum(axis=1)
    return x.assign(
        stat_total=total,
        offense=x[["Attack", "Sp. Atk"]].max(axis=1),
        bulk=x["HP"] * x[["Defense", "Sp. Def"]].mean(axis=1),
        stat_spread=x.max(axis=1) - x.min(axis=1),
    )


def fit(estimator, x, y, groups, derived=False, balance="plain", clean=False):
    if clean:
        # Remove duplicate stat profiles only within the same Pokémon and class.
        keep = ~x.assign(group=groups, label=y).duplicated()
        x, y = x.loc[keep], y.loc[keep]
    x = features(x, derived)
    if balance == "interpolation":
        minority = x.loc[y == 1, list(STATS)].to_numpy()
        if len(minority) > 1:
            rng = np.random.default_rng(SEED)
            scale = minority.std(axis=0).clip(min=1)
            neighbors = NearestNeighbors(n_neighbors=min(6, len(minority)))
            neighbors.fit(minority / scale)
            indices = neighbors.kneighbors(minority / scale, return_distance=False)[:, 1:]
            count = max(0, int((y == 0).sum() * .5) - len(minority))
            anchors = rng.integers(len(minority), size=count)
            peers = indices[anchors, rng.integers(indices.shape[1], size=count)]
            synthetic = minority[anchors] + rng.random((count, 1)) * (minority[peers] - minority[anchors])
            extra = features(pd.DataFrame(np.rint(synthetic).astype(int), columns=list(STATS)), derived)
            x = pd.concat([x, extra], ignore_index=True)
            y = np.concatenate([y, np.ones(count, dtype=int)])
    estimator = clone(estimator)
    if balance == "weighted":
        return estimator.fit(x, y, sample_weight=compute_sample_weight("balanced", y))
    return estimator.fit(x, y)


def candidates():
    families = {
        "Decision Tree": [DecisionTreeClassifier(max_depth=depth, min_samples_leaf=4, random_state=SEED)
                          for depth in (3, 5)],
        "Bagging": [BaggingClassifier(
            estimator=DecisionTreeClassifier(max_depth=depth, min_samples_leaf=4),
            n_estimators=32, random_state=SEED,
        ) for depth in (3, 5)],
        "Gradient Boosting": [GradientBoostingClassifier(
            max_depth=depth, n_estimators=80, random_state=SEED,
        ) for depth in (1, 2)],
    }
    return {name: list(product(estimators, (False, True), ("plain", "weighted", "interpolation")))
            for name, estimators in families.items()}


def grouped_folds(x, y, groups, count):
    return list(StratifiedGroupKFold(n_splits=count, shuffle=True, random_state=SEED).split(x, y, groups))


def select(configurations, x, y, groups, folds):
    """Rank configurations using only predictions from inner validation folds."""
    best = None
    best_score = -1
    by_balance = {}
    for estimator, derived, balance in configurations:
        predictions = []
        for fit_rows, validation_rows in folds:
            model = fit(estimator, x.iloc[fit_rows], y.iloc[fit_rows], groups.iloc[fit_rows],
                        derived, balance, clean=True)
            prob = model.predict_proba(features(x.iloc[validation_rows], derived))[:, 1]
            predictions.append((y.iloc[validation_rows], prob))
        for threshold in THRESHOLDS:
            score = np.mean([f1_score(actual, prob >= threshold, zero_division=0)
                             for actual, prob in predictions])
            by_balance[balance] = max(by_balance.get(balance, 0), float(score))
            if score > best_score:
                best = estimator, derived, balance, threshold
                best_score = score
    return best, by_balance


def describe(configuration):
    estimator, derived, balance, threshold = configuration
    tree = estimator.estimator if isinstance(estimator, BaggingClassifier) else estimator
    return {"derived": derived, "balance": balance, "threshold": threshold,
            "depth": tree.max_depth, "estimators": getattr(estimator, "n_estimators", None)}


def train(csv_file):
    data = pd.read_csv(csv_file)
    x = data[list(STATS)].apply(pd.to_numeric, errors="raise")
    y = data["Legendary"].astype(str).str.strip().str.lower().map({"true": 1, "false": 0})
    groups = data["#"]
    if y.isna().any() or groups.isna().any() or not ((x >= 1) & (x <= 255) & (x % 1 == 0)).all().all():
        raise ValueError("Expected complete integer base stats from 1 to 255, numbers, and True/False labels.")
    y = y.astype(int)
    train_rows, test_rows = grouped_folds(x, y, groups, 5)[0]
    x_train, x_test = x.iloc[train_rows], x.iloc[test_rows]
    y_train, y_test = y.iloc[train_rows], y.iloc[test_rows]
    groups_train = groups.iloc[train_rows]

    fixed = {
        BASELINE: DecisionTreeClassifier(max_depth=5, min_samples_leaf=4, random_state=SEED),
        MAJORITY: DummyClassifier(strategy="most_frequent"),
    }
    families = candidates()
    scores = {name: [] for name in [*fixed, *families]}
    folds = grouped_folds(x_train, y_train, groups_train, 5)
    for k, (fit_rows, val_rows) in enumerate(folds, 1):
        xt, yt, gt = x_train.iloc[fit_rows], y_train.iloc[fit_rows], groups_train.iloc[fit_rows]
        xv, yv = x_train.iloc[val_rows], y_train.iloc[val_rows]
        inner = grouped_folds(xt, yt, gt, 4)
        for name, estimator in fixed.items():
            model = fit(estimator, xt, yt, gt)
            scores[name].append(f1_score(yv, model.predict(xv), zero_division=0))
        for name, configs in families.items():
            (estimator, derived, balance, threshold), _ = select(configs, xt, yt, gt, inner)
            model = fit(estimator, xt, yt, gt, derived, balance, clean=True)
            prob = model.predict_proba(features(xv, derived))[:, 1]
            scores[name].append(f1_score(yv, prob >= threshold, zero_division=0))
        print(f"Completed nested fold {k}/5", flush=True)
    results = {name: {"cv_f1": float(np.mean(values)), "cv_sd": float(np.std(values))}
               for name, values in scores.items()}
    winner = max([BASELINE, *families], key=lambda name: results[name]["cv_f1"])

    all_models, configs, balance_scores = {}, {}, {}
    for name, estimator in fixed.items():
        all_models[name] = fit(estimator, x_train, y_train, groups_train)
        configs[name] = {"derived": False, "balance": "plain", "threshold": .5}
    for name, choices in families.items():
        config, balance_scores[name] = select(choices, x_train, y_train, groups_train, folds)
        estimator, derived, balance, _ = config
        configs[name] = describe(config)
        all_models[name] = fit(estimator, x_train, y_train, groups_train, derived, balance, clean=True)

    for name, model in all_models.items():
        config = configs[name]
        prob = model.predict_proba(features(x_test, config["derived"]))[:, 1]
        predicted = prob >= config["threshold"]
        results[name].update(
            accuracy=accuracy_score(y_test, predicted),
            precision=precision_score(y_test, predicted, zero_division=0),
            recall=recall_score(y_test, predicted, zero_division=0),
            f1=f1_score(y_test, predicted, zero_division=0),
            matrix=confusion_matrix(y_test, predicted, labels=[0, 1]).tolist(),
            config=config,
        )
        if name == winner:
            winning_predictions = predicted

    examples = []
    for actual, predicted in [(0, 0), (1, 1), (0, 1), (1, 0)]:
        matching = x_test.index[(y_test.to_numpy() == actual) & (winning_predictions == predicted)]
        for index in matching[:2]:
            examples.append({
                "name": str(data.at[index, "Name"]), "actual": actual, "predicted": predicted,
                "stats": {stat: int(x.at[index, stat]) for stat in STATS},
            })

    metrics = {
        "winner": winner, "models": results, "rows": len(data),
        "legendary": int(y.sum()), "train_rows": len(train_rows),
        "train_legendary": int(y_train.sum()), "test_rows": len(test_rows),
        "test_legendary": int(y_test.sum()), "groups": int(groups.nunique()),
        "duplicates": int(x.assign(group=groups, label=y).duplicated().sum()),
        "train_duplicates": int(x_train.assign(group=groups_train, label=y_train).duplicated().sum()),
        "conflicts": int((data.groupby(list(STATS))["Legendary"].nunique() > 1).sum()),
        "balance_scores": balance_scores,
        "sha256": hashlib.sha256(csv_file.read_bytes()).hexdigest(), "examples": examples,
    }
    out = ROOT / "artifacts"
    out.mkdir(exist_ok=True)
    joblib.dump(all_models[winner], out / "model.joblib", compress=3)
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    for name, row in results.items():
        print(f"{name}: CV F1 {row['cv_f1']:.3f}, holdout F1 {row['f1']:.3f}, {row['config']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    train(parser.parse_args().csv)
