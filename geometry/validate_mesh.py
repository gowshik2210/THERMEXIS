
import gmsh
import json
import math
from pathlib import Path

# --------------------------------------------------
# 1. FILE PATHS
# --------------------------------------------------

ROOT = Path(__file__).resolve().parents[1]

MESH_FILE = ROOT / "geometry" / "l_shape_mesh.msh"
GEOMETRY_FILE = ROOT / "geometry" / "l_shape_geometry.json"

with open(GEOMETRY_FILE, "r") as file:
    geometry = json.load(file)

expected_volume = geometry["expected_geometry"]["volume_mm3"]

print("\nTHERMEXIS MESH VALIDATION")
print("=========================")

# --------------------------------------------------
# 2. OPEN MESH
# --------------------------------------------------

if not MESH_FILE.exists():
    raise FileNotFoundError(f"Mesh not found: {MESH_FILE}")

gmsh.initialize()

try:
    gmsh.option.setNumber("General.Terminal", 0)
    gmsh.open(str(MESH_FILE))

    # --------------------------------------------------
    # 3. NODE VALIDATION
    # --------------------------------------------------

    node_tags, node_coordinates, _ = gmsh.model.mesh.getNodes()

    node_count = len(node_tags)

    # --------------------------------------------------
    # 4. TETRAHEDRAL ELEMENT VALIDATION
    # --------------------------------------------------

    element_types, element_tags, element_nodes = (
        gmsh.model.mesh.getElements(3)
    )

    tetra_count = 0
    tetra_quality = []
    tetra_volumes = []

    for element_type, tags, connectivity in zip(
        element_types, element_tags, element_nodes
    ):
        properties = gmsh.model.mesh.getElementProperties(
            element_type
        )

        element_name = properties[0]
        nodes_per_element = properties[3]

        if not element_name.startswith("Tetrahedron"):
            continue

        tetra_count += len(tags)

        # Compute element quality
        quality = gmsh.model.mesh.getElementQualities(
            tags.tolist(), "minSICN"
        )

        tetra_quality.extend(quality)

        # Compute individual tetrahedron volumes
        volumes = gmsh.model.mesh.getElementQualities(
            tags.tolist(), "volume"
        )

        tetra_volumes.extend(volumes)

    # --------------------------------------------------
    # 5. VOLUME VALIDATION
    # --------------------------------------------------

    total_mesh_volume = sum(tetra_volumes)

    volume_error = abs(
        total_mesh_volume - expected_volume
    )

    volume_error_percent = (
        volume_error / expected_volume
    ) * 100 if expected_volume else math.inf

    # --------------------------------------------------
    # 6. ELEMENT QUALITY STATISTICS
    # --------------------------------------------------

    if tetra_quality:
        minimum_quality = min(tetra_quality)
        maximum_quality = max(tetra_quality)
        average_quality = sum(tetra_quality) / len(tetra_quality)
    else:
        minimum_quality = 0
        maximum_quality = 0
        average_quality = 0

    # --------------------------------------------------
    # 7. PHYSICAL GROUP VALIDATION
    # --------------------------------------------------

    physical_groups = {}

    for dim, tag in gmsh.model.getPhysicalGroups():
        name = gmsh.model.getPhysicalName(dim, tag)

        entities = gmsh.model.getEntitiesForPhysicalGroup(
            dim, tag
        )

        physical_groups[name] = {
            "dimension": dim,
            "entity_count": len(entities)
        }

    required_groups = [
        "SOLID_DOMAIN",
        "HOT_TERMINAL",
        "COLD_TERMINAL",
        "INSULATED_SURFACES"
    ]

    groups_pass = all(
        name in physical_groups
        and physical_groups[name]["entity_count"] > 0
        for name in required_groups
    )

    # --------------------------------------------------
    # 8. FINAL VALIDATION
    # --------------------------------------------------

    nodes_pass = node_count > 0
    tetra_pass = tetra_count > 0
    quality_pass = (
        bool(tetra_quality)
        and minimum_quality > 0
    )

    volume_pass = volume_error_percent < 0.1

    overall_pass = all([
        nodes_pass,
        tetra_pass,
        quality_pass,
        volume_pass,
        groups_pass
    ])

    # --------------------------------------------------
    # 9. REPORT
    # --------------------------------------------------

    print("\nMESH STATISTICS")
    print("-------------------------")
    print("Total nodes:", node_count)
    print("Tetrahedral elements:", tetra_count)

    print("\nELEMENT QUALITY (minSICN)")
    print("-------------------------")
    print(f"Minimum quality: {minimum_quality:.6f}")
    print(f"Maximum quality: {maximum_quality:.6f}")
    print(f"Average quality: {average_quality:.6f}")

    print("\nVOLUME VALIDATION")
    print("-------------------------")
    print(f"Expected volume: {expected_volume:.3f} mm3")
    print(f"Mesh volume: {total_mesh_volume:.3f} mm3")
    print(f"Volume error: {volume_error_percent:.6f}%")

    print("\nPHYSICAL GROUPS")
    print("-------------------------")

    for name, details in physical_groups.items():
        print(
            f"{name}: "
            f"{details['entity_count']} entities "
            f"(dimension {details['dimension']})"
        )

    print("\nVALIDATION CHECKS")
    print("-------------------------")
    print("Nodes:", "PASS" if nodes_pass else "FAIL")
    print("Tetrahedra:", "PASS" if tetra_pass else "FAIL")
    print("Element quality:", "PASS" if quality_pass else "FAIL")
    print("Volume accuracy:", "PASS" if volume_pass else "FAIL")
    print("Physical groups:", "PASS" if groups_pass else "FAIL")

    print("\nOVERALL STATUS:", "PASS" if overall_pass else "FAIL")

    if not overall_pass:
        raise RuntimeError("Mesh validation failed. Check the report above.")

finally:
    gmsh.finalize()
