
#pragma once

#include <string>
#include <vector>

namespace thermexis {

struct FDMResult {
    std::vector<double> temperatures;

    double minimumTemperature{};
    double maximumTemperature{};
    double averageTemperature{};

    double relativeResidual{};
    double executionTimeMs{};

    double hotHeatRateW{};
    double coldHeatRateW{};
    double heatBalanceErrorPercent{};

    int iterations{};
    int nx{};
    int ny{};
    int nz{};

    bool converged{};
};

class FDMSolver {
public:
    bool solve(
        double conductivity,
        double hotTemperature,
        double coldTemperature,
        double gridSpacingMm,
        FDMResult& result,
        const std::string& outputCSV
    );
};

} // namespace thermexis
