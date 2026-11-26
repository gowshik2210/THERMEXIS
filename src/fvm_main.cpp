#include "fvm_solver.hpp"

#include <algorithm>
#include <cmath>
#include <filesystem>
#include <iomanip>
#include <iostream>
#include <string>

int main(int argc, char* argv[]) {
    const std::string meshPath =
        argc > 1 ? argv[1] : "geometry/l_shape_mesh.msh";

    const std::string outputCSV =
        argc > 2 ? argv[2] : "results/fvm_temperature.csv";

    try {
        std::filesystem::create_directories(
            std::filesystem::path(outputCSV).parent_path()
        );

        thermexis::Mesh mesh;
        thermexis::FVMSolver solver;
        thermexis::FVMResult result;

        if (!mesh.loadFromMsh(meshPath)) {
            std::cerr << "ERROR: Mesh loading failed\n";
            return 1;
        }

        const bool success = solver.solve(
            mesh, 205.0, 100.0, 25.0, result, outputCSV
        );

        if (!success || !result.converged) {
            std::cerr << "ERROR: FVM simulation failed\n";
            return 2;
        }

        const bool finiteCheck = std::all_of(
            result.temperatures.begin(),
            result.temperatures.end(),
            [](double value) { return std::isfinite(value); }
        );

        if (!finiteCheck) {
            std::cerr << "ERROR: Invalid FVM temperatures\n";
            return 3;
        }

        std::cout << std::fixed << std::setprecision(8);
        std::cout << "STATUS=SUCCESS\n";
        std::cout << "SOLVER=FVM\n";
        std::cout << "MIN_TEMP=" << result.minimumTemperature << '\n';
        std::cout << "MAX_TEMP=" << result.maximumTemperature << '\n';
        std::cout << "AVG_TEMP=" << result.averageTemperature << '\n';
        std::cout << "RESIDUAL=" << result.relativeResidual << '\n';
        std::cout << "ITERATIONS=" << result.iterations << '\n';
        std::cout << "TIME_MS=" << result.executionTimeMs << '\n';
        std::cout << "HOT_HEAT_W=" << result.hotHeatRateW << '\n';
        std::cout << "COLD_HEAT_W=" << result.coldHeatRateW << '\n';
        std::cout << "HEAT_BALANCE_ERROR_PERCENT="
                  << result.heatBalanceErrorPercent << '\n';
        std::cout << "CSV=" << outputCSV << '\n';

        return 0;
    }
    catch (const std::exception& error) {
        std::cerr << "ERROR: " << error.what() << '\n';
        return 4;
    }
}