
#include "fem_solver.hpp"

#include <algorithm>
#include <cmath>
#include <iostream>

int main() {
    thermexis::Mesh mesh;
    thermexis::FEMSolver fem;
    thermexis::FEMResult result;

    std::cout << "THERMEXIS 3D FEM SOLVER TEST\n";
    std::cout << "============================\n";

    if (!mesh.loadFromMsh("geometry/l_shape_mesh.msh")) {
        std::cerr << "Mesh loading failed.\n";
        return 1;
    }

    std::cout << "Mesh loading       : PASS\n";

    const bool success = fem.solve(
        mesh,
        205.0,  // Aluminium conductivity W/(m.K)
        100.0,  // Hot terminal temperature
        25.0,   // Cold terminal temperature
        result,
        "results/fem_temperature.csv"
    );

    if (!success) {
        std::cerr << "FEM SOLUTION: FAIL\n";
        return 1;
    }

    std::cout << "\nFEM RESULTS\n";
    std::cout << "------------\n";
    std::cout << "Minimum temperature : "
              << result.minimumTemperature << " C\n";

    std::cout << "Maximum temperature : "
              << result.maximumTemperature << " C\n";

    std::cout << "Average temperature : "
              << result.averageTemperature << " C\n";

    std::cout << "CG iterations       : "
              << result.iterations << '\n';

    std::cout << "Relative residual   : "
              << result.relativeResidual << '\n';

    std::cout << "Execution time      : "
              << result.executionTimeMs << " ms\n";

    std::cout << "\nVALIDATION\n";

    const bool finiteCheck =
        std::all_of(
            result.temperatures.begin(),
            result.temperatures.end(),
            [](double t) { return std::isfinite(t); }
        );

    const bool rangeCheck =
        result.minimumTemperature >= 25.0 - 1e-7 &&
        result.maximumTemperature <= 100.0 + 1e-7;

    const bool hotCheck =
        std::all_of(
            mesh.hotNodes.begin(),
            mesh.hotNodes.end(),
            [&](std::size_t id) {
                return std::abs(
                    result.temperatures[mesh.nodeIndex.at(id)] - 100.0
                ) < 1e-7;
            }
        );

    const bool coldCheck =
        std::all_of(
            mesh.coldNodes.begin(),
            mesh.coldNodes.end(),
            [&](std::size_t id) {
                return std::abs(
                    result.temperatures[mesh.nodeIndex.at(id)] - 25.0
                ) < 1e-7;
            }
        );

    std::cout << "Finite temperatures : "
              << (finiteCheck ? "PASS" : "FAIL") << '\n';

    std::cout << "Temperature range  : "
              << (rangeCheck ? "PASS" : "FAIL") << '\n';

    std::cout << "Hot boundary values: "
              << (hotCheck ? "PASS" : "FAIL") << '\n';

    std::cout << "Cold boundary values: "
              << (coldCheck ? "PASS" : "FAIL") << '\n';

    if (finiteCheck && rangeCheck && hotCheck && coldCheck) {
        std::cout << "\nOVERALL STATUS: PASS\n";
        std::cout << "CSV: results/fem_temperature.csv\n";
        return 0;
    }

    std::cout << "\nOVERALL STATUS: FAIL\n";
    return 1;
}
