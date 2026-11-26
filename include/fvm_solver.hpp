
#pragma once

#include "mesh.hpp"

#include <string>
#include <vector>

namespace thermexis {

struct FVMResult {
    std::vector<double> temperatures;

    double minimumTemperature{};
    double maximumTemperature{};
    double averageTemperature{};

    double relativeResidual{};
    double executionTimeMs{};

    // Global heat conservation diagnostics.
    double hotHeatRateW{};
    double coldHeatRateW{};
    double heatBalanceErrorPercent{};

    int iterations{};
    bool converged{};
};

class FVMSolver {
public:
    bool solve(
        const Mesh& mesh,
        double conductivity,
        double hotTemperature,
        double coldTemperature,
        FVMResult& result,
        const std::string& outputCSV
    );

private:
    bool assembleAndSolve(
        const Mesh& mesh,
        double conductivity,
        double hotTemperature,
        double coldTemperature,
        FVMResult& result
    );
};

}
