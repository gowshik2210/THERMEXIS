# THERMEXIS – Advanced Thermal Simulation & Solver Analysis Platform

THERMEXIS is a thermal simulation platform that implements and compares three numerical methods for heat transfer analysis:

- **FEM** – Finite Element Method
- **FVM** – Finite Volume Method
- **FDM** – Finite Difference Method

The platform combines a C++17 computational backend with a Python Streamlit frontend to execute simulations, analyze temperature distributions, and compare solver performance.

## Features

- 3D L-shaped geometry and mesh-based thermal analysis.
- FEM, FVM and FDM solver implementations.
- Temperature distribution analysis.
- Solver convergence and accuracy comparisons.
- Heat balance and residual reporting.
- Performance benchmarking.
- CSV-based simulation result export.
- PDF report generation.

## Technology Stack

- C++17
- Python 3
- Streamlit
- CMake
- Ninja
- Eigen3
- Pandas
- NumPy
- Plotly
- Matplotlib
- ReportLab

## Project Structure

```text
THERMEXIS/
├── build-linux/       # Linux solver executables
├── docs/              # Technical documentation
├── frontend/          # Streamlit application
├── geometry/          # Geometry and mesh files
├── include/           # C++ header files
├── results/           # Simulation and analysis results
├── src/               # C++ solver implementations
├── tests/             # Solver validation tests
├── CMakeLists.txt
└── requirements.txt
