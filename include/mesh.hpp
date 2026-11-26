
#pragma once

#include <array>
#include <cstddef>
#include <string>
#include <unordered_map>
#include <vector>

namespace thermexis {

struct Node {
    std::size_t id{};
    double x{};
    double y{};
    double z{};
};

struct Triangle {
    std::size_t id{};
    std::array<std::size_t, 3> nodes{};
    int physicalTag{};
    int entityTag{};
};

struct Tetrahedron {
    std::size_t id{};
    std::array<std::size_t, 4> nodes{};
    int physicalTag{};
    int entityTag{};
};

struct Mesh {
    std::vector<Node> nodes;
    std::vector<Triangle> triangles;
    std::vector<Tetrahedron> tetrahedra;

    std::unordered_map<std::size_t, std::size_t> nodeIndex;

    std::vector<std::size_t> hotNodes;
    std::vector<std::size_t> coldNodes;
    std::vector<std::size_t> insulatedNodes;

    bool loadFromMsh(const std::string& filePath);
    bool validate(std::string& error) const;
};

} // namespace thermexis
