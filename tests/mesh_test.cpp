
#include "mesh.hpp"

#include <iostream>
#include <string>

int main() {
    thermexis::Mesh mesh;

    std::cout << "THERMEXIS MESH & BOUNDARY TEST\n";
    std::cout << "==============================\n";

    if (!mesh.loadFromMsh("geometry/l_shape_mesh.msh")) {
        std::cerr << "MESH LOADING: FAIL\n";
        return 1;
    }

    std::cout << "Nodes              : " << mesh.nodes.size() << '\n';
    std::cout << "Surface triangles  : " << mesh.triangles.size() << '\n';
    std::cout << "Tetrahedra         : " << mesh.tetrahedra.size() << '\n';

    std::cout << "\nBOUNDARY NODE COUNTS\n";
    std::cout << "Hot terminal       : " << mesh.hotNodes.size() << '\n';
    std::cout << "Cold terminal      : " << mesh.coldNodes.size() << '\n';
    std::cout << "Insulated surfaces : " << mesh.insulatedNodes.size() << '\n';

    const bool nodeCheck = mesh.nodes.size() == 325;
    const bool triangleCheck = mesh.triangles.size() == 576;
    const bool tetraCheck = mesh.tetrahedra.size() == 952;

    const bool hotCheck = !mesh.hotNodes.empty();
    const bool coldCheck = !mesh.coldNodes.empty();
    const bool insulatedCheck = !mesh.insulatedNodes.empty();

    std::cout << "\nVALIDATION\n";
    std::cout << "Node count         : " << (nodeCheck ? "PASS" : "FAIL") << '\n';
    std::cout << "Triangle count     : " << (triangleCheck ? "PASS" : "FAIL") << '\n';
    std::cout << "Tetrahedron count  : " << (tetraCheck ? "PASS" : "FAIL") << '\n';
    std::cout << "Hot boundary       : " << (hotCheck ? "PASS" : "FAIL") << '\n';
    std::cout << "Cold boundary      : " << (coldCheck ? "PASS" : "FAIL") << '\n';
    std::cout << "Insulated boundary : " << (insulatedCheck ? "PASS" : "FAIL") << '\n';

    if (nodeCheck && triangleCheck && tetraCheck &&
        hotCheck && coldCheck && insulatedCheck) {
        std::cout << "\nOVERALL STATUS: PASS\n";
        return 0;
    }

    std::cout << "\nOVERALL STATUS: FAIL\n";
    return 1;
}
