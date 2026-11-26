
#include "fdm_solver.hpp"

#include <Eigen/Core>
#include <Eigen/Sparse>
#include <Eigen/IterativeLinearSolvers>

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <vector>

namespace thermexis {

namespace {

using SparseMatrix = Eigen::SparseMatrix<double>;
using Triplet = Eigen::Triplet<double>;

struct GridCell {
    int i{};
    int j{};
    int k{};

    double x{};
    double y{};
    double z{};
};

constexpr double LENGTH_MM = 100.0;
constexpr double WIDTH_MM = 100.0;
constexpr double THICKNESS_MM = 20.0;

constexpr double ARM_WIDTH_MM = 50.0;

int flatten(
    int i,
    int j,
    int k,
    int nx,
    int ny
) {
    return k * nx * ny + j * nx + i;
}

bool isInsideDomain(
    int i,
    int j,
    int nx,
    int ny
) {
    // L-shaped domain:
    // Horizontal arm OR vertical arm.
    const int halfX = nx / 2;
    const int halfY = ny / 2;

    return (j < halfY) || (i < halfX);
}

} // namespace

bool FDMSolver::solve(
    double conductivity,
    double hotTemperature,
    double coldTemperature,
    double gridSpacingMm,
    FDMResult& result,
    const std::string& outputCSV
) {
    const auto start =
        std::chrono::high_resolution_clock::now();

    result = FDMResult{};

    try {
        if (conductivity <= 0.0 ||
            hotTemperature <= coldTemperature ||
            gridSpacingMm <= 0.0) {
            std::cerr << "FDM ERROR: Invalid solver inputs.\n";
            return false;
        }

        // 1. Structured grid dimensions.
        const double nxValue = LENGTH_MM / gridSpacingMm;
        const double nyValue = WIDTH_MM / gridSpacingMm;
        const double nzValue = THICKNESS_MM / gridSpacingMm;

        if (std::abs(nxValue - std::round(nxValue)) > 1e-9 ||
            std::abs(nyValue - std::round(nyValue)) > 1e-9 ||
            std::abs(nzValue - std::round(nzValue)) > 1e-9) {
            std::cerr
                << "FDM ERROR: Grid spacing must divide "
                << "100 mm and 20 mm exactly.\n";
            return false;
        }

        const int nx = static_cast<int>(std::round(nxValue));
        const int ny = static_cast<int>(std::round(nyValue));
        const int nz = static_cast<int>(std::round(nzValue));

        result.nx = nx;
        result.ny = ny;
        result.nz = nz;

        if (nx < 2 || ny < 2 || nz < 1 ||
            nx % 2 != 0 || ny % 2 != 0) {
            std::cerr
                << "FDM ERROR: Grid requires even X/Y "
                << "cell counts and at least two cells per axis.\n";
            return false;
        }

        const double h = gridSpacingMm * 1e-3;
        const double faceArea = h * h;

        // 2. Create active cells inside the L-shaped domain.
        std::vector<int> cellToUnknown(
            static_cast<std::size_t>(nx * ny * nz),
            -1
        );

        std::vector<GridCell> cells;

        for (int k = 0; k < nz; ++k) {
            for (int j = 0; j < ny; ++j) {
                for (int i = 0; i < nx; ++i) {

                    if (!isInsideDomain(i, j, nx, ny)) {
                        continue;
                    }

                    GridCell cell;

                    cell.i = i;
                    cell.j = j;
                    cell.k = k;

                    cell.x = (i + 0.5) * gridSpacingMm;
                    cell.y = (j + 0.5) * gridSpacingMm;
                    cell.z = (k + 0.5) * gridSpacingMm;

                    const int index =
                        static_cast<int>(cells.size());

                    cellToUnknown[
                        static_cast<std::size_t>(
                            flatten(i, j, k, nx, ny)
                        )
                    ] = index;

                    cells.push_back(cell);
                }
            }
        }

        const int cellCount =
            static_cast<int>(cells.size());

        if (cellCount == 0) {
            std::cerr << "FDM ERROR: No active grid cells.\n";
            return false;
        }

        std::cout << "FDM grid dimensions : "
                  << nx << " x " << ny << " x " << nz << "\n";

        std::cout << "Active grid cells   : "
                  << cellCount << "\n";

        // 3. Assemble the 3D finite-difference system.
        std::vector<Triplet> triplets;

        Eigen::VectorXd rhs =
            Eigen::VectorXd::Zero(cellCount);

        std::vector<double> diagonal(
            static_cast<std::size_t>(cellCount),
            0.0
        );

        const std::array<std::array<int, 3>, 6> directions{{
            {{ 1,  0,  0}},
            {{-1,  0,  0}},
            {{ 0,  1,  0}},
            {{ 0, -1,  0}},
            {{ 0,  0,  1}},
            {{ 0,  0, -1}}
        }};

        const double internalConductance =
            conductivity * faceArea / h;

        const double boundaryConductance =
            conductivity * faceArea / (0.5 * h);

        std::vector<int> hotBoundaryCells;
        std::vector<int> coldBoundaryCells;

        for (int p = 0; p < cellCount; ++p) {
            const GridCell& cell =
                cells[static_cast<std::size_t>(p)];

            for (const auto& direction : directions) {
                const int ni = cell.i + direction[0];
                const int nj = cell.j + direction[1];
                const int nk = cell.k + direction[2];

                const bool insideGrid =
                    ni >= 0 && ni < nx &&
                    nj >= 0 && nj < ny &&
                    nk >= 0 && nk < nz;

                if (insideGrid) {
                    const int neighbour =
                        cellToUnknown[
                            static_cast<std::size_t>(
                                flatten(ni, nj, nk, nx, ny)
                            )
                        ];

                    if (neighbour >= 0) {
                        diagonal[static_cast<std::size_t>(p)] +=
                            internalConductance;

                        triplets.emplace_back(
                            p,
                            neighbour,
                            -internalConductance
                        );

                        continue;
                    }
                }

                // 4. Boundary conditions.
                // Hot terminal: x = 100 mm, y < 50 mm.
                const bool hotBoundary =
                    direction[0] == 1 &&
                    cell.i == nx - 1 &&
                    cell.j < ny / 2;

                // Cold terminal: y = 100 mm, x < 50 mm.
                const bool coldBoundary =
                    direction[1] == 1 &&
                    cell.j == ny - 1 &&
                    cell.i < nx / 2;

                if (hotBoundary) {
                    diagonal[static_cast<std::size_t>(p)] +=
                        boundaryConductance;

                    rhs[p] +=
                        boundaryConductance * hotTemperature;

                    hotBoundaryCells.push_back(p);
                }
                else if (coldBoundary) {
                    diagonal[static_cast<std::size_t>(p)] +=
                        boundaryConductance;

                    rhs[p] +=
                        boundaryConductance * coldTemperature;

                    coldBoundaryCells.push_back(p);
                }

                // All other external faces are insulated.
                // Therefore, no flux term is added.
            }
        }

        if (hotBoundaryCells.empty() ||
            coldBoundaryCells.empty()) {
            std::cerr
                << "FDM ERROR: Terminal boundary cells missing.\n";
            return false;
        }

        for (int i = 0; i < cellCount; ++i) {
            if (diagonal[static_cast<std::size_t>(i)] <= 0.0) {
                std::cerr << "FDM ERROR: Invalid matrix diagonal.\n";
                return false;
            }

            triplets.emplace_back(
                i,
                i,
                diagonal[static_cast<std::size_t>(i)]
            );
        }

        SparseMatrix matrix(cellCount, cellCount);

        matrix.setFromTriplets(
            triplets.begin(),
            triplets.end()
        );

        matrix.makeCompressed();

        // 5. Solve using Conjugate Gradient.
        Eigen::ConjugateGradient<
            SparseMatrix,
            Eigen::Lower | Eigen::Upper
        > solver;

        solver.setMaxIterations(10000);
        solver.setTolerance(1e-11);
        solver.compute(matrix);

        if (solver.info() != Eigen::Success) {
            std::cerr << "FDM ERROR: CG setup failed.\n";
            return false;
        }

        const Eigen::VectorXd temperature =
            solver.solve(rhs);

        result.iterations = solver.iterations();
        result.relativeResidual = solver.error();

        if (solver.info() != Eigen::Success ||
            !temperature.allFinite() ||
            result.relativeResidual > 1e-8) {
            std::cerr
                << "FDM ERROR: Numerical solution failed. "
                << "Residual = "
                << result.relativeResidual << "\n";
            return false;
        }

        // 6. Store solution and statistics.
        result.temperatures.resize(
            static_cast<std::size_t>(cellCount)
        );

        for (int i = 0; i < cellCount; ++i) {
            result.temperatures[static_cast<std::size_t>(i)] =
                temperature[i];
        }

        result.minimumTemperature = temperature.minCoeff();
        result.maximumTemperature = temperature.maxCoeff();
        result.averageTemperature = temperature.mean();

        // 7. Calculate terminal heat rates.
        double hotHeatRate = 0.0;
        double coldHeatRate = 0.0;

        for (const int p : hotBoundaryCells) {
            hotHeatRate +=
                boundaryConductance *
                (hotTemperature - temperature[p]);
        }

        for (const int p : coldBoundaryCells) {
            coldHeatRate +=
                boundaryConductance *
                (temperature[p] - coldTemperature);
        }

        result.hotHeatRateW = hotHeatRate;
        result.coldHeatRateW = coldHeatRate;

        const double referenceHeat = std::max(
            std::abs(hotHeatRate),
            std::abs(coldHeatRate)
        );

        if (referenceHeat <= 1e-15) {
            std::cerr << "FDM ERROR: Invalid heat rate.\n";
            return false;
        }

        result.heatBalanceErrorPercent =
            std::abs(hotHeatRate - coldHeatRate) /
            referenceHeat * 100.0;

        if (!std::isfinite(result.heatBalanceErrorPercent) ||
            !std::isfinite(result.minimumTemperature) ||
            !std::isfinite(result.maximumTemperature)) {
            std::cerr << "FDM ERROR: Non-finite result.\n";
            return false;
        }

        // 8. Export cell-centre temperatures.
        std::ofstream file(outputCSV);

        if (!file.is_open()) {
            std::cerr << "FDM ERROR: Cannot open CSV output.\n";
            return false;
        }

        file << "CellID,X_mm,Y_mm,Z_mm,Temperature_C\n";

        for (int i = 0; i < cellCount; ++i) {
            const GridCell& cell =
                cells[static_cast<std::size_t>(i)];

            file << i + 1 << ","
                 << cell.x << ","
                 << cell.y << ","
                 << cell.z << ","
                 << temperature[i] << "\n";
        }

        file.close();

        if (!file) {
            std::cerr << "FDM ERROR: CSV writing failed.\n";
            return false;
        }

        const auto end =
            std::chrono::high_resolution_clock::now();

        result.executionTimeMs =
            std::chrono::duration<double, std::milli>(
                end - start
            ).count();

        result.converged = true;

        std::cout << "FDM: Structured-grid solution completed.\n";

        return true;
    }
    catch (const std::exception& error) {
        std::cerr << "FDM EXCEPTION: "
                  << error.what() << "\n";
        return false;
    }
    catch (...) {
        std::cerr << "FDM ERROR: Unknown exception.\n";
        return false;
    }
}

} // namespace thermexis
