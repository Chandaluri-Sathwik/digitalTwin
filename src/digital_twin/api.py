from __future__ import annotations

from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from .scatim_modeling import predict_scatim_settings, recommend_scatim_settings
from .scatim_pipeline import (
    get_scatim_cycle_timeseries,
    get_setpoint_ranges as get_scatim_setpoint_ranges,
    summarize_scatim,
    validate_scatim_compatibility,
)
from .schema import SCATIM_INPUT_SCHEMA

app = FastAPI(title="Injection Molding Digital Twin API")


class TwinRequest(BaseModel):
    values: dict[str, Any] = Field(..., description="Context and machine values for one part/cycle")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/schema/scatim")
def scatim_schema() -> dict[str, Any]:
    return {
        "context_columns": SCATIM_INPUT_SCHEMA.context_columns,
        "controllable_parameters": SCATIM_INPUT_SCHEMA.controllable_parameters,
        "dynamic_features": SCATIM_INPUT_SCHEMA.dynamic_features,
        "setpoint_ranges": get_scatim_setpoint_ranges(),
    }


@app.get("/schema")
def active_schema() -> dict[str, Any]:
    return scatim_schema()


@app.get("/summaries/scatim")
def scatim_summary() -> dict[str, Any]:
    return summarize_scatim().__dict__


@app.get("/compatibility/scatim")
def scatim_compatibility() -> dict[str, Any]:
    return validate_scatim_compatibility().__dict__


@app.get("/summary")
def active_summary() -> dict[str, Any]:
    return scatim_summary()


@app.get("/cycles/scatim/{dataset}/{cycle_counter}/timeseries")
def scatim_cycle_timeseries(dataset: int, cycle_counter: int) -> dict[str, Any]:
    try:
        return get_scatim_cycle_timeseries(dataset, cycle_counter)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/cycles/{dataset}/{cycle_counter}/timeseries")
def active_cycle_timeseries(dataset: int, cycle_counter: int) -> dict[str, Any]:
    return scatim_cycle_timeseries(dataset, cycle_counter)


@app.post("/predict/scatim")
def predict_scatim(request: TwinRequest) -> dict[str, Any]:
    return predict_scatim_settings(request.values)


@app.post("/predict")
def predict_active(request: TwinRequest) -> dict[str, Any]:
    return predict_scatim(request)


@app.post("/recommend/scatim")
def recommend_scatim(request: TwinRequest) -> dict[str, Any]:
    return recommend_scatim_settings(request.values)


@app.post("/recommend")
def recommend_active(request: TwinRequest) -> dict[str, Any]:
    return recommend_scatim(request)
