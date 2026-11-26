
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "results" / "convergence" / "solver_runs"
MESH_SUMMARY = ROOT / "results" / "convergence" / "mesh_summary.csv"
OUTPUT = ROOT / "results" / "convergence" / "solver_convergence.csv"

mesh_data = {}
with open(MESH_SUMMARY, newline="", encoding="utf-8") as f:
    for row in csv.DictReader(f):
        mesh_data[row["level"]] = row

files = {
    "coarse": {
        "FEM": "fem_temperature.csv",
        "FVM": "fvm_temperature.csv",
        "FDM": "fdm_10mm.csv",
    },
    "medium": {
        "FEM": "fem_temperature.csv",
        "FVM": "fvm_temperature.csv",
        "FDM": "fdm_5mm.csv",
    },
    "fine": {
        "FEM": "fem_temperature.csv",
        "FVM": "fvm_temperature.csv",
        "FDM": "fdm_2_5mm.csv",
    },
    "very_fine": {
        "FEM": "fem_temperature.csv",
    },
}

rows = []

for level, solvers in files.items():
    for solver, filename in solvers.items():
        path = RUNS / level / filename

        if not path.exists():
            print(f"MISSING: {solver} | {level}")
            continue

        with open(path, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            data = list(reader)

        mesh = mesh_data[level]

        rows.append({
            "solver": solver,
            "level": level,
            "mesh_nodes": mesh["nodes"],
            "tetrahedra": mesh["tetrahedra"],
            "csv_rows": len(data),
            "csv_path": str(path.relative_to(ROOT)),
            "status": "SAVED",
        })

OUTPUT.parent.mkdir(parents=True, exist_ok=True)

with open(OUTPUT, "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=rows[0].keys())
    writer.writeheader()
    writer.writerows(rows)

print(f"\nSUMMARY CREATED: {OUTPUT}")
print(f"TOTAL VALID DATASETS: {len(rows)}")
for row in rows:
    print(f'{row["solver"]:4} | {row["level"]:10} | {row["csv_rows"]} rows')
