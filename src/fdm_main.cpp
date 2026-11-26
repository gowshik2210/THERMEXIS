#include "fdm_solver.hpp"

#include <algorithm>
#include <cmath>
#include <filesystem>
#include <iomanip>
#include <iostream>
#include <string>

int main(int argc, char* argv[]) {
    const std::string outputCSV =
        argc > 1 ? argv[1] : "results/fdm_temperature.csv";

    const double gridSpacingMm =
        argc > 2 ? std::stod(argv[2]) : 5.0;

    try {
        if (!std::isfinite(gridSpacingMm) || gridSpacingMm <= 0.0) {
            std::cerr << "ERROR: Invalid grid spacing\n";
            return 1;
        }

        std::filesystem::create_directories(
            std::filesystem::path(outputCSV).parent_path()
        );

        thermexis::FDMSolver solver;
        thermexis::FDMResult result;

        const bool success = solver.solve(
            205.0,
            100.0,
            25.0,
            gridSpacingMm,
            result,
            outputCSV
        );

        if (!success || !result.converged) {
            std::cerr << "ERROR: FDM simulation failed\n";
            return 2;
        }

        const bool finiteCheck = std::all_of(
            result.temperatures.begin(),
            result.temperatures.end(),
            [](double value) { return std::isfinite(value); }
        );

        if (!finiteCheck) {
            std::cerr << "ERROR: Invalid FDM temperatures\n";
            return 3;
        }

        std::cout << std::fixed << std::setprecision(8);
        std::cout << "STATUS=SUCCESS\n";
        std::cout << "SOLVER=FDM\n";
        std::cout << "MIN_TEMP=" << result.minimumTemperature << '\n';
        std::cout << "MAX_TEMP=" << result.maximumTemperature << '\n';
        std::cout << "AVG_TEMP=" << result.averageTemperature << '\n';
        std::cout << "RESIDUAL=" << result.relativeResidual << '\n';
        std::cout << "ITERATIONS=" << result.iterations << '\n';
        std::cout << "TIME_MS=" << result.executionTimeMs << '\n';
        std::cout << "NX=" << result.nx << '\n';
        std::cout << "NY=" << result.ny << '\n';
        std::cout << "NZ=" << result.nz << '\n';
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