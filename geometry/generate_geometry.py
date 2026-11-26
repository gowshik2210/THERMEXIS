
import json
from pathlib import Path

import numpy as np
import plotly.graph_objects as go

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "geometry" / "l_shape_geometry.json"
OUTPUT = ROOT / "geometry" / "l_shape_geometry.html"


def load_geometry():
    with CONFIG.open("r", encoding="utf-8") as file:
        return json.load(file)


def generate_mesh(config):
    points = np.array(config["polygon_xy"], dtype=float)

    thickness = (
        config["extrusion"]["end"]
        - config["extrusion"]["start"]
    )

    z0 = config["extrusion"]["start"]
    z1 = config["extrusion"]["end"]

    n = len(points)

    vertices = []

    for z in (z0, z1):
        for x, y in points:
            vertices.append([x, y, z])

    vertices = np.array(vertices)

    faces = []

    # Bottom and top polygon faces.
    for i in range(1, n - 1):
        faces.append([0, i + 1, i])
        faces.append([n, n + i, n + i + 1])

    # Side faces.
    for i in range(n):
        j = (i + 1) % n

        faces.append([i, j, n + j])
        faces.append([i, n + j, n + i])

    return vertices, np.array(faces)


def main():
    config = load_geometry()

    vertices, faces = generate_mesh(config)

    fig = go.Figure(
        data=[
            go.Mesh3d(
                x=vertices[:, 0],
                y=vertices[:, 1],
                z=vertices[:, 2],
                i=faces[:, 0],
                j=faces[:, 1],
                k=faces[:, 2],
                color="#2796D2",
                opacity=0.85,
                flatshading=True,
                name="L-shaped solid"
            )
        ]
    )

    fig.update_layout(
        title="THERMEXIS - L-shaped 3D Geometry",
        scene=dict(
            xaxis_title="X (mm)",
            yaxis_title="Y (mm)",
            zaxis_title="Z (mm)",
            aspectmode="data"
        ),
        template="plotly_white"
    )

    fig.write_html(OUTPUT)

    print("THERMEXIS GEOMETRY GENERATION")
    print("-----------------------------")
    print(f"Vertices: {len(vertices)}")
    print(f"Triangles: {len(faces)}")
    print(f"Thickness: {config['dimensions']['thickness']} mm")
    print(f"Output: {OUTPUT}")
    print("Status: SUCCESS")


if __name__ == "__main__":
    main()
