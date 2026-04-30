from __future__ import annotations

import json
from pathlib import Path
import random

import joblib
import pandas as pd
from sklearn.ensemble import ExtraTreesRegressor, IsolationForest, RandomForestRegressor
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.multioutput import MultiOutputRegressor
from sklearn.pipeline import Pipeline

from .config import SCATIM_ARTIFACT_DIR
from .scatim_pipeline import (
    SCATIM_CONTROLLABLE_PARAMETERS,
    SCATIM_TARGET_COLUMNS,
    build_scatim_table,
    get_quality_target_config,
    get_setpoint_ranges,
    split_scatim_features_targets,
)

SCATIM_NAMED_DEFECTS = ["sink_mark", "burn_mark", "short_shot", "flash"]
SCATIM_DATASET_PART_FAMILIES = {
    1: "housing",
    2: "stacking_box",
    3: "stacking_box",
}


def train_scatim_models(artifact_dir: Path = SCATIM_ARTIFACT_DIR) -> dict[str, object]:
    artifact_dir.mkdir(parents=True, exist_ok=True)
    table = build_scatim_table()
    features, targets = split_scatim_features_targets(table)

    x_train, x_test, y_train, y_test = train_test_split(
        features,
        targets,
        test_size=0.25,
        random_state=42,
        stratify=table["dataset"] if "dataset" in table else None,
    )

    quality_model, model_comparison = _select_quality_model(x_train, x_test, y_train, y_test)

    anomaly_model = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
            (
                "model",
                IsolationForest(
                    contamination=0.03,
                    random_state=42,
                    n_estimators=200,
                ),
            ),
        ]
    )
    anomaly_model.fit(features)

    predictions = pd.DataFrame(
        quality_model.predict(x_test),
        columns=SCATIM_TARGET_COLUMNS,
        index=y_test.index,
    )

    quality_targets = get_quality_target_config()
    anomaly_scores = anomaly_model.decision_function(features)

    metrics = {
        "rows": int(len(table)),
        "feature_columns": list(features.columns),
        "feature_defaults": {
            column: float(features[column].median())
            for column in features.columns
        },
        "train_rows": int(len(x_train)),
        "test_rows": int(len(x_test)),
        "quality_model": model_comparison["selected_model"],
        "model_selection_metric": "lowest mean normalized MAE across targets",
        "model_comparison": model_comparison["candidates"],
        "anomaly_model": "IsolationForest",
        "targets": SCATIM_TARGET_COLUMNS,
        "named_defects": SCATIM_NAMED_DEFECTS,
        "named_defect_model": "rule_based_process_quality_risk",
        "mae": {
            column: float(mean_absolute_error(y_test[column], predictions[column]))
            for column in SCATIM_TARGET_COLUMNS
        },
        "r2": {
            column: float(r2_score(y_test[column], predictions[column]))
            for column in SCATIM_TARGET_COLUMNS
        },
        "per_dataset": _per_dataset_metrics(
            table=table,
            y_test=y_test,
            predictions=predictions,
        ),
        "per_part_family": _per_part_family_metrics(
            table=table,
            y_test=y_test,
            predictions=predictions,
        ),
        "leave_one_dataset_out": _leave_one_dataset_out_metrics(features, targets, table),
        "setpoint_ranges": {
            column: {"min": value[0], "max": value[1]}
            for column, value in get_setpoint_ranges().items()
        },
        "quality_targets": quality_targets,
        "target_error_baselines": {
            column: {
                "mae": float(mean_absolute_error(y_test[column], predictions[column])),
                "std": float((y_test[column] - predictions[column]).std()),
            }
            for column in SCATIM_TARGET_COLUMNS
        },
        "anomaly_score_range": {
            "min": float(anomaly_scores.min()),
            "max": float(anomaly_scores.max()),
        },
    }

    joblib.dump(quality_model, artifact_dir / "quality_model.joblib", compress=3)
    joblib.dump(anomaly_model, artifact_dir / "anomaly_model.joblib", compress=3)
    (artifact_dir / "feature_columns.json").write_text(
        json.dumps(list(features.columns), indent=2),
        encoding="utf-8",
    )
    (artifact_dir / "metrics.json").write_text(
        json.dumps(metrics, indent=2),
        encoding="utf-8",
    )
    return metrics


def _select_quality_model(
    x_train: pd.DataFrame,
    x_test: pd.DataFrame,
    y_train: pd.DataFrame,
    y_test: pd.DataFrame,
) -> tuple[Pipeline, dict[str, object]]:
    candidates = {
        "ExtraTreesRegressor": Pipeline(
            steps=[
                ("imputer", SimpleImputer(strategy="median")),
                (
                    "model",
                    ExtraTreesRegressor(
                        n_estimators=250,
                        min_samples_leaf=1,
                        random_state=42,
                        n_jobs=1,
                    ),
                ),
            ]
        ),
        "RandomForestRegressor": Pipeline(
            steps=[
                ("imputer", SimpleImputer(strategy="median")),
                (
                    "model",
                    RandomForestRegressor(
                        n_estimators=200,
                        min_samples_leaf=1,
                        random_state=42,
                        n_jobs=1,
                    ),
                ),
            ]
        ),
        "GradientBoostingRegressor": Pipeline(
            steps=[
                ("imputer", SimpleImputer(strategy="median")),
                (
                    "model",
                    MultiOutputRegressor(
                        GradientBoostingRegressor(
                            n_estimators=200,
                            learning_rate=0.04,
                            max_depth=4,
                            random_state=42,
                        )
                    ),
                ),
            ]
        ),
    }

    comparison = {}
    best_name = ""
    best_score = float("inf")
    best_model: Pipeline | None = None
    for name, model in candidates.items():
        model.fit(x_train, y_train)
        predictions = pd.DataFrame(model.predict(x_test), columns=SCATIM_TARGET_COLUMNS, index=y_test.index)
        target_scores = {
            column: float(mean_absolute_error(y_test[column], predictions[column]) / max(float(y_train[column].std()), 1e-9))
            for column in SCATIM_TARGET_COLUMNS
        }
        score = float(sum(target_scores.values()) / len(target_scores))
        comparison[name] = {
            "selection_score": score,
            "mae": {
                column: float(mean_absolute_error(y_test[column], predictions[column]))
                for column in SCATIM_TARGET_COLUMNS
            },
            "r2": {
                column: float(r2_score(y_test[column], predictions[column]))
                for column in SCATIM_TARGET_COLUMNS
            },
        }
        if score < best_score:
            best_name = name
            best_score = score
            best_model = model

    if best_model is None:
        raise RuntimeError("No SCATIM quality model candidate was trained.")
    return best_model, {
        "selected_model": best_name,
        "candidates": comparison,
    }


def _per_dataset_metrics(
    table: pd.DataFrame,
    y_test: pd.DataFrame,
    predictions: pd.DataFrame,
) -> dict[str, dict[str, dict[str, float]]]:
    metrics: dict[str, dict[str, dict[str, float]]] = {}
    if "dataset" not in table:
        return metrics
    dataset_values = table.loc[y_test.index, "dataset"]
    for dataset_value in sorted(dataset_values.dropna().unique()):
        mask = dataset_values == dataset_value
        dataset_key = str(int(dataset_value))
        metrics[dataset_key] = {
            column: {
                "mae": float(mean_absolute_error(y_test.loc[mask, column], predictions.loc[mask, column])),
                "r2": float(r2_score(y_test.loc[mask, column], predictions.loc[mask, column])),
                "rows": int(mask.sum()),
            }
            for column in SCATIM_TARGET_COLUMNS
        }
    return metrics


def _per_part_family_metrics(
    table: pd.DataFrame,
    y_test: pd.DataFrame,
    predictions: pd.DataFrame,
) -> dict[str, dict[str, dict[str, float]]]:
    metrics: dict[str, dict[str, dict[str, float]]] = {}
    if "dataset" not in table:
        return metrics
    family_values = table.loc[y_test.index, "dataset"].map(SCATIM_DATASET_PART_FAMILIES).fillna("unknown")
    for family in sorted(family_values.unique()):
        mask = family_values == family
        metrics[str(family)] = {
            column: {
                "mae": float(mean_absolute_error(y_test.loc[mask, column], predictions.loc[mask, column])),
                "r2": float(r2_score(y_test.loc[mask, column], predictions.loc[mask, column])),
                "rows": int(mask.sum()),
            }
            for column in SCATIM_TARGET_COLUMNS
        }
    return metrics


def _leave_one_dataset_out_metrics(
    features: pd.DataFrame,
    targets: pd.DataFrame,
    table: pd.DataFrame,
) -> dict[str, dict[str, dict[str, float]]]:
    results: dict[str, dict[str, dict[str, float]]] = {}
    if "dataset" not in table:
        return results
    for dataset_value in sorted(table["dataset"].dropna().unique()):
        train_mask = table["dataset"] != dataset_value
        test_mask = table["dataset"] == dataset_value
        if int(train_mask.sum()) == 0 or int(test_mask.sum()) < 2:
            continue
        model = Pipeline(
            steps=[
                ("imputer", SimpleImputer(strategy="median")),
                (
                    "model",
                    ExtraTreesRegressor(
                        n_estimators=120,
                        min_samples_leaf=1,
                        random_state=42,
                        n_jobs=1,
                    ),
                ),
            ]
        )
        model.fit(features.loc[train_mask], targets.loc[train_mask])
        predictions = pd.DataFrame(
            model.predict(features.loc[test_mask]),
            columns=SCATIM_TARGET_COLUMNS,
            index=targets.loc[test_mask].index,
        )
        dataset_key = str(int(dataset_value))
        results[dataset_key] = {
            column: {
                "mae": float(mean_absolute_error(targets.loc[test_mask, column], predictions[column])),
                "r2": float(r2_score(targets.loc[test_mask, column], predictions[column])),
                "rows": int(test_mask.sum()),
            }
            for column in SCATIM_TARGET_COLUMNS
        }
    return results


def predict_scatim_settings(
    current: dict[str, object],
    artifact_dir: Path = SCATIM_ARTIFACT_DIR,
) -> dict[str, object]:
    quality_model = joblib.load(artifact_dir / "quality_model.joblib")
    anomaly_model = joblib.load(artifact_dir / "anomaly_model.joblib")
    metrics = json.loads((artifact_dir / "metrics.json").read_text(encoding="utf-8"))

    candidate_frame = _prepare_feature_frame([current], metrics)
    quality_predictions = pd.DataFrame(
        quality_model.predict(candidate_frame),
        columns=SCATIM_TARGET_COLUMNS,
    )
    anomaly_score = float(anomaly_model.decision_function(candidate_frame)[0])
    anomaly_flag = int(anomaly_model.predict(candidate_frame)[0]) == -1
    prediction = {
        **current,
        "quality_predictions": {
            column: float(quality_predictions.iloc[0][column])
            for column in SCATIM_TARGET_COLUMNS
        },
        "anomaly_score": anomaly_score,
        "anomaly_flag": anomaly_flag,
        "anomaly_risk": _anomaly_risk(anomaly_score, metrics["anomaly_score_range"]),
    }
    prediction["quality_deviation"] = _summarize_quality_deviation(
        prediction,
        metrics["quality_targets"],
    )
    prediction["prediction_uncertainty"] = _prediction_uncertainty(
        candidate_frame.iloc[0].to_dict(),
        metrics,
    )
    prediction["named_defect_risks"] = _named_defect_probabilities(
        prediction,
        metrics=metrics,
        anomaly_risk=prediction["anomaly_risk"],
    )
    prediction["defects"] = _infer_defects(
        prediction["quality_deviation"],
        anomaly_flag=anomaly_flag,
        anomaly_risk=prediction["anomaly_risk"],
        named_defect_risks=prediction["named_defect_risks"],
    )
    prediction["anomaly"] = {
        "has_anomaly": anomaly_flag,
        "risk_score": prediction["anomaly_risk"],
    }
    return prediction


def recommend_scatim_settings(
    current: dict[str, object],
    artifact_dir: Path = SCATIM_ARTIFACT_DIR,
    step_fraction: float = 0.1,
    random_candidates: int = 250,
    max_changed_parameters: int = 3,
) -> dict[str, object]:
    prediction = predict_scatim_settings(current, artifact_dir=artifact_dir)
    quality_model = joblib.load(artifact_dir / "quality_model.joblib")
    anomaly_model = joblib.load(artifact_dir / "anomaly_model.joblib")
    metrics = json.loads((artifact_dir / "metrics.json").read_text(encoding="utf-8"))
    ranges = get_setpoint_ranges()

    raw_candidates = pd.DataFrame(
        _build_candidate_rows(
            current=current,
            ranges=ranges,
            step_fraction=step_fraction,
            random_candidates=random_candidates,
            max_changed_parameters=max_changed_parameters,
        )
    ).drop_duplicates()
    candidate_frame = _prepare_feature_frame(raw_candidates.to_dict(orient="records"), metrics)

    scored = _score_candidates(
        candidate_frame=candidate_frame,
        quality_model=quality_model,
        anomaly_model=anomaly_model,
        current=current,
        ranges=ranges,
        metrics=metrics,
    )

    best_index = int(scored["score"].idxmax())
    baseline = scored.iloc[0].to_dict()
    best = scored.iloc[best_index].to_dict()
    baseline["changes"] = _summarize_parameter_changes(current, baseline)
    best["changes"] = _summarize_parameter_changes(current, best)

    return {
        "prediction": prediction,
        "baseline": baseline,
        "best": best,
        "candidates": scored.sort_values("score", ascending=False).head(10).to_dict(orient="records"),
        "score_explanation": {
            "higher_is_better": True,
            "quality_target_weights": {
                dataset_key: {
                    target: float(rules["weight"])
                    for target, rules in dataset_config.items()
                }
                for dataset_key, dataset_config in metrics["quality_targets"].items()
            },
            "change_penalty_weight": 0.08,
            "named_defects": SCATIM_NAMED_DEFECTS,
            "named_defect_method": "rule-based SCATIM process/quality risk, not trained labels",
            "confidence_method": "feature range coverage plus held-out target error baselines",
        },
    }


def _build_candidate_rows(
    current: dict[str, object],
    ranges: dict[str, tuple[float, float]],
    step_fraction: float,
    random_candidates: int,
    max_changed_parameters: int,
) -> list[dict[str, object]]:
    candidates = [_candidate_row(current)]
    for parameter, (low, high) in ranges.items():
        if parameter not in current:
            continue
        current_value = float(current[parameter])
        step = (high - low) * step_fraction
        for direction in (-1, 1):
            candidate = dict(current)
            candidate[parameter] = min(high, max(low, current_value + direction * step))
            candidates.append(_candidate_row(candidate))

    adjustable = [parameter for parameter in SCATIM_CONTROLLABLE_PARAMETERS if parameter in current and parameter in ranges]
    rng = random.Random(42)
    for _ in range(random_candidates):
        candidate = dict(current)
        changed = rng.sample(adjustable, k=rng.randint(1, min(max_changed_parameters, len(adjustable))))
        for parameter in changed:
            low, high = ranges[parameter]
            if rng.random() < 0.65:
                current_value = float(current[parameter])
                step = (high - low) * step_fraction * rng.uniform(0.25, 1.5)
                direction = -1 if rng.random() < 0.5 else 1
                candidate[parameter] = min(high, max(low, current_value + direction * step))
            else:
                candidate[parameter] = rng.uniform(low, high)
        candidates.append(_candidate_row(candidate))
    return candidates


def _score_candidates(
    candidate_frame: pd.DataFrame,
    quality_model: Pipeline,
    anomaly_model: Pipeline,
    current: dict[str, object],
    ranges: dict[str, tuple[float, float]],
    metrics: dict[str, object],
) -> pd.DataFrame:
    quality_predictions = pd.DataFrame(
        quality_model.predict(candidate_frame),
        columns=SCATIM_TARGET_COLUMNS,
        index=candidate_frame.index,
    )
    anomaly_scores = anomaly_model.decision_function(candidate_frame)
    scored = candidate_frame.copy()
    for column in SCATIM_TARGET_COLUMNS:
        scored[f"{column}_predicted"] = quality_predictions[column]
    scored["anomaly_score"] = anomaly_scores
    scored["anomaly_flag"] = anomaly_model.predict(candidate_frame) == -1
    scored["quality_penalty"] = _quality_penalty(scored, metrics["quality_targets"])
    scored["anomaly_penalty"] = _anomaly_penalty(scored, metrics["anomaly_score_range"])
    scored["change_penalty"] = _change_penalty(scored, current, ranges)
    scored["named_defect_penalty"] = 0.0
    named_defect_risks = []
    predicted_defects = []
    for row in scored.to_dict(orient="records"):
        anomaly_risk = _anomaly_risk(float(row["anomaly_score"]), metrics["anomaly_score_range"])
        risks = _named_defect_probabilities(row, metrics=metrics, anomaly_risk=anomaly_risk)
        deviations = _summarize_quality_deviation(
            {
                "dataset": row.get("dataset", current.get("dataset", 1)),
                "quality_predictions": {
                    target: row[f"{target}_predicted"]
                    for target in SCATIM_TARGET_COLUMNS
                },
            },
            metrics["quality_targets"],
        )
        named_defect_risks.append(risks)
        predicted_defects.append(
            _infer_defects(
                deviations,
                anomaly_flag=bool(row["anomaly_flag"]),
                anomaly_risk=anomaly_risk,
                named_defect_risks=risks,
            )
        )
    scored["named_defect_penalty"] = [
        0.08 * max(risks.values()) if risks else 0.0
        for risks in named_defect_risks
    ]
    scored["score"] = (
        1.0
        - scored["quality_penalty"]
        - scored["anomaly_penalty"]
        - scored["change_penalty"]
        - scored["named_defect_penalty"]
    )
    scored["predicted_named_defect_risks"] = named_defect_risks
    scored["predicted_defects"] = predicted_defects
    return scored


def _quality_penalty(scored: pd.DataFrame, quality_targets: dict[str, dict[str, dict[str, float]]]) -> pd.Series:
    penalty = pd.Series(0.0, index=scored.index)
    for dataset_key, config in quality_targets.items():
        mask = scored.get("dataset", None) == int(dataset_key)
        if mask is None:
            continue
        for target, rules in config.items():
            predicted_column = f"{target}_predicted"
            if predicted_column not in scored:
                continue
            target_value = float(rules["target"])
            tolerance = float(rules["tolerance"])
            weight = float(rules["weight"])
            error = (scored.loc[mask, predicted_column] - target_value).abs()
            penalty.loc[mask] += weight * (error / tolerance).clip(upper=2.0) / 2.0
    return penalty


def _anomaly_penalty(scored: pd.DataFrame, anomaly_score_range: dict[str, float]) -> pd.Series:
    min_score = anomaly_score_range["min"]
    penalty = pd.Series(0.0, index=scored.index)
    if min_score >= 0:
        return penalty
    penalty_values = (-scored["anomaly_score"] / abs(min_score)).clip(lower=0, upper=1)
    return penalty_values


def _change_penalty(
    scored: pd.DataFrame,
    current: dict[str, object],
    ranges: dict[str, tuple[float, float]],
) -> pd.Series:
    penalty = pd.Series(0.0, index=scored.index)
    for parameter, (low, high) in ranges.items():
        if parameter not in scored or parameter not in current or high == low:
            continue
        penalty += (scored[parameter].astype(float) - float(current[parameter])).abs() / (high - low)
    return 0.08 * penalty / max(len(ranges), 1)


def _anomaly_risk(anomaly_score: float, anomaly_score_range: dict[str, float]) -> float:
    if anomaly_score >= 0:
        return 0.0
    min_score = anomaly_score_range["min"]
    if min_score >= 0:
        return 0.0
    return float(min(1.0, -anomaly_score / abs(min_score)))


def _summarize_quality_deviation(
    prediction: dict[str, object],
    quality_targets: dict[str, dict[str, dict[str, float]]],
) -> list[dict[str, object]]:
    dataset_key = str(int(prediction.get("dataset", 0)))
    config = quality_targets.get(dataset_key, {})
    issues: list[dict[str, object]] = []
    for target, rules in config.items():
        predicted_value = float(prediction["quality_predictions"][target])
        error = abs(predicted_value - float(rules["target"]))
        if error > float(rules["tolerance"]):
            issues.append(
                {
                    "target": target,
                    "predicted": predicted_value,
                    "goal": float(rules["target"]),
                    "tolerance": float(rules["tolerance"]),
                    "error": error,
                }
            )
    return issues


def _summarize_parameter_changes(
    current: dict[str, object],
    candidate: dict[str, object],
) -> list[dict[str, object]]:
    changes: list[dict[str, object]] = []
    for parameter, current_value in current.items():
        if parameter not in candidate:
            continue
        candidate_value = candidate[parameter]
        if candidate_value == current_value:
            continue
        try:
            delta = float(candidate_value) - float(current_value)
        except (TypeError, ValueError):
            delta = None
        changes.append(
            {
                "parameter": parameter,
                "from": current_value,
                "to": candidate_value,
                "delta": delta,
            }
        )
    return changes


def _prepare_feature_frame(rows: list[dict[str, object]], metrics: dict[str, object]) -> pd.DataFrame:
    feature_columns = list(metrics["feature_columns"])
    defaults = dict(metrics.get("feature_defaults", {}))
    normalized_rows: list[dict[str, object]] = []
    for row in rows:
        normalized = {}
        for column in feature_columns:
            normalized[column] = row.get(column, defaults.get(column))
        normalized_rows.append(normalized)
    return pd.DataFrame(normalized_rows, columns=feature_columns)


def _prediction_uncertainty(row: dict[str, object], metrics: dict[str, object]) -> dict[str, object]:
    setpoint_ranges = metrics.get("setpoint_ranges", {})
    out_of_range = []
    checked = 0
    for column, bounds in setpoint_ranges.items():
        if column not in row or row[column] is None or pd.isna(row[column]):
            continue
        checked += 1
        value = float(row[column])
        low = float(bounds["min"])
        high = float(bounds["max"])
        if value < low or value > high:
            out_of_range.append(
                {
                    "parameter": column,
                    "value": value,
                    "min": low,
                    "max": high,
                }
            )

    coverage = 1.0 if checked == 0 else 1.0 - (len(out_of_range) / checked)
    confidence = _clamp01(coverage)
    baseline_errors = metrics.get("target_error_baselines", {})
    expected_error = {
        target: {
            "mae": float(values.get("mae", 0.0)),
            "std": float(values.get("std", 0.0)),
        }
        for target, values in baseline_errors.items()
    }
    return {
        "confidence": confidence,
        "confidence_label": _confidence_label(confidence),
        "checked_setpoints": checked,
        "out_of_range": out_of_range,
        "expected_target_error": expected_error,
    }


def _confidence_label(confidence: float) -> str:
    if confidence >= 0.95:
        return "high"
    if confidence >= 0.8:
        return "medium"
    return "low"


def _infer_defects(
    quality_deviation: list[dict[str, object]],
    anomaly_flag: bool,
    anomaly_risk: float,
    named_defect_risks: dict[str, float] | None = None,
) -> list[dict[str, object]]:
    defects: list[dict[str, object]] = []
    named_defect_risks = named_defect_risks or {}
    for name, risk in named_defect_risks.items():
        if risk < 0.5:
            continue
        defects.append(
            {
                "name": name,
                "severity": _severity(risk),
                "target": "named_defect_risk",
                "predicted": float(risk),
                "goal": 0.0,
                "message": _named_defect_message(name),
            }
        )
    for issue in quality_deviation:
        target = str(issue["target"])
        defects.append(
            {
                "name": f"{target}_out_of_tolerance",
                "severity": _severity(float(issue["error"]) / float(issue["tolerance"])),
                "target": target,
                "predicted": float(issue["predicted"]),
                "goal": float(issue["goal"]),
                "message": f"Predicted {target} is outside learned tolerance.",
            }
        )
    if anomaly_flag or anomaly_risk >= 0.5:
        defects.append(
            {
                "name": "process_anomaly",
                "severity": _severity(anomaly_risk),
                "target": "process_window",
                "predicted": anomaly_risk,
                "goal": 0.0,
                "message": "Cycle settings are outside the learned SCATIM process window.",
            }
        )
    return defects


def _named_defect_probabilities(
    row: dict[str, object],
    metrics: dict[str, object],
    anomaly_risk: float,
) -> dict[str, float]:
    dataset_key = str(int(row.get("dataset", 0)))
    target_config = metrics["quality_targets"].get(dataset_key, {})
    setpoint_ranges = metrics.get("setpoint_ranges", {})

    weight_error = _signed_target_error(row, "weight", target_config)
    distance_error = _signed_target_error(row, "distance", target_config)
    high_temp = _average_normalized_position(row, setpoint_ranges, [f"zylinderheizzone_{index}" for index in range(1, 9)])
    mold_temp = _normalized_position(row, setpoint_ranges, "werkzeugheizkreis_1")
    injection_pressure = _normalized_position(row, setpoint_ranges, "maximaler_spritzdruck")
    transfer_pressure = _normalized_position(row, setpoint_ranges, "umschaltspritzdruck")
    cushion = _normalized_position(row, setpoint_ranges, "massepolster")
    injection_time = _normalized_position(row, setpoint_ranges, "einspritzzeit")
    dosing_time = _normalized_position(row, setpoint_ranges, "dosierzeit")

    dynamic_pressure = _dynamic_signal_strength(row, "injection_pressure")
    dynamic_flow = _dynamic_signal_strength(row, "injection_flow")
    cavity_pressure = _dynamic_signal_strength(row, "cavity_pressure")

    short_shot = _clamp01(
        0.35 * max(0.0, -weight_error)
        + 0.25 * max(0.0, -distance_error)
        + 0.15 * (1.0 - injection_pressure)
        + 0.15 * (1.0 - dynamic_flow)
        + 0.10 * anomaly_risk
    )
    flash = _clamp01(
        0.30 * max(0.0, weight_error)
        + 0.25 * max(0.0, distance_error)
        + 0.20 * max(injection_pressure, dynamic_pressure)
        + 0.15 * cavity_pressure
        + 0.10 * max(0.0, transfer_pressure - 0.5)
    )
    burn_mark = _clamp01(
        0.30 * high_temp
        + 0.20 * max(injection_pressure, dynamic_pressure)
        + 0.20 * (1.0 - injection_time)
        + 0.15 * max(0.0, dosing_time - 0.5)
        + 0.15 * anomaly_risk
    )
    sink_mark = _clamp01(
        0.30 * max(0.0, -weight_error)
        + 0.20 * (1.0 - transfer_pressure)
        + 0.20 * (1.0 - cavity_pressure)
        + 0.15 * max(0.0, mold_temp - 0.5)
        + 0.15 * max(0.0, cushion - 0.5)
    )
    return {
        "sink_mark": sink_mark,
        "burn_mark": burn_mark,
        "short_shot": short_shot,
        "flash": flash,
    }


def _signed_target_error(row: dict[str, object], target: str, target_config: dict[str, dict[str, float]]) -> float:
    rules = target_config.get(target)
    if not rules:
        return 0.0
    predicted = row.get(f"{target}_predicted", row.get(target))
    if predicted is None and "quality_predictions" in row:
        predicted = row["quality_predictions"].get(target)
    if predicted is None:
        return 0.0
    return _clamp01_signed((float(predicted) - float(rules["target"])) / max(float(rules["tolerance"]), 1e-9))


def _normalized_position(row: dict[str, object], ranges: dict[str, dict[str, float]], column: str) -> float:
    if column not in row or column not in ranges:
        return 0.5
    low = float(ranges[column]["min"])
    high = float(ranges[column]["max"])
    if high == low:
        return 0.5
    return _clamp01((float(row[column]) - low) / (high - low))


def _average_normalized_position(row: dict[str, object], ranges: dict[str, dict[str, float]], columns: list[str]) -> float:
    values = [_normalized_position(row, ranges, column) for column in columns if column in row]
    if not values:
        return 0.5
    return float(sum(values) / len(values))


def _dynamic_signal_strength(row: dict[str, object], prefix: str) -> float:
    values = [
        float(row[column])
        for column in [f"{prefix}_max", f"{prefix}_mean", f"{prefix}_area"]
        if column in row and row[column] is not None and pd.notna(row[column])
    ]
    if not values:
        return 0.5
    positive_values = [max(value, 0.0) for value in values]
    scale = max(max(positive_values), 1.0)
    return _clamp01(sum(value / scale for value in positive_values) / len(positive_values))


def _named_defect_message(name: str) -> str:
    messages = {
        "sink_mark": "Rule-based risk: low packing/cavity support or low mass may cause sink marks.",
        "burn_mark": "Rule-based risk: high heat, pressure, or fast filling may cause burn marks.",
        "short_shot": "Rule-based risk: low fill/flow or low predicted mass may cause a short shot.",
        "flash": "Rule-based risk: high pressure or overfill may cause flash.",
    }
    return messages.get(name, "Rule-based named defect risk.")


def _clamp01(value: float) -> float:
    return float(min(1.0, max(0.0, value)))


def _clamp01_signed(value: float) -> float:
    return float(min(1.0, max(-1.0, value)))


def _severity(value: float) -> str:
    if value >= 1.25:
        return "high"
    if value >= 0.75:
        return "medium"
    return "low"


def _candidate_row(values: dict[str, object]) -> dict[str, object]:
    return dict(values)
