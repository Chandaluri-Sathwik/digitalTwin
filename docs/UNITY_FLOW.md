# Unity Demonstration Flow

Unity should act as the visual twin. Python remains the prediction and recommendation engine.

## Scene

Recommended first scene:

- injection molding machine
- mold halves
- screw/nozzle
- plastic flow visual
- finished part
- side panel with live values

## Cycle Animation

1. Mold closes.
2. Injection starts; highlight cylinder temperature, injection speed, and transfer volume.
3. Packing/holding starts; highlight holding pressure and holding time.
4. Cooling starts; highlight tool temperature and cooling time.
5. Mold opens.
6. Part ejects.
7. UI shows predicted quality.

## API Calls

Prediction:

```http
POST http://localhost:8000/predict
```

Raw cycle curves for animation:

```http
GET http://localhost:8000/cycles/1/25136/timeseries
```

Recommendation:

```http
POST http://localhost:8000/recommend
```

Payload:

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

## What To Show

- Current settings
- Current anomaly risk
- Named defect risk bars: sink mark, burn mark, short shot, and flash
- Inferred defect flags from named risk, quality tolerance breaches, and process anomaly state
- Predicted part weight
- Predicted distance
- Prediction confidence and out-of-range setpoint warnings
- Recommended settings
- Before/after score
- Timestamped injection pressure and injection flow curves for the selected cycle
- Timestamped cavity pressure too, when using dataset2

## Important Explanation

SCATIM does not contain true named defect labels. The current named defect output is an explainable rule-based risk layer for `sink_mark`, `burn_mark`, `short_shot`, and `flash`, using predicted quality, pressure/flow/cavity-pressure features, temperatures, and anomaly risk. Treat these as engineering warnings, not ground-truth trained defect classifiers.

Dataset2 can provide dynamic features from its H5 curves. If Unity has live curves, summarize each signal as `max`, `mean`, `std`, `area`, and `final`, using these prefixes:

- `injection_pressure`
- `injection_flow`
- `cavity_pressure`

The API also accepts richer curve features when available: `peak_time`, `range`, `rise_slope`, and `active_duration`. Unity can omit these fields; the model fills missing values from training medians.
