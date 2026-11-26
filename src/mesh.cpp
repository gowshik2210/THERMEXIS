
#include "mesh.hpp"

#include <algorithm>
#include <fstream>
#include <iostream>
#include <map>
#include <set>
#include <sstream>
#include <stdexcept>
#include <utility>
#include <vector>

namespace thermexis {

using EntityKey = std::pair<int, int>;

bool Mesh::loadFromMsh(const std::string& filePath) {
    nodes.clear();
    triangles.clear();
    tetrahedra.clear();
    nodeIndex.clear();
    hotNodes.clear();
    coldNodes.clear();
    insulatedNodes.clear();

    std::ifstream file(filePath);

    if (!file.is_open()) {
        std::cerr << "Cannot open mesh: " << filePath << '\n';
        return false;
    }

    std::map<EntityKey, int> physicalGroups;
    std::string line;

    try {
        while (std::getline(file, line)) {

            // -------------------------------------------------
            // MESH FORMAT
            // -------------------------------------------------
            if (line == "$MeshFormat") {
                if (!std::getline(file, line))
                    throw std::runtime_error("Missing mesh format header.");

                std::istringstream stream(line);

                double version;
                int fileType, dataSize;

                if (!(stream >> version >> fileType >> dataSize))
                    throw std::runtime_error("Invalid mesh format.");

                if (version < 4.1 || fileType != 0)
                    throw std::runtime_error("Expected ASCII MSH 4.1.");

                if (!std::getline(file, line) ||
                    line != "$EndMeshFormat")
                    throw std::runtime_error("Invalid mesh format ending.");
            }

            // -------------------------------------------------
            // PHYSICAL ENTITY MAPPING
            // -------------------------------------------------
            else if (line == "$Entities") {
                if (!std::getline(file, line))
                    throw std::runtime_error("Missing entities header.");

                std::istringstream header(line);

                std::size_t points, curves, surfaces, volumes;

                if (!(header >> points >> curves >> surfaces >> volumes))
                    throw std::runtime_error("Invalid entities header.");

                const std::size_t counts[4] = {
                    points, curves, surfaces, volumes
                };

                for (int dim = 0; dim < 4; ++dim) {
                    for (std::size_t i = 0; i < counts[dim]; ++i) {
                        if (!std::getline(file, line))
                            throw std::runtime_error("Incomplete entity data.");

                        std::istringstream entity(line);

                        int entityTag;
                        int physicalCount;

                        double coordinate;

                        if (!(entity >> entityTag))
                            throw std::runtime_error("Invalid entity tag.");

                        // Points contain 3 coordinates.
                        // Curves, surfaces and volumes contain 6 bounds.
                        const int coordinateCount = (dim == 0) ? 3 : 6;

                        for (int j = 0; j < coordinateCount; ++j) {
                            if (!(entity >> coordinate))
                                throw std::runtime_error("Invalid entity bounds.");
                        }

                        if (!(entity >> physicalCount))
                            throw std::runtime_error("Invalid physical group count.");

                        int physicalTag = 0;

                        for (int j = 0; j < physicalCount; ++j) {
                            int tag;

                            if (!(entity >> tag))
                                throw std::runtime_error("Invalid physical tag.");

                            if (j == 0)
                                physicalTag = tag;
                        }

                        if (physicalTag != 0)
                            physicalGroups[{dim, entityTag}] = physicalTag;
                    }
                }

                if (!std::getline(file, line) || line != "$EndEntities")
                    throw std::runtime_error("Invalid entities section ending.");
            }

            // -------------------------------------------------
            // NODES
            // -------------------------------------------------
            else if (line == "$Nodes") {
                if (!std::getline(file, line))
                    throw std::runtime_error("Missing nodes header.");

                std::istringstream header(line);

                std::size_t blockCount, totalNodes, minTag, maxTag;

                if (!(header >> blockCount >> totalNodes >> minTag >> maxTag))
                    throw std::runtime_error("Invalid nodes header.");

                nodes.reserve(totalNodes);

                for (std::size_t block = 0; block < blockCount; ++block) {
                    if (!std::getline(file, line))
                        throw std::runtime_error("Missing node block.");

                    std::istringstream blockHeader(line);

                    int entityDim, entityTag, parametric;
                    std::size_t count;

                    if (!(blockHeader >> entityDim >> entityTag
                                      >> parametric >> count))
                        throw std::runtime_error("Invalid node block header.");

                    std::vector<std::size_t> tags;
                    tags.reserve(count);

                    for (std::size_t i = 0; i < count; ++i) {
                        if (!std::getline(file, line))
                            throw std::runtime_error("Incomplete node tags.");

                        std::istringstream tagStream(line);

                        std::size_t tag;

                        if (!(tagStream >> tag))
                            throw std::runtime_error("Invalid node ID.");

                        tags.push_back(tag);
                    }

                    for (std::size_t i = 0; i < count; ++i) {
                        if (!std::getline(file, line))
                            throw std::runtime_error("Incomplete node coordinates.");

                        std::istringstream coordinateStream(line);

                        Node node;
                        node.id = tags[i];

                        if (!(coordinateStream >> node.x
                                                >> node.y
                                                >> node.z))
                            throw std::runtime_error("Invalid coordinates.");

                        for (int p = 0; p < (parametric ? entityDim : 0); ++p) {
                            double parameter;

                            if (!(coordinateStream >> parameter))
                                throw std::runtime_error(
                                    "Invalid parametric coordinates."
                                );
                        }

                        if (nodeIndex.count(node.id))
                            throw std::runtime_error("Duplicate node ID.");

                        nodeIndex[node.id] = nodes.size();
                        nodes.push_back(node);
                    }
                }

                if (nodes.size() != totalNodes)
                    throw std::runtime_error("Total node count mismatch.");

                if (!std::getline(file, line) || line != "$EndNodes")
                    throw std::runtime_error("Invalid nodes section ending.");
            }

            // -------------------------------------------------
            // ELEMENTS
            // -------------------------------------------------
            else if (line == "$Elements") {
                if (!std::getline(file, line))
                    throw std::runtime_error("Missing elements header.");

                std::istringstream header(line);

                std::size_t blockCount, totalElements, minTag, maxTag;

                if (!(header >> blockCount >> totalElements
                             >> minTag >> maxTag))
                    throw std::runtime_error("Invalid elements header.");

                std::size_t parsedElements = 0;

                for (std::size_t block = 0; block < blockCount; ++block) {
                    if (!std::getline(file, line))
                        throw std::runtime_error("Missing element block.");

                    std::istringstream blockHeader(line);

                    int entityDim, entityTag, elementType;
                    std::size_t count;

                    if (!(blockHeader >> entityDim >> entityTag
                                      >> elementType >> count))
                        throw std::runtime_error("Invalid element block header.");

                    int physicalTag = 0;

                    auto group = physicalGroups.find({entityDim, entityTag});

                    if (group != physicalGroups.end())
                        physicalTag = group->second;

                    for (std::size_t i = 0; i < count; ++i) {
                        if (!std::getline(file, line))
                            throw std::runtime_error("Incomplete element data.");

                        std::istringstream elementStream(line);

                        std::size_t elementId;

                        if (!(elementStream >> elementId))
                            throw std::runtime_error("Invalid element ID.");

                        ++parsedElements;

                        if (entityDim == 2 && elementType == 2) {
                            Triangle triangle;

                            triangle.id = elementId;
                            triangle.entityTag = entityTag;
                            triangle.physicalTag = physicalTag;

                            for (auto& nodeId : triangle.nodes) {
                                if (!(elementStream >> nodeId))
                                    throw std::runtime_error(
                                        "Invalid triangle connectivity."
                                    );
                            }

                            triangles.push_back(triangle);
                        }

                        else if (entityDim == 3 && elementType == 4) {
                            Tetrahedron tetrahedron;

                            tetrahedron.id = elementId;
                            tetrahedron.entityTag = entityTag;
                            tetrahedron.physicalTag = physicalTag;

                            for (auto& nodeId : tetrahedron.nodes) {
                                if (!(elementStream >> nodeId))
                                    throw std::runtime_error(
                                        "Invalid tetrahedron connectivity."
                                    );
                            }

                            tetrahedra.push_back(tetrahedron);
                        }
                    }
                }

                if (parsedElements != totalElements)
                    throw std::runtime_error("Total element count mismatch.");

                if (!std::getline(file, line) || line != "$EndElements")
                    throw std::runtime_error("Invalid elements section ending.");
            }
        }
    }
    catch (const std::exception& error) {
        std::cerr << "MESH PARSER ERROR: " << error.what() << '\n';
        return false;
    }

    // -----------------------------------------------------
    // BUILD BOUNDARY NODE SETS
    // -----------------------------------------------------
    std::set<std::size_t> hotSet;
    std::set<std::size_t> coldSet;
    std::set<std::size_t> insulatedSet;

    for (const auto& triangle : triangles) {
        for (const auto nodeId : triangle.nodes) {
            if (triangle.physicalTag == 101)
                hotSet.insert(nodeId);

            else if (triangle.physicalTag == 102)
                coldSet.insert(nodeId);

            else if (triangle.physicalTag == 103)
                insulatedSet.insert(nodeId);
        }
    }

    hotNodes.assign(hotSet.begin(), hotSet.end());
    coldNodes.assign(coldSet.begin(), coldSet.end());
    insulatedNodes.assign(insulatedSet.begin(), insulatedSet.end());

    std::string error;

    if (!validate(error)) {
        std::cerr << "MESH VALIDATION ERROR: " << error << '\n';
        return false;
    }

    return true;
}

// ---------------------------------------------------------
// MESH VALIDATION
// ---------------------------------------------------------
bool Mesh::validate(std::string& error) const {

    if (nodes.empty()) {
        error = "No nodes found.";
        return false;
    }

    if (triangles.empty()) {
        error = "No surface triangles found.";
        return false;
    }

    if (tetrahedra.empty()) {
        error = "No tetrahedra found.";
        return false;
    }

    if (hotNodes.empty() || coldNodes.empty() || insulatedNodes.empty()) {
        error = "One or more boundary groups are missing.";
        return false;
    }

    for (const auto& triangle : triangles) {
        for (const auto id : triangle.nodes) {
            if (nodeIndex.find(id) == nodeIndex.end()) {
                error = "Triangle references missing node.";
                return false;
            }
        }
    }

    for (const auto& tetrahedron : tetrahedra) {
        for (const auto id : tetrahedron.nodes) {
            if (nodeIndex.find(id) == nodeIndex.end()) {
                error = "Tetrahedron references missing node.";
                return false;
            }
        }
    }

    error.clear();
    return true;
}

} // namespace thermexis
