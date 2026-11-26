
import csv
import re
import subprocess
import time
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
RESULTS = ROOT / "results"
BENCHMARK_DIR = RESULTS / "performance_benchmark"

REPEATS = 3
SAMPLE_INTERVAL = 0.01
TIMEOUT_SECONDS = 300

# Keep FVM benchmarking limited because its current
# non-orthogonal correction implementation is expensive.
LEVELS = {
    "coarse": {
        "mesh": "results/convergence/coarse/l_shape_mesh.msh",
        "fdm_spacing": 10.0,
    },
    "medium": {
        "mesh": "results/convergence/medium/l_shape_mesh.msh",
        "fdm_spacing": 5.0,
    },
}

SOLVERS = ["FEM", "FVM", "FDM"]

FIELDS = [
    "solver", "level", "run",
    "status", "solver_time_ms", "wall_time_ms",
    "peak_sampled_rss_mb", "memory_sample_interval_ms",
    "min_temp", "max_temp", "avg_temp",
    "iterations", "residual",
    "hot_heat_w", "cold_heat_w",
    "heat_balance_error_percent",
    "output_csv",
]


def parse_output(output):
    metrics = {}

    for line in output.splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            metrics[key.strip()] = value.strip()

    return metrics


def build_command(solver, level, output_csv):
    config = LEVELS[level]

    if solver in ("FEM", "FVM"):
        executable = BUILD / f"THERMEXIS_{solver}.exe"
        mesh = ROOT / config["mesh"]

        return [
            str(executable),
            str(mesh),
            str(output_csv),
        ]

    executable = BUILD / "THERMEXIS_FDM.exe"

    return [
        str(executable),
        str(output_csv),
        str(config["fdm_spacing"]),
    ]


def run_and_measure(command):
    start = time.perf_counter()

    process = subprocess.Popen(
        command,
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    monitored = psutil.Process(process.pid)
    peak_rss = 0

    try:
        while process.poll() is None:
            try:
                rss = monitored.memory_info().rss
                peak_rss = max(peak_rss, rss)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass

            time.sleep(SAMPLE_INTERVAL)

        # Capture one final sample if the process still exists.
        try:
            peak_rss = max(
                peak_rss,
                monitored.memory_info().rss
            )
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass

        stdout, stderr = process.communicate(timeout=10)

    except Exception:
        process.kill()
        process.communicate()
        raise

    wall_time_ms = (time.perf_counter() - start) * 1000

    if process.returncode != 0:
        raise RuntimeError(
            f"Command failed:\n{' '.join(command)}\n"
            f"STDOUT:\n{stdout}\nSTDERR:\n{stderr}"
        )

    return stdout, wall_time_ms, peak_rss / (1024 * 1024)


def main():
    BENCHMARK_DIR.mkdir(parents=True, exist_ok=True)

    rows = []

    for level in LEVELS:
        for solver in SOLVERS:
            executable = BUILD / f"THERMEXIS_{solver}.exe"

            if not executable.exists():
                raise FileNotFoundError(
                    f"Missing executable: {executable}"
                )

            print("\n" + "=" * 55)
            print(f"{solver} | {level.upper()}")
            print("=" * 55)

            for run_number in range(1, REPEATS + 1):
                output_dir = (
                    BENCHMARK_DIR / level / solver.lower()
                )
                output_dir.mkdir(parents=True, exist_ok=True)

                output_csv = (
                    output_dir / f"run_{run_number}.csv"
                )

                command = build_command(
                    solver, level, output_csv
                )

                print(f"\nRun {run_number}/{REPEATS}")

                stdout, wall_ms, peak_mb = run_and_measure(
                    command
                )

                print(stdout)

                metrics = parse_output(stdout)

                if metrics.get("STATUS") != "SUCCESS":
                    raise RuntimeError(
                        f"{solver} {level} run "
                        f"{run_number} was not successful."
                    )

                row = {
                    "solver": solver,
                    "level": level,
                    "run": run_number,
                    "status": metrics.get("STATUS"),
                    "solver_time_ms": metrics.get("TIME_MS", ""),
                    "wall_time_ms": round(wall_ms, 4),
                    "peak_sampled_rss_mb": round(peak_mb, 3),
                    "memory_sample_interval_ms":
                        SAMPLE_INTERVAL * 1000,
                    "min_temp": metrics.get("MIN_TEMP", ""),
                    "max_temp": metrics.get("MAX_TEMP", ""),
                    "avg_temp": metrics.get("AVG_TEMP", ""),
                    "iterations": metrics.get("ITERATIONS", ""),
                    "residual": metrics.get("RESIDUAL", ""),
                    "hot_heat_w": metrics.get("HOT_HEAT_W", ""),
                    "cold_heat_w": metrics.get("COLD_HEAT_W", ""),
                    "heat_balance_error_percent":
                        metrics.get("HEAT_BALANCE_ERROR_PERCENT", ""),
                    "output_csv": str(output_csv.relative_to(ROOT)),
                }

                rows.append(row)

                print(
                    f"Wall time: {wall_ms:.2f} ms | "
                    f"Sampled peak RSS: {peak_mb:.2f} MB"
                )

    summary_file = BENCHMARK_DIR / "benchmark_runs.csv"

    with open(
        summary_file, "w", newline="", encoding="utf-8"
    ) as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)

    print("\n" + "=" * 55)
    print("PERFORMANCE BENCHMARK COMPLETED")
    print("=" * 55)
    print("Total runs:", len(rows))
    print("Summary:", summary_file)


if __name__ == "__main__":
    main()
