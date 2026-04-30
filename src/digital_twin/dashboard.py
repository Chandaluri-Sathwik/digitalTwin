from __future__ import annotations

import pandas as pd
import streamlit as st

from src.digital_twin.scatim_modeling import recommend_scatim_settings
from src.digital_twin.scatim_pipeline import SCATIM_CONTROLLABLE_PARAMETERS, get_setpoint_ranges


def main() -> None:
    st.set_page_config(page_title="Injection Molding Digital Twin", layout="wide")
    st.title("SCATIM Injection Molding Digital Twin")

    ranges = get_setpoint_ranges()
    st.sidebar.header("Cycle Context")
    values = {
        "dataset": st.sidebar.selectbox("SCATIM dataset", [1, 3]),
        "cycle_time": st.sidebar.number_input("Cycle time", value=55.0),
        "oeil_temperatur_ist": st.sidebar.number_input("Oil temperature actual", value=19.1),
        "staudruck_ist": st.sidebar.number_input("Back pressure actual", value=3.0),
    }

    st.sidebar.header("Machine Setpoints")
    for parameter in SCATIM_CONTROLLABLE_PARAMETERS:
        low, high = ranges[parameter]
        default = (low + high) / 2
        values[parameter] = st.sidebar.slider(parameter, low, high, default)

    result = recommend_scatim_settings(values)
    baseline = result["baseline"]
    best = result["best"]

    col1, col2, col3 = st.columns(3)
    col1.metric("Current anomaly risk", f"{result['prediction']['anomaly_risk']:.1%}")
    col2.metric("Predicted defects", len(result["prediction"]["defects"]))
    col3.metric("Confidence", result["prediction"]["prediction_uncertainty"]["confidence_label"].title())

    st.subheader("Recommended Setpoint Change")
    changes = []
    for parameter in SCATIM_CONTROLLABLE_PARAMETERS:
        if abs(float(best[parameter]) - float(baseline[parameter])) > 1e-9:
            changes.append(
                {
                    "parameter": parameter,
                    "current": baseline[parameter],
                    "recommended": best[parameter],
                }
            )
    st.dataframe(pd.DataFrame(changes), use_container_width=True)

    st.subheader("Predicted Quality")
    st.dataframe(
        pd.DataFrame(
            [
                {"target": "weight", "current": baseline["weight_predicted"], "recommended": best["weight_predicted"]},
                {"target": "distance", "current": baseline["distance_predicted"], "recommended": best["distance_predicted"]},
            ]
        ),
        use_container_width=True,
    )

    st.subheader("Defect Flags")
    st.dataframe(pd.DataFrame(result["prediction"]["defects"]), use_container_width=True)

    st.subheader("Named Defect Risk")
    st.dataframe(
        pd.DataFrame(
            [
                {"defect": defect, "risk": risk}
                for defect, risk in result["prediction"]["named_defect_risks"].items()
            ]
        ),
        use_container_width=True,
    )

    st.subheader("Prediction Confidence")
    uncertainty = result["prediction"]["prediction_uncertainty"]
    st.dataframe(
        pd.DataFrame(
            [
                {"item": "confidence", "value": uncertainty["confidence"]},
                {"item": "checked_setpoints", "value": uncertainty["checked_setpoints"]},
                {"item": "out_of_range_count", "value": len(uncertainty["out_of_range"])},
            ]
        ),
        use_container_width=True,
    )

    st.subheader("Top Candidate Settings")
    st.dataframe(pd.DataFrame(result["candidates"]), use_container_width=True)


if __name__ == "__main__":
    main()
