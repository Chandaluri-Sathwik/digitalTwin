from __future__ import annotations

from dataclasses import dataclass

from .scatim_pipeline import SCATIM_CONTEXT_COLUMNS, SCATIM_CONTROLLABLE_PARAMETERS, SCATIM_DYNAMIC_FEATURES


@dataclass(frozen=True)
class ScatimInputSchema:
    context_columns: list[str]
    controllable_parameters: list[str]
    dynamic_features: list[str]


SCATIM_INPUT_SCHEMA = ScatimInputSchema(
    context_columns=SCATIM_CONTEXT_COLUMNS,
    controllable_parameters=SCATIM_CONTROLLABLE_PARAMETERS,
    dynamic_features=SCATIM_DYNAMIC_FEATURES,
)
