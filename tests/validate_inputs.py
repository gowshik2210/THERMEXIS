
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

geometry_path = ROOT / "geometry" / "l_shape_geometry.json"
thermal_path = ROOT / "geometry" / "thermal_problem.json"


def load_json(path):
    if not path.exists():
        raise FileNotFoundError(f"Missing file: {path}")

    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def calculate_polygon_area(points):
    area = 0.0
    n = len(points)

    for i in range(n):
        x1, y1 = points[i]
        x2, y2 = points[(i + 1) % n]
        area += x1 * y2 - x2 * y1

    return abs(area) / 2.0


def main():
    geometry = load_json(geometry_path)
    thermal = load_json(thermal_path)

    points = geometry["polygon_xy"]
    dimensions = geometry["dimensions"]
    extrusion = geometry["extrusion"]

    area = calculate_polygon_area(points)
    thickness = extrusion["end"] - extrusion["start"]
    volume = area * thickness

    expected_area = geometry["expected_geometry"][
        "cross_section_area_mm2"
    ]
    expected_volume = geometry["expected_geometry"][
        "volume_mm3"
    ]

    assert len(points) == 6, "Unexpected polygon vertex count"
    assert abs(area - expected_area) < 1e-9, "Area mismatch"
    assert abs(volume - expected_volume) < 1e-9, "Volume mismatch"

    assert dimensions["overall_length"] == 100.0
    assert dimensions["overall_width"] == 100.0
    assert dimensions["thickness"] == 20.0

    material = thermal["material"]
    boundaries = thermal["boundary_conditions"]

    assert material["thermal_conductivity_W_mK"] > 0
    assert boundaries["hot_terminal"]["temperature_C"] == 100.0
    assert boundaries["cold_terminal"]["temperature_C"] == 25.0
    assert boundaries["remaining_external_surfaces"]["type"] == "insulated"

    print("THERMEXIS INPUT VALIDATION")
    print("--------------------------")
    print(f"Polygon vertices : {len(points)}")
    print(f"Cross-section   : {area:.2f} mm^2")
    print(f"Thickness       : {thickness:.2f} mm")
    print(f"Volume          : {volume:.2f} mm^3")
    print(f"Material        : {material['name']}")
    print(f"Conductivity    : {material['thermal_conductivity_W_mK']} W/m.K")
    print("Boundary checks : PASS")
    print("Overall status  : PASS")


if __name__ == "__main__":
    main()
