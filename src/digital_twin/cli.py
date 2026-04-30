from __future__ import annotations

import argparse
import json
from pathlib import Path

from .scatim_modeling import recommend_scatim_settings, train_scatim_models
from .scatim_pipeline import summarize_scatim, validate_scatim_compatibility


def main() -> None:
    parser = argparse.ArgumentParser(description="Injection molding digital twin tools")
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("summarize", help="Summarize SCATIM dataset")
    subparsers.add_parser("compatibility", help="Check SCATIM data compatibility for the first model")
    subparsers.add_parser("train", help="Train SCATIM quality and anomaly models")
    recommend_parser = subparsers.add_parser(
        "recommend-scatim",
        help="Recommend SCATIM setpoint changes from a JSON object",
    )
    recommend_parser.add_argument(
        "--input",
        required=False,
        help="JSON object with current SCATIM values and dataset",
    )
    recommend_parser.add_argument(
        "--input-file",
        required=False,
        help="Path to a JSON file with current SCATIM values and dataset",
    )

    args = parser.parse_args()
    if args.command == "summarize":
        print(json.dumps(summarize_scatim().__dict__, indent=2))
    elif args.command == "compatibility":
        print(json.dumps(validate_scatim_compatibility().__dict__, indent=2))
    elif args.command == "train":
        print(json.dumps(train_scatim_models(), indent=2))
    elif args.command == "recommend-scatim":
        if args.input_file:
            payload = json.loads(Path(args.input_file).read_text(encoding="utf-8"))
        elif args.input:
            payload = json.loads(args.input)
        else:
            raise SystemExit("recommend-scatim requires --input or --input-file")
        print(json.dumps(recommend_scatim_settings(payload), indent=2))


if __name__ == "__main__":
    main()
