from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import h5py
import numpy as np
import pandas as pd

from .config import SCATIM_DATA_DIR

SCATIM_DATASETS = ["dataset1", "dataset2", "dataset3"]
SCATIM_SCALAR_FILE_TEMPLATE = "ds{n}_scalar_and_quality.csv"
SCATIM_TARGET_COLUMN = "distance"
SCATIM_TARGET_COLUMNS = ["weight", SCATIM_TARGET_COLUMN]
SCATIM_DATASET2_FILE = "dynamic_data_versuch_large.h5"
SCATIM_DATASET2_COLUMN_MAP = {
    "Max. Spritzdruck": "maximaler_spritzdruck",
    "Umschaltspritzdruck": "umschaltspritzdruck",
    "Massepolster": "massepolster",
    "GE-GE002*": SCATIM_TARGET_COLUMN,
    "PT-PT002L*": "pt_pt002l",
    "GERADEHEIT-L*": "straightness_l",
    "Versuch": "experiment",
    "mittlerer Feuchtegehalt": "mean_moisture",
}
SCATIM_DYNAMIC_SIGNAL_GROUPS = {
    "Einspritzdruck": "injection_pressure",
    "Einspritzstrom": "injection_flow",
    "Werkzeuginnendruck": "cavity_pressure",
}
SCATIM_CSV_DYNAMIC_FILES = {
    "injection_pressure": "timeseries_injectionpressure.csv",
    "injection_flow": "timeseries_injectionflow.csv",
}
SCATIM_SIGNAL_STATS = [
    "max",
    "mean",
    "std",
    "area",
    "final",
    "peak_time",
    "range",
    "rise_slope",
    "active_duration",
]
SCATIM_DYNAMIC_FEATURES = [
    f"{prefix}_{stat}"
    for prefix in SCATIM_DYNAMIC_SIGNAL_GROUPS.values()
    for stat in SCATIM_SIGNAL_STATS
]
SCATIM_CONTROLLABLE_PARAMETERS = [
    "umschaltvolumen",
    "maximaler_spritzdruck",
    "umschaltspritzdruck",
    "einspritzzeit",
    "massepolster",
    "dosierzeit",
    "zylinderheizzone_1",
    "zylinderheizzone_2",
    "zylinderheizzone_3",
    "zylinderheizzone_4",
    "zylinderheizzone_5",
    "zylinderheizzone_6",
    "zylinderheizzone_7",
    "zylinderheizzone_8",
    "werkzeugheizkreis_1",
]
SCATIM_CONTEXT_COLUMNS = [
    "dataset",
    "cycle_counter",
    "cycle_time",
    "experiment",
    "mean_moisture",
    "oeil_temperatur_ist",
    "staudruck_ist",
]
SCATIM_RUNTIME_CONTEXT_COLUMNS = [
    column for column in SCATIM_CONTEXT_COLUMNS if column != "cycle_counter"
]


@dataclass(frozen=True)
class ScatimSummary:
    rows: int
    columns: int
    controllable_parameters: list[str]
    quality_targets: list[str]
    datasets: dict[str, int]
    setpoint_ranges: dict[str, dict[str, float | int]]


@dataclass(frozen=True)
class ScatimCompatibilityReport:
    compatible: bool
    usable_datasets: list[str]
    excluded_datasets: dict[str, str]
    rows: int
    feature_columns: list[str]
    runtime_feature_columns: list[str]
    target_columns: list[str]
    missing_required_columns: dict[str, list[str]]
    missing_optional_parameters: dict[str, list[str]]
    notes: list[str]


def get_scatim_cycle_timeseries(dataset: int, cycle_counter: int) -> dict:
    if dataset not in (1, 2, 3):
        raise ValueError(f"Unsupported SCATIM dataset: {dataset}")
    if dataset == 2:
        signals = _read_dataset2_cycle_timeseries(cycle_counter)
    else:
        signals = _read_csv_cycle_timeseries(f"dataset{dataset}", cycle_counter)

    if not signals:
        raise KeyError(f"Cycle {cycle_counter} was not found in dataset{dataset}")

    return {
        "dataset": dataset,
        "cycle_counter": cycle_counter,
        "signals": signals,
    }


def _read_scatim_dataset(dataset_name: str) -> pd.DataFrame:
    if dataset_name == "dataset2":
        return _read_scatim_dataset2()

    dataset_index = dataset_name[-1]
    path = SCATIM_DATA_DIR / dataset_name / SCATIM_SCALAR_FILE_TEMPLATE.format(n=dataset_index)
    df = pd.read_csv(path, sep=",", decimal=",", quotechar='"', engine="python")
    if dataset_name == "dataset1":
        df = df.rename(columns={"distanceA": SCATIM_TARGET_COLUMN})
    elif dataset_name == "dataset3":
        df = df.rename(columns={"distanceB": SCATIM_TARGET_COLUMN})
    df["dataset"] = int(dataset_index)
    df = df.merge(_read_csv_dynamic_features(dataset_name), on="cycle_counter", how="left")
    return df


def load_scatim_data() -> pd.DataFrame:
    return pd.concat(
        [_read_scatim_dataset(name) for name in SCATIM_DATASETS],
        ignore_index=True,
        copy=False,
    )


def summarize_scatim() -> ScatimSummary:
    df = load_scatim_data()
    available_setpoints = _available(df, SCATIM_CONTROLLABLE_PARAMETERS)
    return ScatimSummary(
        rows=len(df),
        columns=len(df.columns),
        controllable_parameters=available_setpoints,
        quality_targets=SCATIM_TARGET_COLUMNS,
        datasets={str(dataset): int(count) for dataset, count in df["dataset"].value_counts().to_dict().items()},
        setpoint_ranges={
            column: {
                "min": float(df[column].min()),
                "max": float(df[column].max()),
            }
            for column in available_setpoints
        },
    )


def build_scatim_table() -> pd.DataFrame:
    return load_scatim_data()


def split_scatim_features_targets(table: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    feature_columns = _available(table, SCATIM_RUNTIME_CONTEXT_COLUMNS + SCATIM_CONTROLLABLE_PARAMETERS + SCATIM_DYNAMIC_FEATURES)
    features = table[feature_columns].copy()
    targets = table[_available(table, SCATIM_TARGET_COLUMNS)].copy()
    return features, targets


def validate_scatim_compatibility() -> ScatimCompatibilityReport:
    missing_required_columns: dict[str, list[str]] = {}
    missing_optional_parameters: dict[str, list[str]] = {}
    usable_datasets: list[str] = []
    for dataset_name in SCATIM_DATASETS:
        df = _read_scatim_dataset(dataset_name)
        missing = _missing_required_columns(df)
        missing_required_columns[dataset_name] = missing
        missing_optional_parameters[dataset_name] = [
            column for column in SCATIM_CONTROLLABLE_PARAMETERS if column not in df.columns
        ]
        if not missing:
            usable_datasets.append(dataset_name)

    table = load_scatim_data()
    features, targets = split_scatim_features_targets(table)
    notes = [
        "dataset1 distanceA and dataset3 distanceB are normalized to the shared target name distance.",
        "dataset2 scalars are loaded from H5 and GE-GE002* is normalized to the shared distance target.",
        "dataset2 dynamic pressure/flow curves are compressed into max, mean, std, area, and final-value features.",
        "Named defects are rule-based engineering risk labels because SCATIM does not contain true named defect annotations.",
    ]
    return ScatimCompatibilityReport(
        compatible=bool(usable_datasets) and targets.shape[1] == len(SCATIM_TARGET_COLUMNS),
        usable_datasets=usable_datasets,
        excluded_datasets={},
        rows=int(len(table)),
        feature_columns=list(features.columns),
        runtime_feature_columns=list(features.columns),
        target_columns=list(targets.columns),
        missing_required_columns=missing_required_columns,
        missing_optional_parameters=missing_optional_parameters,
        notes=notes,
    )


def get_setpoint_ranges() -> dict[str, tuple[float, float]]:
    df = load_scatim_data()
    return {
        column: (float(df[column].min()), float(df[column].max()))
        for column in _available(df, SCATIM_CONTROLLABLE_PARAMETERS)
    }


def get_quality_target_config() -> dict[str, dict[str, dict[str, float]]]:
    df = load_scatim_data()
    config: dict[str, dict[str, dict[str, float]]] = {}
    for dataset_value, group in df.groupby("dataset"):
        dataset_key = str(int(dataset_value))
        config[dataset_key] = {}
        for target in SCATIM_TARGET_COLUMNS:
            values = group[target].astype(float)
            target_mean = float(values.mean())
            tolerance = float(max(values.std() * 1.5, abs(target_mean) * 0.02, 1.0))
            config[dataset_key][target] = {
                "target": target_mean,
                "tolerance": tolerance,
                "weight": 0.5,
            }
    return config


def _available(df: pd.DataFrame, columns: list[str]) -> list[str]:
    return [column for column in columns if column in df.columns]


def _missing_required_columns(df: pd.DataFrame) -> list[str]:
    expected = SCATIM_TARGET_COLUMNS
    return [column for column in expected if column not in df.columns]


def _read_scatim_dataset2() -> pd.DataFrame:
    path = SCATIM_DATA_DIR / "dataset2" / SCATIM_DATASET2_FILE
    with h5py.File(path, "r") as h5_file:
        df = _read_h5_pandas_frame(h5_file, "scalars")
        dynamic_features = _read_dataset2_dynamic_features(h5_file)

    df = df.rename(columns=SCATIM_DATASET2_COLUMN_MAP)
    df["dataset"] = 2
    df = df.merge(dynamic_features, on="cycle_counter", how="left")
    return df


def _read_h5_pandas_frame(h5_file: h5py.File, group_name: str) -> pd.DataFrame:
    group = h5_file[group_name]
    blocks = []
    block_index = 0
    while f"block{block_index}_items" in group:
        columns = _decode_h5_strings(group[f"block{block_index}_items"][:])
        values = group[f"block{block_index}_values"][:]
        blocks.append(pd.DataFrame(values, columns=columns))
        block_index += 1
    return pd.concat(blocks, axis=1)


def _read_dataset2_dynamic_features(h5_file: h5py.File) -> pd.DataFrame:
    frames = []
    for group_name, prefix in SCATIM_DYNAMIC_SIGNAL_GROUPS.items():
        group = h5_file[group_name]
        columns = _decode_h5_strings(group["axis0"][:])
        values = group["block0_values"][:]
        time = values[:, 0]
        cycle_columns = columns[1:]
        cycle_values = values[:, 1:]
        cycles = [int(column.rsplit("_", 1)[-1]) for column in cycle_columns]
        frames.append(
            _summarize_timeseries_matrix(time=time, values=cycle_values, cycles=cycles, prefix=prefix)
        )

    dynamic_features = frames[0]
    for frame in frames[1:]:
        dynamic_features = dynamic_features.merge(frame, on="cycle_counter", how="outer")
    return dynamic_features


def _read_dataset2_cycle_timeseries(cycle_counter: int) -> dict[str, list[dict[str, float]]]:
    path = SCATIM_DATA_DIR / "dataset2" / SCATIM_DATASET2_FILE
    signals = {}
    with h5py.File(path, "r") as h5_file:
        for group_name, prefix in SCATIM_DYNAMIC_SIGNAL_GROUPS.items():
            group = h5_file[group_name]
            columns = _decode_h5_strings(group["axis0"][:])
            cycle_columns = columns[1:]
            cycle_column = next(
                (
                    column
                    for column in cycle_columns
                    if int(column.rsplit("_", 1)[-1]) == cycle_counter
                ),
                None,
            )
            if cycle_column is None:
                continue

            column_index = columns.index(cycle_column)
            time = group["block0_values"][:, 0].astype(float)
            signal = group["block0_values"][:, column_index].astype(float)
            signals[prefix] = _format_timeseries_signal(time, signal)
    return signals


def _decode_h5_strings(values) -> list[str]:
    return [
        value.decode("utf-8") if isinstance(value, bytes) else str(value)
        for value in values
    ]


def _read_csv_cycle_timeseries(dataset_name: str, cycle_counter: int) -> dict[str, list[dict[str, float]]]:
    dataset_index = dataset_name[-1]
    signals = {}
    for prefix, suffix in SCATIM_CSV_DYNAMIC_FILES.items():
        path = SCATIM_DATA_DIR / dataset_name / f"ds{dataset_index}_{suffix}"
        cycle_column = str(cycle_counter)
        columns = pd.read_csv(path, nrows=0).columns
        if cycle_column not in columns:
            continue

        raw = pd.read_csv(
            path,
            sep=",",
            decimal=",",
            quotechar='"',
            engine="python",
            usecols=["time", cycle_column],
        )
        time = raw["time"].astype(float).to_numpy()
        signal = raw[cycle_column].astype(float).to_numpy()
        signals[prefix] = _format_timeseries_signal(time, signal)
    return signals


def _read_csv_dynamic_features(dataset_name: str) -> pd.DataFrame:
    dataset_index = dataset_name[-1]
    frames = []
    for prefix, suffix in SCATIM_CSV_DYNAMIC_FILES.items():
        path = SCATIM_DATA_DIR / dataset_name / f"ds{dataset_index}_{suffix}"
        raw = pd.read_csv(path, sep=",", decimal=",", quotechar='"', engine="python")
        time = raw.iloc[:, 0].astype(float).to_numpy()
        values = raw.iloc[:, 1:].astype(float).to_numpy()
        cycles = [int(column) for column in raw.columns[1:]]
        frames.append(_summarize_timeseries_matrix(time=time, values=values, cycles=cycles, prefix=prefix))

    dynamic_features = frames[0]
    for frame in frames[1:]:
        dynamic_features = dynamic_features.merge(frame, on="cycle_counter", how="outer")
    return dynamic_features


def _format_timeseries_signal(time: np.ndarray, values: np.ndarray) -> list[dict[str, float]]:
    valid = ~(np.isnan(time) | np.isnan(values))
    return [
        {"time": float(t), "value": float(value)}
        for t, value in zip(time[valid], values[valid])
    ]


def _summarize_timeseries_matrix(time: np.ndarray, values: np.ndarray, cycles: list[int], prefix: str) -> pd.DataFrame:
    max_values = np.nanmax(values, axis=0)
    min_values = np.nanmin(values, axis=0)
    mean_values = np.nanmean(values, axis=0)
    peak_indices = np.nanargmax(values, axis=0)
    peak_times = time[peak_indices]
    ranges = max_values - min_values
    elapsed = max(float(time[-1] - time[0]), 1e-9)
    active_thresholds = min_values + 0.1 * ranges
    active_duration = np.nanmean(values > active_thresholds, axis=0) * elapsed
    rise_slope = (max_values - values[0, :]) / np.maximum(peak_times - time[0], 1e-9)
    return pd.DataFrame(
        {
            "cycle_counter": cycles,
            f"{prefix}_max": max_values,
            f"{prefix}_mean": mean_values,
            f"{prefix}_std": np.nanstd(values, axis=0),
            f"{prefix}_area": np.trapezoid(values, x=time, axis=0),
            f"{prefix}_final": values[-1, :],
            f"{prefix}_peak_time": peak_times,
            f"{prefix}_range": ranges,
            f"{prefix}_rise_slope": rise_slope,
            f"{prefix}_active_duration": active_duration,
        }
    )
