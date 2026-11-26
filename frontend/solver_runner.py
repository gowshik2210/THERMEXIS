
import json
import subprocess
from datetime import datetime, timezone

import pandas as pd

from config import (
    ROOT_DIR,
    RESULTS_DIR,
    METADATA_DIR,
    MESH_FILE,
    SOLVERS,
    DEFAULT_GRID_SPACING_MM,
)


REQUIRED_COLUMNS = {
    "FEM": [
        "NodeID", "X_mm", "Y_mm", "Z_mm", "Temperature_C"
    ],
    "FVM": [
        "CellID", "X_mm", "Y_mm", "Z_mm", "Temperature_C"
    ],
    "FDM": [
        "CellID", "X_mm", "Y_mm", "Z_mm", "Temperature_C"
    ],
}


def run_solver(solver_name, grid_spacing_mm=DEFAULT_GRID_SPACING_MM):

    solver_name = solver_name.upper()

    if solver_name not in SOLVERS:
        raise ValueError(f"Unknown solver: {solver_name}")

    settings = SOLVERS[solver_name]
    executable = settings["executable"]
    output_csv = settings["csv"]

    if not executable.exists():
        raise FileNotFoundError(
            f"{solver_name} executable not found: {executable}"
        )

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    METADATA_DIR.mkdir(parents=True, exist_ok=True)

    # Remove previous output before a new independent run.
    if output_csv.exists():
        output_csv.unlink()

    if solver_name in ("FEM", "FVM"):
        command = [
            str(executable),
            str(MESH_FILE.relative_to(ROOT_DIR)),
            str(output_csv.relative_to(ROOT_DIR)),
        ]
    else:
        command = [
            str(executable),
            str(output_csv.relative_to(ROOT_DIR)),
            str(grid_spacing_mm),
        ]

    completed = subprocess.run(
        command,
        cwd=str(ROOT_DIR),
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )

    if completed.returncode != 0:
        raise RuntimeError(
            f"{solver_name} execution failed.\n"
            f"Exit code: {completed.returncode}\n"
            f"STDOUT:\n{completed.stdout}\n"
            f"STDERR:\n{completed.stderr}"
        )

    if not output_csv.exists():
        raise RuntimeError(
            f"{solver_name} did not generate its expected CSV."
        )

    dataframe = pd.read_csv(output_csv)

    missing = [
        column
        for column in REQUIRED_COLUMNS[solver_name]
        if column not in dataframe.columns
    ]

    if missing:
        raise ValueError(
            f"{solver_name} CSV is missing columns: {missing}"
        )

    if dataframe.empty:
        raise ValueError(f"{solver_name} generated an empty CSV.")

    if not dataframe["Temperature_C"].map(
        lambda value: pd.notna(value) and abs(float(value)) != float("inf")
    ).all():
        raise ValueError(
            f"{solver_name} generated invalid temperature values."
        )

    metrics = {}

    for line in completed.stdout.splitlines():
        if "=" not in line:
            continue

        key, value = line.split("=", 1)

        try:
            metrics[key.strip()] = float(value.strip())
        except ValueError:
            metrics[key.strip()] = value.strip()

    metadata = {
        "solver": solver_name,
        "status": "SUCCESS",
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "csv_path": str(output_csv.relative_to(ROOT_DIR)),
        "grid_spacing_mm": (
            grid_spacing_mm if solver_name == "FDM" else None
        ),
        "row_count": int(len(dataframe)),
        "metrics": metrics,
    }

    metadata_path = METADATA_DIR / f"{solver_name.lower()}_metadata.json"

    metadata_path.write_text(
        json.dumps(metadata, indent=4),
        encoding="utf-8",
    )

    return {
        "solver": solver_name,
        "stdout": completed.stdout,
        "stderr": completed.stderr,
        "dataframe": dataframe,
        "metadata": metadata,
        "csv_path": output_csv,
    }


def load_solver_result(solver_name):

    solver_name = solver_name.upper()

    if solver_name not in SOLVERS:
        return None

    settings = SOLVERS[solver_name]
    metadata_path = (
        METADATA_DIR / f"{solver_name.lower()}_metadata.json"
    )

    if not settings["csv"].exists() or not metadata_path.exists():
        return None

    try:
        metadata = json.loads(
            metadata_path.read_text(encoding="utf-8")
        )

        dataframe = pd.read_csv(settings["csv"])

        if metadata.get("status") != "SUCCESS":
            return None

        if dataframe.empty:
            return None

        return {
            "metadata": metadata,
            "dataframe": dataframe,
        }

    except (OSError, ValueError, json.JSONDecodeError):
        return None
