
import csv
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

BUILD = ROOT / "build"
CONVERGENCE = ROOT / "results" / "convergence"

LEVELS = ["coarse", "medium", "fine", "very_fine"]
SOLVERS = ["FEM", "FVM"]

summary = []

for solver in SOLVERS:
    executable = BUILD / f"THERMEXIS_{solver}.exe"

    for level in LEVELS:
        mesh = CONVERGENCE / level / "l_shape_mesh.msh"

        output_dir = CONVERGENCE / "solver_runs" / level
        output_dir.mkdir(parents=True, exist_ok=True)

        output_csv = output_dir / f"{solver.lower()}_temperature.csv"

        print("\n" + "=" * 55)
        print(f"{solver} | {level.upper()}")
        print("=" * 55)

        command = [
            str(executable),
            str(mesh.relative_to(ROOT)),
            str(output_csv.relative_to(ROOT)),
        ]

        completed = subprocess.run(
            command,
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=300,
        )

        print(completed.stdout)

        if completed.returncode != 0:
            print(completed.stderr)
            raise RuntimeError(
                f"{solver} failed on {level} mesh."
            )

        metrics = {}

        for line in completed.stdout.splitlines():
            if "=" in line:
                key, value = line.split("=", 1)
                metrics[key.strip()] = value.strip()

        summary.append({
            "solver": solver,
            "level": level,
            "mesh_nodes": "",
            "tetrahedra": "",
            "execution_time_ms": metrics.get("TIME_MS", ""),
            "minimum_temperature": metrics.get("MIN_TEMP", ""),
            "maximum_temperature": metrics.get("MAX_TEMP", ""),
            "average_temperature": metrics.get("AVG_TEMP", ""),
            "iterations": metrics.get("ITERATIONS", ""),
            "residual": metrics.get("RESIDUAL", ""),
            "csv_path": str(output_csv.relative_to(ROOT)),
            "status": metrics.get("STATUS", "UNKNOWN"),
        })

summary_path = CONVERGENCE / "solver_convergence.csv"

with open(summary_path, "w", newline="", encoding="utf-8") as file:
    writer = csv.DictWriter(
        file,
        fieldnames=summary[0].keys()
    )
    writer.writeheader()
    writer.writerows(summary)

print("\n" + "=" * 55)
print("FEM/FVM CONVERGENCE RUNS COMPLETED")
print("=" * 55)
print("Summary:", summary_path)
print("Total runs:", len(summary))
