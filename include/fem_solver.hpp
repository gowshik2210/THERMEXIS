
#pragma once

#include "mesh.hpp"

#include <string>
#include <vector>

namespace thermexis {

struct FEMResult {
    std::vector<double> temperatures;

    double minimumTemperature{};
    double maximumTemperature{};
    double averageTemperature{};
    double relativeResidual{};
    double executionTimeMs{};

    int iterations{};
    bool converged{};
};

class FEMSolver {
public:
    bool solve(
        const Mesh& mesh,
        double conductivity,
        double hotTemperature,
        double coldTemperature,
        FEMResult& result,
        const std::string& outputCSV
    );

private:
    bool assembleAndSolve(
        const Mesh& mesh,
        double conductivity,
        double hotTemperature,
        double coldTemperature,
        FEMResult& result
    );
};

}
