# Injection Molding Digital Twin

This workspace now uses the SCATIM injection-molding dataset as the active machine profile for the first digital-twin model.

The current implementation focuses on the data-driven core:

- validates SCATIM data compatibility before training
- normalizes dataset1 `distanceA` and dataset3 `distanceB` into one `distance` target
- loads dataset2 H5 scalar cycles and normalizes `GE-GE002*` into the same `distance` target
- compresses dataset2 pressure/flow/cavity-pressure time-series into dynamic features
- compresses dataset1 and dataset3 pressure/flow CSV time-series into the same dynamic feature style
- trains a quality predictor for molded part `weight` and `distance`
- trains an anomaly detector for the learned SCATIM process window
- estimates named defect risks for `sink_mark`, `burn_mark`, `short_shot`, and `flash` with rule-based process/quality logic
- reports prediction confidence and out-of-range setpoint warnings
- recommends parameter changes that improve quality while penalizing unnecessary movement
- returns Unity-ready predictions, parameter changes, anomaly state, and inferred defect flags

## Dataset

The active dataset is `scatimdata`:

- `dataset1/ds1_scalar_and_quality.csv`: scalar machine values, `weight`, and `distanceA`
- `dataset3/ds3_scalar_and_quality.csv`: scalar machine values, `weight`, and `distanceB`
- matching injection pressure and flow time-series CSV files for later dynamic features
- `dataset2/dynamic_data_versuch_large.h5`: scalar cycle table plus injection pressure, injection flow, and cavity pressure curves

Older Foxconn and ProBayes assets have been moved under `_archived_non_scatim/` so the active workspace is focused on SCATIM.

## Quick Start

```powershell
python -m src.digital_twin.cli compatibility
python -m src.digital_twin.cli summarize
python -m src.digital_twin.cli train
python -m src.digital_twin.cli recommend-scatim --input-file examples\scatim_current_cycle.json
streamlit run src\digital_twin\dashboard.py
uvicorn src.digital_twin.api:app --reload
```

SCATIM training writes outputs to `artifacts/scatim/`:

- `quality_model.joblib`
- `anomaly_model.joblib`
- `feature_columns.json`
- `metrics.json`

## Unity API

Use the SCATIM default endpoints:

- `GET /schema`
- `GET /summary`
- `GET /compatibility/scatim`
- `GET /cycles/{dataset}/{cycle_counter}/timeseries`
- `POST /predict`
- `POST /recommend`

Request body:

```json
{
  "values": {
    "dataset": 3,
    "cycle_time": 57.0,
    "staudruck_ist": 3.0,
    "umschaltvolumen": 37.9,
    "maximaler_spritzdruck": 900.0,
    "umschaltspritzdruck": 680.0,
    "einspritzzeit": 1.5,
    "massepolster": 14.0,
    "dosierzeit": 6.0,
    "zylinderheizzone_1": 239.7,
    "zylinderheizzone_2": 249.7,
    "zylinderheizzone_3": 249.9,
    "zylinderheizzone_4": 259.9,
    "zylinderheizzone_5": 260.0,
    "zylinderheizzone_6": 265.0,
    "zylinderheizzone_7": 264.9,
    "zylinderheizzone_8": 269.9,
    "werkzeugheizkreis_1": 273.8
  }
}
```

For dataset2, Unity may also send dynamic feature summaries such as:

- `injection_pressure_max`, `injection_pressure_mean`, `injection_pressure_std`, `injection_pressure_area`, `injection_pressure_final`
- `injection_flow_max`, `injection_flow_mean`, `injection_flow_std`, `injection_flow_area`, `injection_flow_final`
- `cavity_pressure_max`, `cavity_pressure_mean`, `cavity_pressure_std`, `cavity_pressure_area`, `cavity_pressure_final`

Additional optional dynamic features are supported for each prefix:

- `peak_time`
- `range`
- `rise_slope`
- `active_duration`

For cycle playback, Unity can request the raw timestamped curves for one real recorded cycle:

```http
GET http://localhost:8000/cycles/1/25136/timeseries
```

Dataset1 and dataset3 return `injection_pressure` and `injection_flow`. Dataset2 also returns `cavity_pressure`.

## Architecture

See `docs/UNITY_FLOW.md` for the Unity demonstration flow.

## Demo Flow

For a professor demo, use the SCATIM profile:

1. Load one cycle/setpoint row.
2. Show predicted `weight`, `distance`, anomaly risk, named defect risks, and inferred defect flags.
3. Run recommendation search.
4. Show the recommended setpoint changes and expected before/after quality.
5. In Unity, animate mold closing, injection, packing, cooling, mold opening, and ejection while the UI panels receive values from the Python API.
