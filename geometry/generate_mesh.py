
import gmsh
import json
from pathlib import Path

# --------------------------------------------------
# 1. PROJECT FILE PATHS
# --------------------------------------------------

ROOT = Path(__file__).resolve().parents[1]

GEOMETRY_FILE = ROOT / "geometry" / "l_shape_geometry.json"
THERMAL_FILE = ROOT / "geometry" / "thermal_problem.json"
MESH_FILE = ROOT / "geometry" / "l_shape_mesh.msh"

with open(GEOMETRY_FILE, "r") as file:
    geometry = json.load(file)

with open(THERMAL_FILE, "r") as file:
    thermal = json.load(file)

print("\nTHERMEXIS 3D COMPUTATIONAL MESH GENERATOR")
print("-----------------------------------------")
print("Geometry:", geometry["geometry_name"])
print("Material:", thermal["material"]["name"])
print("Gmsh:", gmsh.__version__)

# --------------------------------------------------
# 2. INITIALIZE GMSH
# --------------------------------------------------

gmsh.initialize()

try:
    gmsh.model.add("THERMEXIS_L_SHAPE")

    dims = geometry["dimensions"]
    thickness = geometry["extrusion"]["end"] - geometry["extrusion"]["start"]
    z_start = geometry["extrusion"]["start"]

    # --------------------------------------------------
    # 3. CREATE L-SHAPED 2D PROFILE
    # --------------------------------------------------

    points = geometry["polygon_xy"]
    point_tags = []

    for x, y in points:
        point_tag = gmsh.model.geo.addPoint(
            x, y, z_start, 10.0
        )
        point_tags.append(point_tag)

    line_tags = []

    for i in range(len(point_tags)):
        start = point_tags[i]
        end = point_tags[(i + 1) % len(point_tags)]

        line_tag = gmsh.model.geo.addLine(start, end)
        line_tags.append(line_tag)

    curve_loop = gmsh.model.geo.addCurveLoop(line_tags)
    surface = gmsh.model.geo.addPlaneSurface([curve_loop])

    # --------------------------------------------------
    # 4. EXTRUDE INTO 3D SOLID
    # --------------------------------------------------

    extruded_entities = gmsh.model.geo.extrude(
        [(2, surface)],
        0, 0, thickness
    )

    gmsh.model.geo.synchronize()

    volume_tags = [
        tag for dim, tag in extruded_entities if dim == 3
    ]

    if len(volume_tags) != 1:
        raise RuntimeError(
            f"Expected one solid volume, found {len(volume_tags)}"
        )

    volume_tag = volume_tags[0]

    print("\n3D solid construction: PASS")

    # --------------------------------------------------
    # 5. IDENTIFY BOUNDARY SURFACES
    # --------------------------------------------------

    boundary_entities = gmsh.model.getBoundary(
        [(3, volume_tag)],
        combined=False,
        oriented=False,
        recursive=False
    )

    surface_tags = [
        tag for dim, tag in boundary_entities if dim == 2
    ]

    hot_face = []
    cold_face = []
    insulated_faces = []

    tolerance = 1e-5

    hot_coordinate = dims["overall_length"]
    cold_coordinate = dims["overall_width"]

    for tag in surface_tags:
        xmin, ymin, zmin, xmax, ymax, zmax = (
            gmsh.model.getBoundingBox(2, tag)
        )

        # x = maximum face: x from 100, y from 0 to 50
        is_hot = (
            abs(xmin - hot_coordinate) < tolerance
            and abs(xmax - hot_coordinate) < tolerance
        )

        # y = maximum face: y from 100, x from 0 to 50
        is_cold = (
            abs(ymin - cold_coordinate) < tolerance
            and abs(ymax - cold_coordinate) < tolerance
        )

        if is_hot:
            hot_face.append(tag)
        elif is_cold:
            cold_face.append(tag)
        else:
            insulated_faces.append(tag)

    if len(hot_face) != 1:
        raise RuntimeError(
            f"Expected one hot face, found {len(hot_face)}"
        )

    if len(cold_face) != 1:
        raise RuntimeError(
            f"Expected one cold face, found {len(cold_face)}"
        )

    if len(insulated_faces) == 0:
        raise RuntimeError("No insulated surfaces identified")

    # --------------------------------------------------
    # 6. CREATE PHYSICAL GROUPS
    # --------------------------------------------------

    gmsh.model.addPhysicalGroup(3, [volume_tag], 1)
    gmsh.model.setPhysicalName(3, 1, "SOLID_DOMAIN")

    gmsh.model.addPhysicalGroup(2, hot_face, 101)
    gmsh.model.setPhysicalName(2, 101, "HOT_TERMINAL")

    gmsh.model.addPhysicalGroup(2, cold_face, 102)
    gmsh.model.setPhysicalName(2, 102, "COLD_TERMINAL")

    gmsh.model.addPhysicalGroup(2, insulated_faces, 103)
    gmsh.model.setPhysicalName(2, 103, "INSULATED_SURFACES")

    print("\nBOUNDARY IDENTIFICATION")
    print("-----------------------")
    print("Hot faces:", len(hot_face))
    print("Cold faces:", len(cold_face))
    print("Insulated faces:", len(insulated_faces))

    # --------------------------------------------------
    # 7. GENERATE 3D TETRAHEDRAL MESH
    # --------------------------------------------------

    gmsh.option.setNumber("Mesh.MeshSizeMin", 4.0)
    gmsh.option.setNumber("Mesh.MeshSizeMax", 10.0)
    gmsh.option.setNumber("Mesh.ElementOrder", 1)
    gmsh.option.setNumber("Mesh.MshFileVersion", 4.1)

    gmsh.model.mesh.generate(3)

    # --------------------------------------------------
    # 8. VALIDATE MESH
    # --------------------------------------------------

    node_tags, node_coordinates, _ = gmsh.model.mesh.getNodes()

    element_types, element_tags, _ = (
        gmsh.model.mesh.getElements(3)
    )

    total_volume_elements = sum(
        len(tags) for tags in element_tags
    )

    if len(node_tags) == 0 or total_volume_elements == 0:
        raise RuntimeError("Mesh generation produced no volume elements")

    # --------------------------------------------------
    # 9. SAVE MESH
    # --------------------------------------------------

    gmsh.write(str(MESH_FILE))

    print("\nMESH GENERATION RESULTS")
    print("----------------------")
    print("Nodes:", len(node_tags))
    print("3D element types:", element_types)
    print("3D volume elements:", total_volume_elements)
    print("Mesh file:", MESH_FILE)
    print("\nSTATUS: SUCCESS")

finally:
    gmsh.finalize()
