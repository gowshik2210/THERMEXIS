
#include "fdm_solver.hpp"

#include <algorithm>
#include <cmath>
#include <iomanip>
#include <iostream>

int main() {
    std::cout << std::fixed << std::setprecision(8);

    std::cout << "THERMEXIS 3D FDM SOLVER TEST\n";
    std::cout << "============================\n";

    thermexis::FDMSolver fdm;
    thermexis::FDMResult result;

    const bool solved = fdm.solve(
        205.0,
        100.0,
        25.0,
        5.0,
        result,
        "results/fdm_temperature.csv"
    );

    if (!solved) {
        std::cout << "FDM solution       : FAIL\n";
        return 1;
    }

    std::cout << "\nFDM RESULTS\n";
    std::cout << "------------\n";

    std::cout << "Grid dimensions     : "
              << result.nx << " x "
              << result.ny << " x "
              << result.nz << "\n";

    std::cout << "Active cells        : "
              << result.temperatures.size() << "\n";

    std::cout << "Minimum temperature : "
              << result.minimumTemperature << " C\n";

    std::cout << "Maximum temperature : "
              << result.maximumTemperature << " C\n";

    std::cout << "Average temperature : "
              << result.averageTemperature << " C\n";

    std::cout << "CG iterations       : "
              << result.iterations << "\n";

    std::cout << "Relative residual   : "
              << result.relativeResidual << "\n";

    std::cout << "Execution time      : "
              << result.executionTimeMs << " ms\n";

    std::cout << "\nHEAT CONSERVATION\n";
    std::cout << "-----------------\n";

    std::cout << "Heat entering hot terminal : "
              << result.hotHeatRateW << " W\n";

    std::cout << "Heat leaving cold terminal : "
              << result.coldHeatRateW << " W\n";

    std::cout << "Heat balance error         : "
              << result.heatBalanceErrorPercent << " %\n";

    const bool finiteCheck =
        std::all_of(
            result.temperatures.begin(),
            result.temperatures.end(),
            [](double value) {
                return std::isfinite(value);
            }
        );

    const bool rangeCheck =
        result.minimumTemperature >= 25.0 - 1e-6 &&
        result.maximumTemperature <= 100.0 + 1e-6;

    const bool sizeCheck =
        result.temperatures.size() == 1200;

    const bool residualCheck =
        result.relativeResidual <= 1e-8;

    const bool conservationCheck =
        result.hotHeatRateW > 0.0 &&
        result.coldHeatRateW > 0.0 &&
        result.heatBalanceErrorPercent <= 1e-5;

    std::cout << "\nVALIDATION\n";
    std::cout << "----------\n";

    std::cout << "Finite temperatures : "
              << (finiteCheck ? "PASS" : "FAIL") << "\n";

    std::cout << "Temperature range  : "
              << (rangeCheck ? "PASS" : "FAIL") << "\n";

    std::cout << "Cell count          : "
              << (sizeCheck ? "PASS" : "FAIL") << "\n";

    std::cout << "Residual check      : "
              << (residualCheck ? "PASS" : "FAIL") << "\n";

    std::cout << "Heat conservation   : "
              << (conservationCheck ? "PASS" : "FAIL") << "\n";

    const bool passed =
        result.converged &&
        finiteCheck &&
        rangeCheck &&
        sizeCheck &&
        residualCheck &&
        conservationCheck;

    std::cout << "\nOVERALL STATUS: "
              << (passed ? "PASS" : "FAIL") << "\n";

    std::cout << "CSV: results/fdm_temperature.csv\n";

    return passed ? 0 : 1;
}
