

#include "fvm_solver.hpp"

#include <Eigen/Core>
#include <Eigen/Geometry>
#include <Eigen/Sparse>
#include <Eigen/IterativeLinearSolvers>
#include <Eigen/Eigenvalues>

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <fstream>
#include <iostream>
#include <map>
#include <stdexcept>
#include <vector>

namespace thermexis {

namespace {

using FaceKey = std::array<std::size_t, 3>;
using SparseMatrix = Eigen::SparseMatrix<double>;
using Triplet = Eigen::Triplet<double>;

constexpr int MAX_CORRECTION_ITERATIONS = 2000;
constexpr double CORRECTION_RELAXATION = 0.2;
constexpr double CORRECTION_TOLERANCE = 1e-8;

struct Cell {
    Eigen::Vector3d centroid = Eigen::Vector3d::Zero();
};

struct Face {
    FaceKey nodes{};

    std::size_t owner{};
    std::size_t neighbour{};

    bool internal{};
    int physicalTag{};

    double area{};
    double conductance{};

    Eigen::Vector3d centroid = Eigen::Vector3d::Zero();
    Eigen::Vector3d normal = Eigen::Vector3d::Zero();
    Eigen::Vector3d displacement = Eigen::Vector3d::Zero();
    Eigen::Vector3d nonOrthogonalVector =
        Eigen::Vector3d::Zero();
};

Eigen::Vector3d getPoint(
    const Mesh& mesh,
    std::size_t nodeId
) {
    const auto it = mesh.nodeIndex.find(nodeId);

    if (it == mesh.nodeIndex.end()) {
        throw std::runtime_error("Invalid mesh node ID.");
    }

    const Node& node = mesh.nodes[it->second];

    return Eigen::Vector3d(
        node.x * 1e-3,
        node.y * 1e-3,
        node.z * 1e-3
    );
}

Eigen::Vector3d getFaceCentroid(
    const Mesh& mesh,
    const FaceKey& face
) {
    return (
        getPoint(mesh, face[0]) +
        getPoint(mesh, face[1]) +
        getPoint(mesh, face[2])
    ) / 3.0;
}

double getFaceArea(
    const Mesh& mesh,
    const FaceKey& face,
    Eigen::Vector3d& normal
) {
    const Eigen::Vector3d a = getPoint(mesh, face[0]);
    const Eigen::Vector3d b = getPoint(mesh, face[1]);
    const Eigen::Vector3d c = getPoint(mesh, face[2]);

    const Eigen::Vector3d crossProduct =
        (b - a).cross(c - a);

    const double magnitude = crossProduct.norm();

    if (magnitude <= 1e-15) {
        throw std::runtime_error("Degenerate triangular face.");
    }

    normal = crossProduct / magnitude;

    return 0.5 * magnitude;
}

std::array<FaceKey, 4> getTetraFaces(
    const Tetrahedron& tetra
) {
    std::array<FaceKey, 4> faces{{
        {{tetra.nodes[0], tetra.nodes[1], tetra.nodes[2]}},
        {{tetra.nodes[0], tetra.nodes[1], tetra.nodes[3]}},
        {{tetra.nodes[0], tetra.nodes[2], tetra.nodes[3]}},
        {{tetra.nodes[1], tetra.nodes[2], tetra.nodes[3]}}
    }};

    for (auto& face : faces) {
        std::sort(face.begin(), face.end());
    }

    return faces;
}

// Robust weighted least-squares gradient reconstruction.
// Eigenvalue-based pseudo-inverse handles rank-deficient stencils.
bool reconstructGradients(
    const std::vector<Cell>& cells,
    const std::vector<Face>& faces,
    const Eigen::VectorXd& temperatures,
    double hotTemperature,
    double coldTemperature,
    std::vector<Eigen::Vector3d>& gradients
) {
    const std::size_t count = cells.size();

    gradients.assign(
        count,
        Eigen::Vector3d::Zero()
    );

    std::vector<Eigen::Matrix3d> matrices(
        count,
        Eigen::Matrix3d::Zero()
    );

    std::vector<Eigen::Vector3d> rhs(
        count,
        Eigen::Vector3d::Zero()
    );

    auto addSample = [&](
        std::size_t cell,
        const Eigen::Vector3d& displacement,
        double temperatureDifference
    ) {
        const double distanceSquared =
            displacement.squaredNorm();

        if (distanceSquared <= 1e-20) {
            return;
        }

        const double weight = 1.0 / distanceSquared;

        matrices[cell].noalias() +=
            weight * displacement * displacement.transpose();

        rhs[cell].noalias() +=
            weight * displacement * temperatureDifference;
    };

    // Internal neighbour samples.
    for (const Face& face : faces) {
        if (face.internal) {
            const double tp =
                temperatures[static_cast<Eigen::Index>(face.owner)];

            const double tn =
                temperatures[static_cast<Eigen::Index>(face.neighbour)];

            addSample(
                face.owner,
                cells[face.neighbour].centroid -
                    cells[face.owner].centroid,
                tn - tp
            );

            addSample(
                face.neighbour,
                cells[face.owner].centroid -
                    cells[face.neighbour].centroid,
                tp - tn
            );
        }
        else if (face.physicalTag == 101 ||
                 face.physicalTag == 102) {

            const double boundaryTemperature =
                face.physicalTag == 101
                    ? hotTemperature
                    : coldTemperature;

            const double tp =
                temperatures[static_cast<Eigen::Index>(face.owner)];

            addSample(
                face.owner,
                face.centroid - cells[face.owner].centroid,
                boundaryTemperature - tp
            );
        }
    }

    // Pseudo-inverse solution for each cell.
    for (std::size_t i = 0; i < count; ++i) {
        Eigen::SelfAdjointEigenSolver<Eigen::Matrix3d> eigensolver(
            matrices[i]
        );

        if (eigensolver.info() != Eigen::Success) {
            return false;
        }

        const Eigen::Vector3d eigenvalues =
            eigensolver.eigenvalues();

        const Eigen::Matrix3d eigenvectors =
            eigensolver.eigenvectors();

        const double largest =
            std::max(eigenvalues.maxCoeff(), 1e-30);

        Eigen::Vector3d inverseEigenvalues =
            Eigen::Vector3d::Zero();

        for (int j = 0; j < 3; ++j) {
            if (eigenvalues[j] > largest * 1e-10) {
                inverseEigenvalues[j] =
                    1.0 / eigenvalues[j];
            }
        }

        const Eigen::Matrix3d pseudoInverse =
            eigenvectors *
            inverseEigenvalues.asDiagonal() *
            eigenvectors.transpose();

        gradients[i] = pseudoInverse * rhs[i];

        if (!gradients[i].allFinite()) {
            return false;
        }
    }

    return true;
}

} // namespace

bool FVMSolver::solve(
    const Mesh& mesh,
    double conductivity,
    double hotTemperature,
    double coldTemperature,
    FVMResult& result,
    const std::string& outputCSV
) {
    const auto start =
        std::chrono::high_resolution_clock::now();

    result = FVMResult{};

    if (!assembleAndSolve(
        mesh,
        conductivity,
        hotTemperature,
        coldTemperature,
        result
    )) {
        std::cerr << "FVM ERROR: Assembly or numerical solution failed.\n";
        return false;
    }

    std::ofstream file(outputCSV);

    if (!file.is_open()) {
        std::cerr << "FVM ERROR: Cannot open output CSV: "
                  << outputCSV << "\n";
        return false;
    }

    file << "CellID,X_mm,Y_mm,Z_mm,Temperature_C\n";

    for (std::size_t i = 0; i < mesh.tetrahedra.size(); ++i) {
        Eigen::Vector3d centroid =
            Eigen::Vector3d::Zero();

        for (const auto nodeId : mesh.tetrahedra[i].nodes) {
            centroid += getPoint(mesh, nodeId);
        }

        centroid /= 4.0;

        file << i + 1 << ","
             << centroid.x() * 1000.0 << ","
             << centroid.y() * 1000.0 << ","
             << centroid.z() * 1000.0 << ","
             << result.temperatures[i] << "\n";
    }

    file.close();

    if (!file) {
        std::cerr << "FVM ERROR: CSV writing failed.\n";
        return false;
    }

    const auto end =
        std::chrono::high_resolution_clock::now();

    result.executionTimeMs =
        std::chrono::duration<double, std::milli>(
            end - start
        ).count();

    return true;
}

bool FVMSolver::assembleAndSolve(
    const Mesh& mesh,
    double conductivity,
    double hotTemperature,
    double coldTemperature,
    FVMResult& result
) {
    try {
        const std::size_t cellCount =
            mesh.tetrahedra.size();

        if (cellCount == 0 || conductivity <= 0.0 ||
            hotTemperature <= coldTemperature) {
            std::cerr << "FVM ERROR: Invalid solver inputs.\n";
            return false;
        }

        // 1. Cell centroids.
        std::vector<Cell> cells(cellCount);

        for (std::size_t i = 0; i < cellCount; ++i) {
            for (const auto nodeId : mesh.tetrahedra[i].nodes) {
                cells[i].centroid += getPoint(mesh, nodeId);
            }

            cells[i].centroid /= 4.0;
        }

        // 2. Face connectivity.
        std::map<FaceKey, std::vector<std::size_t>> faceCells;

        for (std::size_t i = 0; i < cellCount; ++i) {
            for (const auto& face : getTetraFaces(mesh.tetrahedra[i])) {
                faceCells[face].push_back(i);
            }
        }

        // 3. Physical boundary tags.
        std::map<FaceKey, int> boundaryTags;

        for (const auto& triangle : mesh.triangles) {
            FaceKey key = triangle.nodes;
            std::sort(key.begin(), key.end());
            boundaryTags[key] = triangle.physicalTag;
        }

        // 4. Build face geometry.
        std::vector<Face> faces;
        faces.reserve(faceCells.size());

        std::size_t hotFaces = 0;
        std::size_t coldFaces = 0;
        std::size_t internalFaces = 0;

        for (const auto& entry : faceCells) {
            Face face;
            face.nodes = entry.first;

            Eigen::Vector3d normal;

            face.area = getFaceArea(
                mesh,
                face.nodes,
                normal
            );

            face.centroid =
                getFaceCentroid(mesh, face.nodes);

            const auto& adjacent = entry.second;

            if (adjacent.size() == 2) {
                face.internal = true;
                face.owner = adjacent[0];
                face.neighbour = adjacent[1];

                face.displacement =
                    cells[face.neighbour].centroid -
                    cells[face.owner].centroid;

                if (face.displacement.dot(normal) < 0.0) {
                    normal = -normal;
                }

                const double d2 =
                    face.displacement.squaredNorm();

                const double dn =
                    face.displacement.dot(normal);

                if (d2 <= 1e-20 || dn <= 1e-15) {
                    std::cerr << "FVM ERROR: Invalid internal face geometry.\n";
                    return false;
                }

                face.conductance =
                    conductivity * face.area * dn / d2;

                face.nonOrthogonalVector =
                    normal - face.displacement * (dn / d2);

                ++internalFaces;
            }
            else if (adjacent.size() == 1) {
                face.internal = false;
                face.owner = adjacent[0];

                const auto tagIt =
                    boundaryTags.find(face.nodes);

                if (tagIt == boundaryTags.end()) {
                    std::cerr << "FVM ERROR: Boundary tag missing.\n";
                    return false;
                }

                face.physicalTag = tagIt->second;

                face.displacement =
                    face.centroid - cells[face.owner].centroid;

                if (face.displacement.dot(normal) < 0.0) {
                    normal = -normal;
                }

                if (face.physicalTag == 101 ||
                    face.physicalTag == 102) {

                    const double d2 =
                        face.displacement.squaredNorm();

                    const double dn =
                        face.displacement.dot(normal);

                    if (d2 <= 1e-20 || dn <= 1e-15) {
                        std::cerr << "FVM ERROR: Invalid boundary face geometry.\n";
                        return false;
                    }

                    face.conductance =
                        conductivity * face.area * dn / d2;

                    face.nonOrthogonalVector =
                        normal - face.displacement * (dn / d2);

                    if (face.physicalTag == 101) {
                        ++hotFaces;
                    } else {
                        ++coldFaces;
                    }
                }
                else if (face.physicalTag != 103) {
                    std::cerr << "FVM ERROR: Unknown physical boundary tag.\n";
                    return false;
                }
            }
            else {
                std::cerr << "FVM ERROR: Invalid face adjacency.\n";
                return false;
            }

            face.normal = normal;
            faces.push_back(face);
        }

        if (hotFaces == 0 || coldFaces == 0 ||
            internalFaces == 0) {
            std::cerr << "FVM ERROR: Required face groups are missing.\n";
            return false;
        }

        // 5. Orthogonal coefficient matrix.
        std::vector<Triplet> triplets;

        Eigen::VectorXd baseRhs =
            Eigen::VectorXd::Zero(
                static_cast<Eigen::Index>(cellCount)
            );

        std::vector<double> diagonal(cellCount, 0.0);

        for (const Face& face : faces) {
            if (face.internal) {
                const std::size_t p = face.owner;
                const std::size_t n = face.neighbour;

                diagonal[p] += face.conductance;
                diagonal[n] += face.conductance;

                triplets.emplace_back(
                    static_cast<int>(p),
                    static_cast<int>(n),
                    -face.conductance
                );

                triplets.emplace_back(
                    static_cast<int>(n),
                    static_cast<int>(p),
                    -face.conductance
                );
            }
            else if (face.physicalTag == 101 ||
                     face.physicalTag == 102) {

                const std::size_t p = face.owner;

                const double boundaryTemperature =
                    face.physicalTag == 101
                        ? hotTemperature
                        : coldTemperature;

                diagonal[p] += face.conductance;

                baseRhs[static_cast<Eigen::Index>(p)] +=
                    face.conductance * boundaryTemperature;
            }
        }

        for (std::size_t i = 0; i < cellCount; ++i) {
            if (diagonal[i] <= 0.0) {
                std::cerr << "FVM ERROR: Zero diagonal coefficient.\n";
                return false;
            }

            triplets.emplace_back(
                static_cast<int>(i),
                static_cast<int>(i),
                diagonal[i]
            );
        }

        SparseMatrix matrix(
            static_cast<Eigen::Index>(cellCount),
            static_cast<Eigen::Index>(cellCount)
        );

        matrix.setFromTriplets(
            triplets.begin(),
            triplets.end()
        );

        matrix.makeCompressed();

        // 6. Configure CG solver.
        Eigen::ConjugateGradient<
            SparseMatrix,
            Eigen::Lower | Eigen::Upper
        > solver;

        solver.setMaxIterations(10000);
        solver.setTolerance(1e-11);
        solver.compute(matrix);

        if (solver.info() != Eigen::Success) {
            std::cerr << "FVM ERROR: CG matrix factor/preconditioner setup failed.\n";
            return false;
        }

        // 7. Initial orthogonal solution.
        Eigen::VectorXd current =
            solver.solve(baseRhs);

        if (solver.info() != Eigen::Success ||
            !current.allFinite()) {
            std::cerr << "FVM ERROR: Initial CG solve failed. Residual="
                      << solver.error() << "\n";
            return false;
        }

        result.iterations =
            static_cast<int>(solver.iterations());

        result.relativeResidual = solver.error();

        std::cout << "FVM: Initial orthogonal solution completed.\n";

        // 8. Deferred non-orthogonal correction.
        bool correctionConverged = false;

        std::vector<Eigen::Vector3d> gradients;

        const double temperatureScale =
            std::max(1.0, std::abs(hotTemperature - coldTemperature));

        double lastCorrectionChange = 0.0;

        for (int iteration = 0;
             iteration < MAX_CORRECTION_ITERATIONS;
             ++iteration) {

            if (!reconstructGradients(
                cells,
                faces,
                current,
                hotTemperature,
                coldTemperature,
                gradients
            )) {
                std::cerr << "FVM ERROR: Gradient reconstruction failed at iteration "
                          << iteration + 1 << ".\n";
                return false;
            }

            Eigen::VectorXd correctedRhs = baseRhs;

            for (const Face& face : faces) {
                if (face.nonOrthogonalVector.squaredNorm() <= 1e-24) {
                    continue;
                }

                double correction = 0.0;

                if (face.internal) {
                    const Eigen::Vector3d faceGradient =
                        0.5 * (
                            gradients[face.owner] +
                            gradients[face.neighbour]
                        );

                    correction =
                        conductivity * face.area *
                        faceGradient.dot(
                            face.nonOrthogonalVector
                        );

                    correctedRhs[
                        static_cast<Eigen::Index>(face.owner)
                    ] += correction;

                    correctedRhs[
                        static_cast<Eigen::Index>(face.neighbour)
                    ] -= correction;
                }
                else if (face.physicalTag == 101 ||
                         face.physicalTag == 102) {

                    correction =
                        conductivity * face.area *
                        gradients[face.owner].dot(
                            face.nonOrthogonalVector
                        );

                    correctedRhs[
                        static_cast<Eigen::Index>(face.owner)
                    ] += correction;
                }
            }

            const Eigen::VectorXd correctedSolution =
                solver.solve(correctedRhs);

            result.iterations +=
                static_cast<int>(solver.iterations());

            result.relativeResidual = solver.error();

            if (solver.info() != Eigen::Success ||
                !correctedSolution.allFinite() ||
                result.relativeResidual > 1e-8) {
                std::cerr << "FVM ERROR: CG failed during correction iteration "
                          << iteration + 1
                          << ". Residual=" << result.relativeResidual << "\n";
                return false;
            }

            const Eigen::VectorXd updated =
                (1.0 - CORRECTION_RELAXATION) * current +
                CORRECTION_RELAXATION * correctedSolution;

            lastCorrectionChange =
                (updated - current).cwiseAbs().maxCoeff();

            current = updated;

            if (iteration == 0 ||
                (iteration + 1) % 50 == 0) {
                std::cout
                    << "FVM correction iteration: "
                    << iteration + 1
                    << " | max temperature change: "
                    << lastCorrectionChange << " C\n";
            }

            if (lastCorrectionChange <=
                CORRECTION_TOLERANCE * temperatureScale) {
                correctionConverged = true;

                std::cout
                    << "FVM: Correction converged after "
                    << iteration + 1 << " iterations.\n";

                break;
            }
        }

        if (!correctionConverged) {
            std::cerr
                << "FVM ERROR: Non-orthogonal correction did not converge. "
                << "Maximum iterations: "
                << MAX_CORRECTION_ITERATIONS
                << ", final temperature change: "
                << lastCorrectionChange << " C\n";

            return false;
        }

        // 9. Final gradients.
        if (!reconstructGradients(
            cells,
            faces,
            current,
            hotTemperature,
            coldTemperature,
            gradients
        )) {
            std::cerr << "FVM ERROR: Final gradient reconstruction failed.\n";
            return false;
        }

        // 10. Store temperatures.
        result.temperatures.resize(cellCount);

        result.minimumTemperature = current.minCoeff();
        result.maximumTemperature = current.maxCoeff();
        result.averageTemperature = current.mean();

        for (std::size_t i = 0; i < cellCount; ++i) {
            result.temperatures[i] =
                current[static_cast<Eigen::Index>(i)];
        }

        // 11. Corrected boundary heat rates.
        double hotHeatRate = 0.0;
        double coldHeatRate = 0.0;

        for (const Face& face : faces) {
            if (face.internal ||
                (face.physicalTag != 101 &&
                 face.physicalTag != 102)) {
                continue;
            }

            const double cellTemperature =
                result.temperatures[face.owner];

            const double boundaryTemperature =
                face.physicalTag == 101
                    ? hotTemperature
                    : coldTemperature;

            const double correction =
                conductivity * face.area *
                gradients[face.owner].dot(
                    face.nonOrthogonalVector
                );

            const double outwardHeatRate =
                face.conductance *
                (cellTemperature - boundaryTemperature)
                - correction;

            if (face.physicalTag == 101) {
                hotHeatRate -= outwardHeatRate;
            }
            else {
                coldHeatRate += outwardHeatRate;
            }
        }

        result.hotHeatRateW = hotHeatRate;
        result.coldHeatRateW = coldHeatRate;

        const double referenceHeat = std::max(
            std::abs(hotHeatRate),
            std::abs(coldHeatRate)
        );

        if (referenceHeat <= 1e-15) {
            std::cerr << "FVM ERROR: Invalid terminal heat rate.\n";
            return false;
        }

        result.heatBalanceErrorPercent =
            std::abs(hotHeatRate - coldHeatRate) /
            referenceHeat * 100.0;

        if (!std::isfinite(result.heatBalanceErrorPercent) ||
            !std::isfinite(result.minimumTemperature) ||
            !std::isfinite(result.maximumTemperature)) {
            std::cerr << "FVM ERROR: Non-finite final result.\n";
            return false;
        }

        result.converged = true;

        return true;
    }
    catch (const std::exception& error) {
        std::cerr << "FVM EXCEPTION: "
                  << error.what() << "\n";
        return false;
    }
    catch (...) {
        std::cerr << "FVM ERROR: Unknown exception.\n";
        return false;
    }
}

} // namespace thermexis
