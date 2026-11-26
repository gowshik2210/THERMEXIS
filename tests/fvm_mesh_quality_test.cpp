
#include "mesh.hpp"

#include <Eigen/Core>
#include <Eigen/Geometry>

#include <algorithm>
#include <array>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <map>
#include <vector>

namespace {

using FaceKey = std::array<std::size_t, 3>;

Eigen::Vector3d getPoint(
    const thermexis::Mesh& mesh,
    std::size_t nodeId
) {
    const auto it = mesh.nodeIndex.find(nodeId);

    if (it == mesh.nodeIndex.end()) {
        throw std::runtime_error("Invalid mesh node ID.");
    }

    const auto& node = mesh.nodes[it->second];

    return Eigen::Vector3d(
        node.x, node.y, node.z
    );
}

std::array<FaceKey, 4> getFaces(
    const thermexis::Tetrahedron& tetra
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

} // namespace

int main() {
    std::cout << std::fixed << std::setprecision(4);

    std::cout << "THERMEXIS FVM MESH QUALITY ANALYSIS\n";
    std::cout << "===================================\n";

    thermexis::Mesh mesh;

    if (!mesh.loadFromMsh("geometry/l_shape_mesh.msh")) {
        std::cout << "Mesh loading : FAIL\n";
        return 1;
    }

    std::cout << "Mesh loading       : PASS\n";
    std::cout << "Tetrahedra         : "
              << mesh.tetrahedra.size() << "\n";

    // Calculate cell centroids.
    std::vector<Eigen::Vector3d> centroids(
        mesh.tetrahedra.size(),
        Eigen::Vector3d::Zero()
    );

    for (std::size_t i = 0; i < mesh.tetrahedra.size(); ++i) {
        for (const auto nodeId : mesh.tetrahedra[i].nodes) {
            centroids[i] += getPoint(mesh, nodeId);
        }

        centroids[i] /= 4.0;
    }

    // Build face-to-cell connectivity.
    std::map<FaceKey, std::vector<std::size_t>> faceCells;

    for (std::size_t i = 0; i < mesh.tetrahedra.size(); ++i) {
        for (const auto& face : getFaces(mesh.tetrahedra[i])) {
            faceCells[face].push_back(i);
        }
    }

    double angleSum = 0.0;
    double minimumAngle = 180.0;
    double maximumAngle = 0.0;

    std::size_t internalFaceCount = 0;
    std::size_t invalidFaceCount = 0;

    std::size_t below10 = 0;
    std::size_t between10And30 = 0;
    std::size_t between30And60 = 0;
    std::size_t above60 = 0;

    for (const auto& entry : faceCells) {
        const auto& face = entry.first;
        const auto& adjacent = entry.second;

        if (adjacent.size() != 2) {
            continue;
        }

        const Eigen::Vector3d a = getPoint(mesh, face[0]);
        const Eigen::Vector3d b = getPoint(mesh, face[1]);
        const Eigen::Vector3d c = getPoint(mesh, face[2]);

        const Eigen::Vector3d faceNormal =
            (b - a).cross(c - a);

        const double normalMagnitude = faceNormal.norm();

        if (normalMagnitude <= 1e-12) {
            ++invalidFaceCount;
            continue;
        }

        const Eigen::Vector3d normal =
            faceNormal / normalMagnitude;

        const Eigen::Vector3d cellDirection =
            centroids[adjacent[1]] -
            centroids[adjacent[0]];

        const double directionMagnitude =
            cellDirection.norm();

        if (directionMagnitude <= 1e-12) {
            ++invalidFaceCount;
            continue;
        }

        // Acute angle between face normal and cell-centre line.
        const double cosine = std::clamp(
            std::abs(normal.dot(
                cellDirection / directionMagnitude
            )),
            0.0,
            1.0
        );

        const double angle =
            std::acos(cosine) * 180.0 / std::acos(-1.0);

        angleSum += angle;

        minimumAngle = std::min(minimumAngle, angle);
        maximumAngle = std::max(maximumAngle, angle);

        if (angle < 10.0) {
            ++below10;
        }
        else if (angle < 30.0) {
            ++between10And30;
        }
        else if (angle < 60.0) {
            ++between30And60;
        }
        else {
            ++above60;
        }

        ++internalFaceCount;
    }

    if (internalFaceCount == 0 || invalidFaceCount != 0) {
        std::cout << "Internal face analysis : FAIL\n";
        return 1;
    }

    const double averageAngle =
        angleSum / static_cast<double>(internalFaceCount);

    std::cout << "\nNON-ORTHOGONALITY RESULTS\n";
    std::cout << "-------------------------\n";

    std::cout << "Internal faces      : "
              << internalFaceCount << "\n";

    std::cout << "Invalid faces       : "
              << invalidFaceCount << "\n";

    std::cout << "Minimum angle       : "
              << minimumAngle << " degrees\n";

    std::cout << "Average angle       : "
              << averageAngle << " degrees\n";

    std::cout << "Maximum angle       : "
              << maximumAngle << " degrees\n";

    std::cout << "\nANGLE DISTRIBUTION\n";
    std::cout << "------------------\n";

    std::cout << "Below 10 degrees    : " << below10 << "\n";
    std::cout << "10 to 30 degrees    : " << between10And30 << "\n";
    std::cout << "30 to 60 degrees    : " << between30And60 << "\n";
    std::cout << "Above 60 degrees    : " << above60 << "\n";

    std::cout << "\nASSESSMENT\n";
    std::cout << "----------\n";

    std::cout << "Mesh geometry analysis : PASS\n";

    if (maximumAngle <= 10.0) {
        std::cout << "Orthogonality assessment : GOOD\n";
    }
    else if (maximumAngle <= 30.0) {
        std::cout << "Orthogonality assessment : MODERATE\n";
    }
    else {
        std::cout << "Orthogonality assessment : HIGH SKEWNESS RISK\n";
    }

    std::cout << "\nOVERALL STATUS: PASS\n";

    return 0;
}
