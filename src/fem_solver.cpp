
#include "fem_solver.hpp"

#include <Eigen/Sparse>
#include <Eigen/IterativeLinearSolvers>
#include <Eigen/LU>

#include <algorithm>
#include <chrono>
#include <cmath>
#include <fstream>
#include <iostream>
#include <set>
#include <stdexcept>
#include <vector>

namespace thermexis {

bool FEMSolver::solve(
    const Mesh& mesh,
    double conductivity,
    double hotTemperature,
    double coldTemperature,
    FEMResult& result,
    const std::string& outputCSV
) {
    const auto start = std::chrono::steady_clock::now();

    if (!assembleAndSolve(
            mesh, conductivity,
            hotTemperature, coldTemperature, result)) {
        return false;
    }

    std::ofstream output(outputCSV);

    if (!output.is_open()) {
        std::cerr << "Cannot create FEM CSV output.\n";
        return false;
    }

    output << "NodeID,X_mm,Y_mm,Z_mm,Temperature_C\n";

    for (std::size_t i = 0; i < mesh.nodes.size(); ++i) {
        const auto& node = mesh.nodes[i];

        output << node.id << ','
               << node.x << ','
               << node.y << ','
               << node.z << ','
               << result.temperatures[i] << '\n';
    }

    output.close();

    const auto end = std::chrono::steady_clock::now();

    result.executionTimeMs =
        std::chrono::duration<double, std::milli>(end - start).count();

    return true;
}

bool FEMSolver::assembleAndSolve(
    const Mesh& mesh,
    double conductivity,
    double hotTemperature,
    double coldTemperature,
    FEMResult& result
) {
    using SparseMatrix = Eigen::SparseMatrix<double>;
    using Triplet = Eigen::Triplet<double>;

    const int nodeCount = static_cast<int>(mesh.nodes.size());

    if (nodeCount == 0 || mesh.tetrahedra.empty()) {
        std::cerr << "Invalid FEM mesh.\n";
        return false;
    }

    if (!std::isfinite(conductivity) || conductivity <= 0.0 ||
        !std::isfinite(hotTemperature) ||
        !std::isfinite(coldTemperature)) {
        std::cerr << "Invalid FEM material or boundary values.\n";
        return false;
    }

    if (mesh.hotNodes.empty() || mesh.coldNodes.empty()) {
        std::cerr << "Missing thermal boundary nodes.\n";
        return false;
    }

    // Convert Gmsh millimetre coordinates to metres.
    // The thermal conductivity is expressed in W/(m.K).

    std::set<std::size_t> fixedNodes;

    for (const auto id : mesh.hotNodes) {
        fixedNodes.insert(id);
    }

    for (const auto id : mesh.coldNodes) {
        if (fixedNodes.count(id)) {
            std::cerr << "Hot and cold boundary nodes overlap.\n";
            return false;
        }

        fixedNodes.insert(id);
    }

    std::vector<Triplet> triplets;
    Eigen::VectorXd rhs = Eigen::VectorXd::Zero(nodeCount);

    triplets.reserve(mesh.tetrahedra.size() * 16 + fixedNodes.size());

    // -----------------------------------------------------
    // ELEMENT STIFFNESS MATRIX ASSEMBLY
    // -----------------------------------------------------

    for (const auto& tetra : mesh.tetrahedra) {
        Eigen::Vector3d p[4];

        int index[4];

        for (int i = 0; i < 4; ++i) {
            auto found = mesh.nodeIndex.find(tetra.nodes[i]);

            if (found == mesh.nodeIndex.end()) {
                std::cerr << "Missing tetrahedron node.\n";
                return false;
            }

            index[i] = static_cast<int>(found->second);

            const auto& node = mesh.nodes[found->second];

            p[i] = Eigen::Vector3d(
                node.x * 1e-3,
                node.y * 1e-3,
                node.z * 1e-3
            );
        }

        Eigen::Matrix3d J;

        J.col(0) = p[1] - p[0];
        J.col(1) = p[2] - p[0];
        J.col(2) = p[3] - p[0];

        const double determinant = J.determinant();

        if (!std::isfinite(determinant) ||
            std::abs(determinant) < 1e-18) {
            std::cerr << "Degenerate tetrahedron detected.\n";
            return false;
        }

        const double volume = std::abs(determinant) / 6.0;

        Eigen::Matrix<double, 3, 4> gradients;

        gradients.col(1) = J.inverse().row(0).transpose();
        gradients.col(2) = J.inverse().row(1).transpose();
        gradients.col(3) = J.inverse().row(2).transpose();

        gradients.col(0) =
            -gradients.col(1)
            -gradients.col(2)
            -gradients.col(3);

        Eigen::Matrix4d Ke = Eigen::Matrix4d::Zero();

        for (int i = 0; i < 4; ++i) {
            for (int j = 0; j < 4; ++j) {
                Ke(i, j) =
                    conductivity * volume *
                    gradients.col(i).dot(gradients.col(j));
            }
        }

        // Apply Dirichlet conditions during assembly.
        // Free-row / fixed-column terms move to the RHS.

        for (int i = 0; i < 4; ++i) {
            const std::size_t globalRow = tetra.nodes[i];

            const bool rowFixed = fixedNodes.count(globalRow) > 0;

            if (rowFixed) {
                continue;
            }

            const int row = index[i];

            for (int j = 0; j < 4; ++j) {
                const std::size_t globalCol = tetra.nodes[j];

                const double value = Ke(i, j);

                if (fixedNodes.count(globalCol)) {
                    const bool isHot =
                        std::binary_search(
                            mesh.hotNodes.begin(),
                            mesh.hotNodes.end(),
                            globalCol
                        );

                    const double prescribed =
                        isHot ? hotTemperature : coldTemperature;

                    rhs(row) -= value * prescribed;
                }
                else {
                    triplets.emplace_back(row, index[j], value);
                }
            }
        }
    }

    // -----------------------------------------------------
    // PRESCRIBED TEMPERATURE EQUATIONS
    // -----------------------------------------------------

    for (const auto id : fixedNodes) {
        auto found = mesh.nodeIndex.find(id);

        if (found == mesh.nodeIndex.end()) {
            std::cerr << "Boundary references missing node.\n";
            return false;
        }

        const int index = static_cast<int>(found->second);

        const bool isHot =
            std::binary_search(
                mesh.hotNodes.begin(),
                mesh.hotNodes.end(),
                id
            );

        triplets.emplace_back(index, index, 1.0);

        rhs(index) = isHot ? hotTemperature : coldTemperature;
    }

    // -----------------------------------------------------
    // GLOBAL SPARSE MATRIX
    // -----------------------------------------------------

    SparseMatrix stiffness(nodeCount, nodeCount);

    stiffness.setFromTriplets(
        triplets.begin(),
        triplets.end()
    );

    stiffness.makeCompressed();

    // -----------------------------------------------------
    // CONJUGATE GRADIENT SOLVER
    // -----------------------------------------------------

    Eigen::ConjugateGradient<
        SparseMatrix,
        Eigen::Lower | Eigen::Upper
    > solver;

    solver.setMaxIterations(10000);
    solver.setTolerance(1e-10);

    solver.compute(stiffness);

    if (solver.info() != Eigen::Success) {
        std::cerr << "FEM matrix preparation failed.\n";
        return false;
    }

    Eigen::VectorXd solution = solver.solve(rhs);

    result.iterations = static_cast<int>(solver.iterations());
    result.relativeResidual = solver.error();

    if (solver.info() != Eigen::Success ||
        !solution.allFinite() ||
        result.relativeResidual > 1e-8) {
        std::cerr << "FEM solver failed to converge.\n";
        return false;
    }

    // -----------------------------------------------------
    // RESULTS
    // -----------------------------------------------------

    result.temperatures.resize(nodeCount);

    for (int i = 0; i < nodeCount; ++i) {
        result.temperatures[i] = solution(i);
    }

    result.minimumTemperature = solution.minCoeff();
    result.maximumTemperature = solution.maxCoeff();
    result.averageTemperature = solution.mean();
    result.converged = true;

    return true;
}

}
