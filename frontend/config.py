
from pathlib import Path
import os

ROOT_DIR = Path(__file__).resolve().parents[1]
EXECUTABLE_SUFFIX = ".exe" if os.name == "nt" else ""
BUILD_DIR = ROOT_DIR / ("build" if os.name == "nt" else "build-linux")
RESULTS_DIR = ROOT_DIR / "results"
GEOMETRY_DIR = ROOT_DIR / "geometry"

MESH_FILE = GEOMETRY_DIR / "l_shape_mesh.msh"

SOLVERS = {
    "FEM": {
        "executable": BUILD_DIR / f"THERMEXIS_FEM{EXECUTABLE_SUFFIX}",
        "csv": RESULTS_DIR / "fem_temperature.csv",
        "description": "Finite Element Method",
        "color": "#38BDF8",
    },
    "FVM": {
        "executable": BUILD_DIR / f"THERMEXIS_FVM{EXECUTABLE_SUFFIX}",
        "csv": RESULTS_DIR / "fvm_temperature.csv",
        "description": "Finite Volume Method",
        "color": "#34D399",
    },
    "FDM": {
        "executable": BUILD_DIR / f"THERMEXIS_FDM{EXECUTABLE_SUFFIX}",
        "csv": RESULTS_DIR / "fdm_temperature.csv",
        "description": "Finite Difference Method",
        "color": "#C084FC",
    },
}

METADATA_DIR = RESULTS_DIR / "solver_metadata"

CONDUCTIVITY = 205.0
HOT_TEMPERATURE = 100.0
COLD_TEMPERATURE = 25.0
DEFAULT_GRID_SPACING_MM = 5.0
