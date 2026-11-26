
from pathlib import Path
from io import BytesIO
import json
import math
import xml.sax.saxutils as xml_escape

import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    Image,
    PageBreak,
    KeepTogether,
)


# --------------------------------------------------
# PATHS AND PROJECT CONSTANTS
# --------------------------------------------------

ROOT_DIR = Path(__file__).resolve().parents[1]
RESULTS_DIR = ROOT_DIR / "results"
CONVERGENCE_DIR = RESULTS_DIR / "convergence"
BENCHMARK_DIR = RESULTS_DIR / "performance_benchmark"
METADATA_DIR = RESULTS_DIR / "solver_metadata"

OUTPUT_NAME = "THERMEXIS_Engineering_Report.pdf"

SOLVERS = ("FEM", "FVM", "FDM")

SOLVER_FILES = {
    "FEM": RESULTS_DIR / "fem_temperature.csv",
    "FVM": RESULTS_DIR / "fvm_temperature.csv",
    "FDM": RESULTS_DIR / "fdm_temperature.csv",
}

SOLVER_DESCRIPTIONS = {
    "FEM": "Finite Element Method",
    "FVM": "Finite Volume Method",
    "FDM": "Finite Difference Method",
}


# --------------------------------------------------
# DATA HELPERS
# --------------------------------------------------

def read_csv(path):
    path = Path(path)

    if not path.exists():
        return pd.DataFrame()

    try:
        return pd.read_csv(path)
    except Exception:
        return pd.DataFrame()


def read_metadata(solver):
    path = METADATA_DIR / f"{solver.lower()}_metadata.json"

    if not path.exists():
        return {}

    try:
        with open(path, "r", encoding="utf-8") as file:
            return json.load(file)
    except Exception:
        return {}


def safe_float(value, digits=4):
    try:
        number = float(value)

        if not math.isfinite(number):
            return "N/A"

        return f"{number:.{digits}f}"
    except (TypeError, ValueError):
        return "N/A"


def paragraph_text(value):
    return xml_escape.escape(str(value))


def get_dataframe_stats(dataframe):
    if dataframe.empty or "Temperature_C" not in dataframe.columns:
        return None

    temperature = pd.to_numeric(
        dataframe["Temperature_C"],
        errors="coerce",
    ).dropna()

    if temperature.empty:
        return None

    return {
        "count": len(temperature),
        "minimum": float(temperature.min()),
        "maximum": float(temperature.max()),
        "average": float(temperature.mean()),
    }


# --------------------------------------------------
# PDF STYLES
# --------------------------------------------------

def create_styles():
    styles = getSampleStyleSheet()

    styles.add(
        ParagraphStyle(
            name="ReportTitle",
            parent=styles["Title"],
            fontName="Helvetica-Bold",
            fontSize=27,
            leading=34,
            alignment=TA_CENTER,
            textColor=colors.HexColor("#123456"),
            spaceAfter=12,
        )
    )

    styles.add(
        ParagraphStyle(
            name="ReportSubtitle",
            parent=styles["Normal"],
            fontSize=12,
            leading=18,
            alignment=TA_CENTER,
            textColor=colors.HexColor("#526579"),
        )
    )

    styles.add(
        ParagraphStyle(
            name="SectionHeading",
            parent=styles["Heading1"],
            fontSize=17,
            leading=22,
            textColor=colors.HexColor("#123456"),
            spaceBefore=12,
            spaceAfter=9,
        )
    )

    styles.add(
        ParagraphStyle(
            name="SubHeading",
            parent=styles["Heading2"],
            fontSize=12,
            leading=16,
            textColor=colors.HexColor("#176B87"),
            spaceBefore=9,
            spaceAfter=5,
        )
    )

    styles.add(
        ParagraphStyle(
            name="BodyCustom",
            parent=styles["BodyText"],
            fontSize=9,
            leading=14,
            spaceAfter=7,
        )
    )

    styles.add(
        ParagraphStyle(
            name="SmallNote",
            parent=styles["BodyText"],
            fontSize=7.5,
            leading=11,
            textColor=colors.HexColor("#526579"),
            spaceAfter=5,
        )
    )

    return styles


# --------------------------------------------------
# TABLE HELPER
# --------------------------------------------------

def make_table(data, widths=None):
    table = Table(
        data,
        colWidths=widths,
        repeatRows=1,
        hAlign="LEFT",
    )

    table.setStyle(
        TableStyle(
            [
                (
                    "BACKGROUND",
                    (0, 0),
                    (-1, 0),
                    colors.HexColor("#123456"),
                ),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
                ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                ("LEADING", (0, 0), (-1, -1), 10),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [
                    colors.white,
                    colors.HexColor("#F1F5F9"),
                ]),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )

    return table


# --------------------------------------------------
# GEOMETRY ILLUSTRATION
# --------------------------------------------------

def create_geometry_figure():
    figure = plt.figure(figsize=(8, 5))
    axis = figure.add_subplot(111, projection="3d")

    polygon = [
        (0, 0),
        (100, 0),
        (100, 50),
        (50, 50),
        (50, 100),
        (0, 100),
    ]

    thickness = 20

    bottom = [(x, y, 0) for x, y in polygon]
    top = [(x, y, thickness) for x, y in polygon]

    faces = [
        bottom,
        top,
    ]

    for index in range(len(polygon)):
        next_index = (index + 1) % len(polygon)

        faces.append(
            [
                bottom[index],
                bottom[next_index],
                top[next_index],
                top[index],
            ]
        )

    collection = Poly3DCollection(
        faces,
        alpha=0.72,
        edgecolor="black",
        linewidth=0.8,
    )

    axis.add_collection3d(collection)

    axis.set_xlim(0, 100)
    axis.set_ylim(0, 100)
    axis.set_zlim(0, 25)

    axis.set_xlabel("X (mm)")
    axis.set_ylabel("Y (mm)")
    axis.set_zlabel("Z (mm)")

    axis.set_title("L-shaped 3D Thermal Analysis Geometry")
    axis.view_init(elev=25, azim=-55)

    figure.tight_layout()

    output = BytesIO()
    figure.savefig(output, format="png", dpi=180, bbox_inches="tight")
    plt.close(figure)
    output.seek(0)

    return output


# --------------------------------------------------
# TEMPERATURE DISTRIBUTION CHARTS
# --------------------------------------------------

def create_temperature_figure(dataframe, solver):
    required = {
        "X_mm",
        "Y_mm",
        "Temperature_C",
    }

    if not required.issubset(dataframe.columns):
        return None

    figure, axis = plt.subplots(figsize=(8, 4.5))

    scatter = axis.scatter(
        dataframe["X_mm"],
        dataframe["Y_mm"],
        c=dataframe["Temperature_C"],
        s=12,
        cmap="inferno",
        alpha=0.85,
    )

    colorbar = figure.colorbar(scatter, ax=axis)
    colorbar.set_label("Temperature (C)")

    axis.set_title(f"{solver} Temperature Distribution")
    axis.set_xlabel("X coordinate (mm)")
    axis.set_ylabel("Y coordinate (mm)")
    axis.set_aspect("equal", adjustable="box")

    figure.tight_layout()

    output = BytesIO()
    figure.savefig(output, format="png", dpi=170, bbox_inches="tight")
    plt.close(figure)
    output.seek(0)

    return output


# --------------------------------------------------
# PERFORMANCE CHART
# --------------------------------------------------

def create_benchmark_figure(benchmark):
    if benchmark.empty:
        return None

    required = {
        "solver",
        "level",
        "median_solver_time_ms",
    }

    if not required.issubset(benchmark.columns):
        return None

    figure, axis = plt.subplots(figsize=(8, 4.5))

    pivot = benchmark.pivot(
        index="solver",
        columns="level",
        values="median_solver_time_ms",
    )

    pivot.plot(kind="bar", ax=axis)

    axis.set_title("Repeated Benchmark: Median Solver Time")
    axis.set_xlabel("Solver")
    axis.set_ylabel("Median solver time (ms)")
    axis.set_yscale("log")
    axis.legend(title="Mesh level")
    axis.tick_params(axis="x", rotation=0)

    figure.tight_layout()

    output = BytesIO()
    figure.savefig(output, format="png", dpi=170, bbox_inches="tight")
    plt.close(figure)
    output.seek(0)

    return output


# --------------------------------------------------
# FEM CONVERGENCE CHART
# --------------------------------------------------

def create_convergence_figure(convergence):
    if convergence.empty:
        return None

    required = {"level", "RMSE_C"}

    if not required.issubset(convergence.columns):
        return None

    order = ["coarse", "medium", "fine"]

    data = convergence[
        convergence["level"].isin(order)
    ].copy()

    if data.empty:
        return None

    data["level"] = pd.Categorical(
        data["level"],
        categories=order,
        ordered=True,
    )

    data = data.sort_values("level")

    figure, axis = plt.subplots(figsize=(8, 4.5))

    axis.plot(
        data["level"].astype(str),
        data["RMSE_C"],
        marker="o",
    )

    axis.set_title("FEM Mesh Self-Convergence")
    axis.set_xlabel("Mesh level")
    axis.set_ylabel("RMSE against very-fine FEM reference (C)")
    axis.grid(True, alpha=0.3)

    figure.tight_layout()

    output = BytesIO()
    figure.savefig(output, format="png", dpi=170, bbox_inches="tight")
    plt.close(figure)
    output.seek(0)

    return output


# --------------------------------------------------
# REPORT CONTENT
# --------------------------------------------------

def build_report(story, styles):
    def heading(text):
        story.append(Paragraph(text, styles["SectionHeading"]))

    def subheading(text):
        story.append(Paragraph(text, styles["SubHeading"]))

    def body(text):
        story.append(Paragraph(text, styles["BodyCustom"]))

    def note(text):
        story.append(Paragraph(text, styles["SmallNote"]))

    def add_image(image_buffer, width=165 * mm, height=95 * mm):
        if image_buffer is not None:
            story.append(
                Image(
                    image_buffer,
                    width=width,
                    height=height,
                    kind="proportional",
                )
            )
            story.append(Spacer(1, 5 * mm))

    # Load production results.
    results = {}

    for solver in SOLVERS:
        dataframe = read_csv(SOLVER_FILES[solver])
        metadata = read_metadata(solver)

        results[solver] = {
            "dataframe": dataframe,
            "metadata": metadata,
            "stats": get_dataframe_stats(dataframe),
        }

    mesh = read_csv(CONVERGENCE_DIR / "mesh_summary.csv")
    pairwise = read_csv(
        CONVERGENCE_DIR / "pairwise_temperature_comparison.csv"
    )
    reference = read_csv(
        CONVERGENCE_DIR / "reference_accuracy_comparison.csv"
    )
    benchmark = read_csv(
        BENCHMARK_DIR / "performance_summary.csv"
    )

    fem_convergence = read_csv(
        CONVERGENCE_DIR / "fem_mesh_convergence.csv"
    )

    # --------------------------------------------------
    # COVER PAGE
    # --------------------------------------------------

    story.append(Spacer(1, 35 * mm))

    story.append(
        Paragraph("THERMEXIS", styles["ReportTitle"])
    )

    story.append(
        Paragraph(
            "ADVANCED THERMAL SIMULATION<br/>"
            "AND SOLVER ANALYSIS PLATFORM",
            styles["ReportSubtitle"],
        )
    )

    story.append(Spacer(1, 15 * mm))

    add_image(
        create_geometry_figure(),
        width=145 * mm,
        height=95 * mm,
    )

    story.append(Spacer(1, 10 * mm))

    story.append(
        Paragraph(
            "<b>Engineering Report</b><br/>"
            "Comparative Evaluation of FEM, FVM and FDM "
            "for Steady-State Thermal Conduction",
            styles["ReportSubtitle"],
        )
    )

    story.append(Spacer(1, 12 * mm))

    story.append(
        Paragraph(
            "Prepared by: THERMEXIS Project Team<br/>"
            "Report date: 26 November 2026",
            styles["ReportSubtitle"],
        )
    )

    story.append(PageBreak())

    # --------------------------------------------------
    # EXECUTIVE SUMMARY
    # --------------------------------------------------

    heading("1. Executive Summary")

    body(
        "THERMEXIS is a thermal simulation platform developed to "
        "implement and compare three numerical approaches for "
        "steady-state heat conduction: the Finite Element Method "
        "(FEM), Finite Volume Method (FVM), and Finite Difference "
        "Method (FDM). All three methods are applied to the same "
        "L-shaped three-dimensional solid and thermal boundary "
        "conditions."
    )

    body(
        "The study evaluates temperature distributions, numerical "
        "convergence evidence, solver execution time, and heat "
        "conservation indicators where available. The purpose is "
        "to understand the trade-off between geometric flexibility, "
        "computational cost, and numerical behaviour."
    )

    body(
        "The benchmark results show that FDM has the lowest measured "
        "solver time for the tested coarse and medium structured-grid "
        "cases. FEM offers an unstructured tetrahedral approach with "
        "documented mesh self-convergence. FVM provides a cell-centred "
        "conservative formulation and explicit terminal heat-rate "
        "balance reporting, at a substantially higher runtime in "
        "the tested implementation."
    )

    note(
        "The benchmark and baseline metadata runs are separate "
        "measurement sets. Their execution times are not combined."
    )

    # --------------------------------------------------
    # GEOMETRY AND MODEL
    # --------------------------------------------------

    heading("2. Geometry and Physical Model")

    body(
        "The test object is an L-shaped solid formed by extruding "
        "a six-vertex two-dimensional L-shaped polygon through "
        "a thickness of 20 mm."
    )

    add_image(create_geometry_figure())

    geometry_rows = [
        ["Parameter", "Value"],
        ["Overall X extent", "100 mm"],
        ["Overall Y extent", "100 mm"],
        ["Extrusion thickness", "20 mm"],
        ["Cross-sectional area", "7,500 mm2"],
        ["Solid volume", "150,000 mm3"],
        ["Material", "Aluminium"],
        ["Thermal conductivity", "205 W/mK"],
        ["Heat generation", "0 W/m3"],
        ["Hot terminal", "100 C at x maximum"],
        ["Cold terminal", "25 C at y maximum"],
        ["Other exterior faces", "Insulated"],
    ]

    story.append(make_table(geometry_rows, [65 * mm, 95 * mm]))

    subheading("2.1 Governing Equation")

    body(
        "The steady-state heat conduction equation is:"
    )

    body(
        "<b>div(k grad T) + Q = 0</b>"
    )

    body(
        "For constant thermal conductivity and zero internal heat "
        "generation, the governing equation reduces to the Laplace "
        "equation:"
    )

    body("<b>nabla squared T = 0</b>")

    subheading("2.2 Boundary Conditions")

    body(
        "The hot terminal is maintained at 100 C, and the cold "
        "terminal is maintained at 25 C. The remaining exterior "
        "surfaces are treated as insulated boundaries with zero "
        "normal heat flux."
    )

    # --------------------------------------------------
    # SOLVER METHODOLOGIES
    # --------------------------------------------------

    heading("3. Numerical Solver Implementations")

    subheading("3.1 Finite Element Method (FEM)")

    body(
        "FEM divides the three-dimensional L-shaped geometry into "
        "unstructured tetrahedral elements. Linear tetrahedral "
        "shape functions approximate the temperature field inside "
        "each element."
    )

    body(
        "For each tetrahedron, the implementation calculates the "
        "Jacobian, element volume, and shape-function gradients. "
        "The element conduction matrix is assembled using the "
        "thermal conductivity, element volume, and gradient "
        "dot products. Element contributions are assembled into "
        "a global sparse matrix."
    )

    body(
        "Prescribed hot and cold temperatures are imposed as "
        "Dirichlet conditions. Insulated boundaries use the natural "
        "zero-flux Neumann condition. The resulting sparse system "
        "is solved using Eigen's Conjugate Gradient method."
    )

    subheading("3.2 Finite Volume Method (FVM)")

    body(
        "FVM uses a cell-centred tetrahedral control-volume "
        "formulation. Each tetrahedron represents a control volume, "
        "and heat fluxes are evaluated across its faces."
    )

    body(
        "The implementation uses an orthogonal conductance "
        "contribution together with a deferred non-orthogonal "
        "correction. Cell-centred gradients are reconstructed "
        "using weighted least squares and an eigenvalue-based "
        "pseudo-inverse."
    )

    body(
        "The sparse system is solved using Conjugate Gradient. "
        "Under-relaxation is applied during the non-orthogonal "
        "correction iterations. Hot and cold terminal heat rates "
        "are evaluated to calculate a heat-balance error."
    )

    subheading("3.3 Finite Difference Method (FDM)")

    body(
        "FDM uses a structured Cartesian cell-centred grid. A "
        "geometric mask retains cells inside the L-shaped solid "
        "while excluding cells in the missing upper-right region."
    )

    body(
        "The discretization uses six neighbouring cells in the "
        "positive and negative X, Y and Z directions. Conductance "
        "terms are assembled between neighbouring cells. "
        "Dirichlet terminal temperatures are applied through "
        "boundary conductances, while insulated exterior faces "
        "contribute zero heat flux."
    )

    body(
        "The resulting sparse system is solved using Eigen's "
        "Conjugate Gradient method."
    )

    # --------------------------------------------------
    # PRODUCTION RESULTS
    # --------------------------------------------------

    heading("4. Baseline Production Results")

    baseline_rows = [
        [
            "Solver",
            "CSV rows",
            "Minimum C",
            "Maximum C",
            "Average C",
            "Time ms",
        ]
    ]

    for solver in SOLVERS:
        item = results[solver]
        stats = item["stats"]
        metrics = item["metadata"].get("metrics", {})

        if stats is None:
            continue

        baseline_rows.append(
            [
                solver,
                str(stats["count"]),
                safe_float(stats["minimum"]),
                safe_float(stats["maximum"]),
                safe_float(stats["average"]),
                safe_float(metrics.get("TIME_MS")),
            ]
        )

    story.append(
        make_table(
            baseline_rows,
            [
                22 * mm,
                22 * mm,
                25 * mm,
                25 * mm,
                25 * mm,
                25 * mm,
            ],
        )
    )

    note(
        "These values are derived from the saved production CSV "
        "files and their corresponding solver metadata. FEM rows "
        "represent nodes, while FVM and FDM rows represent cells."
    )

    for solver in SOLVERS:
        dataframe = results[solver]["dataframe"]

        if dataframe.empty:
            continue

        subheading(f"4.{SOLVERS.index(solver) + 1} {solver} Temperature Field")

        stats = results[solver]["stats"]

        body(
            f"{SOLVER_DESCRIPTIONS[solver]} produced "
            f"{stats['count']} temperature records. "
            f"The saved distribution ranges from "
            f"{safe_float(stats['minimum'])} C to "
            f"{safe_float(stats['maximum'])} C, with an average "
            f"of {safe_float(stats['average'])} C."
        )

        add_image(create_temperature_figure(dataframe, solver))

    # --------------------------------------------------
    # CONVERGENCE
    # --------------------------------------------------

    heading("5. Mesh and Grid Convergence Study")

    body(
        "The tetrahedral mesh study contains coarse, medium, fine "
        "and very-fine mesh levels. The structured FDM grid uses "
        "10 mm, 5 mm and 2.5 mm spacing for its coarse, medium "
        "and fine cases respectively."
    )

    if not mesh.empty:
        mesh_rows = [
            [
                "Level",
                "Target size mm",
                "Nodes",
                "Tetrahedra",
            ]
        ]

        for _, row in mesh.iterrows():
            mesh_rows.append(
                [
                    str(row["level"]),
                    safe_float(row["target_size_mm"], 2),
                    str(int(row["nodes"])),
                    str(int(row["tetrahedra"])),
                ]
            )

        story.append(
            make_table(
                mesh_rows,
                [35 * mm, 35 * mm, 35 * mm, 40 * mm],
            )
        )

    if not fem_convergence.empty:
        add_image(create_convergence_figure(fem_convergence))

        story.append(
            Paragraph(
                "FEM Self-Convergence Evidence",
                styles["SubHeading"],
            )
        )

        convergence_rows = [
            [
                "Level",
                "Common points",
                "MAE C",
                "RMSE C",
                "Maximum difference C",
            ]
        ]

        for _, row in fem_convergence.iterrows():
            convergence_rows.append(
                [
                    str(row["level"]),
                    str(int(row["common_points"])),
                    safe_float(row["MAE_C"]),
                    safe_float(row["RMSE_C"]),
                    safe_float(row["MAX_ABS_DIFF_C"]),
                ]
            )

        story.append(
            make_table(
                convergence_rows,
                [24 * mm, 28 * mm, 28 * mm, 28 * mm, 45 * mm],
            )
        )

    note(
        "The very-fine FEM solution is a numerical reference, "
        "not an analytical exact solution. This comparison "
        "measures FEM self-convergence and must not be interpreted "
        "as an independent absolute-error measurement. The "
        "very-fine convergence run is available for FEM only."
    )

    # --------------------------------------------------
    # PAIRWISE COMPARISON
    # --------------------------------------------------

    heading("6. Pairwise Solver Temperature Comparison")

    body(
        "Pairwise comparison evaluates the difference between "
        "two solver temperature fields at common physical "
        "comparison points. Mean Absolute Error (MAE), Root "
        "Mean Square Error (RMSE), and maximum absolute "
        "difference are used as agreement indicators."
    )

    if not pairwise.empty:
        pair_rows = [
            [
                "Level",
                "Solver pair",
                "Points",
                "MAE C",
                "RMSE C",
                "Maximum C",
            ]
        ]

        for _, row in pairwise.iterrows():
            pair_rows.append(
                [
                    str(row["level"]),
                    f"{row['solver_1']}-{row['solver_2']}",
                    str(int(row["common_points"])),
                    safe_float(row["MAE_C"]),
                    safe_float(row["RMSE_C"]),
                    safe_float(row["MAX_ABS_DIFF_C"]),
                ]
            )

        story.append(
            make_table(
                pair_rows,
                [20 * mm, 32 * mm, 22 * mm, 25 * mm, 25 * mm, 30 * mm],
            )
        )

    note(
        "Pairwise agreement does not independently prove "
        "accuracy. Different numerical methods can agree "
        "with one another while sharing discretization errors."
    )

    # --------------------------------------------------
    # REFERENCE COMPARISON
    # --------------------------------------------------

    heading("7. Reference Accuracy Comparison")

    body(
        "The stored reference comparison evaluates solver "
        "temperatures against the very-fine FEM numerical "
        "reference at common points. This is useful for "
        "cross-method comparison, but the reference itself "
        "is numerical rather than analytical."
    )

    if not reference.empty:
        reference_rows = [
            [
                "Solver",
                "Level",
                "Points",
                "MAE C",
                "RMSE C",
                "Maximum C",
            ]
        ]

        for _, row in reference.iterrows():
            reference_rows.append(
                [
                    str(row["solver"]),
                    str(row["level"]),
                    str(int(row["common_points"])),
                    safe_float(row["MAE_C"]),
                    safe_float(row["RMSE_C"]),
                    safe_float(row["MAX_ABS_DIFF_C"]),
                ]
            )

        story.append(
            make_table(
                reference_rows,
                [22 * mm, 22 * mm, 22 * mm, 25 * mm, 25 * mm, 38 * mm],
            )
        )

    # --------------------------------------------------
    # PERFORMANCE BENCHMARK
    # --------------------------------------------------

    heading("8. Repeated Performance Benchmark")

    body(
        "The repeated benchmark contains three successful "
        "runs for each solver at coarse and medium levels. "
        "Median solver time measures the solver execution "
        "interval, while median wall time includes the "
        "additional process-level overhead."
    )

    if not benchmark.empty:
        benchmark_rows = [
            [
                "Solver",
                "Level",
                "Runs",
                "Median solver ms",
                "Median wall ms",
                "Sampled RSS MB",
            ]
        ]

        for _, row in benchmark.iterrows():
            benchmark_rows.append(
                [
                    str(row["solver"]),
                    str(row["level"]),
                    str(int(row["successful_runs"])),
                    safe_float(row["median_solver_time_ms"]),
                    safe_float(row["median_wall_time_ms"]),
                    safe_float(row["median_sampled_peak_rss_mb"]),
                ]
            )

        story.append(
            make_table(
                benchmark_rows,
                [20 * mm, 20 * mm, 18 * mm, 32 * mm, 30 * mm, 32 * mm],
            )
        )

        add_image(create_benchmark_figure(benchmark))

    note(
        "Memory figures are sampled peak RSS values and may "
        "not capture the absolute process peak. FEM has no "
        "reported heat-balance metric in the benchmark data; "
        "a missing value is not equivalent to zero."
    )

    # --------------------------------------------------
    # HEAT BALANCE
    # --------------------------------------------------

    heading("9. Heat Conservation Assessment")

    heat_rows = [
        ["Solver", "Hot heat rate W", "Cold heat rate W", "Balance error %"]
    ]

    for solver in SOLVERS:
        metrics = results[solver]["metadata"].get("metrics", {})

        heat_rows.append(
            [
                solver,
                safe_float(metrics.get("HOT_HEAT_W")),
                safe_float(metrics.get("COLD_HEAT_W")),
                safe_float(metrics.get("HEAT_BALANCE_ERROR_PERCENT")),
            ]
        )

    story.append(
        make_table(
            heat_rows,
            [30 * mm, 40 * mm, 40 * mm, 40 * mm],
        )
    )

    body(
        "The FVM and FDM implementations calculate terminal "
        "heat rates and report a heat-balance error. These "
        "values provide a conservation diagnostic for their "
        "respective discretizations. The current FEM metadata "
        "does not report an equivalent terminal heat-balance "
        "metric, so no FEM value is inferred."
    )

    # --------------------------------------------------
    # SOLVER TRADE-OFFS
    # --------------------------------------------------

    heading("10. Solver Trade-Offs and Engineering Selection")

    tradeoff_rows = [
        ["Criterion", "FEM", "FVM", "FDM"],
        [
            "Discretization",
            "Unstructured tetrahedra",
            "Cell-centred tetrahedra",
            "Structured Cartesian grid",
        ],
        [
            "Geometry suitability",
            "High for complex geometry",
            "High for complex geometry",
            "Best for grid-aligned domains",
        ],
        [
            "Primary strength",
            "Geometric flexibility",
            "Control-volume conservation",
            "Structured-grid efficiency",
        ],
        [
            "Main consideration",
            "Mesh generation and assembly",
            "Face correction cost",
            "Geometry masking and grid alignment",
        ],
    ]

    story.append(
        make_table(
            tradeoff_rows,
            [30 * mm, 45 * mm, 45 * mm, 45 * mm],
        )
    )

    subheading("10.1 Scenario-Based Recommendations")

    body(
        "<b>Quick preliminary analysis:</b> FDM is a suitable "
        "candidate when the geometry aligns with a structured "
        "grid and rapid turnaround is important."
    )

    body(
        "<b>Complex three-dimensional geometry:</b> FEM is a "
        "strong candidate where flexible unstructured meshing "
        "and nodal field representation are important. FVM is "
        "also suitable when control-volume flux conservation "
        "is a primary requirement."
    )

    body(
        "<b>Conservation-focused analysis:</b> FVM is a natural "
        "candidate when explicit control-volume heat-flux "
        "accounting and terminal heat balance are important. "
        "FDM also reports heat balance for its structured-grid "
        "implementation."
    )

    body(
        "<b>Structured or regular geometry:</b> FDM can offer "
        "a simple and computationally efficient formulation "
        "when the geometry is compatible with a Cartesian grid."
    )

    note(
        "These are qualitative engineering recommendations "
        "based on method characteristics and the tested "
        "implementations. They are not universal performance "
        "guarantees or measured probabilities."
    )

    # --------------------------------------------------
    # LIMITATIONS
    # --------------------------------------------------

    heading("11. Limitations and Interpretation")

    body(
        "The comparison uses one L-shaped solid, one aluminium "
        "conductivity value, one pair of terminal temperatures, "
        "and zero internal heat generation. The observed "
        "performance ranking therefore applies to these tested "
        "conditions and implementations only."
    )

    body(
        "The solver outputs use different discretization "
        "representations: FEM reports nodal temperatures, "
        "whereas FVM and FDM report cell-centred temperatures. "
        "Cross-method comparisons therefore require common-point "
        "mapping rather than direct row-by-row comparison."
    )

    body(
        "The available very-fine convergence reference is FEM "
        "only. FVM and FDM convergence evidence is available "
        "for coarse, medium and fine levels. No unsupported "
        "very-fine FVM or FDM result is assumed."
    )

    body(
        "The performance benchmark reports repeated measurements "
        "for coarse and medium levels. These repeated benchmark "
        "medians are distinct from the individual baseline "
        "production-run metadata."
    )

    # --------------------------------------------------
    # CONCLUSION
    # --------------------------------------------------

    heading("12. Conclusion")

    body(
        "THERMEXIS implements three different numerical "
        "approaches for solving the same three-dimensional "
        "steady-state thermal conduction problem. The "
        "comparison demonstrates that solver selection "
        "depends on the geometry, discretization requirements, "
        "conservation needs, and computational constraints."
    )

    body(
        "For the tested benchmark, FDM provides the lowest "
        "measured execution time on the evaluated structured "
        "grids. FEM provides an unstructured finite-element "
        "formulation and documented self-convergence evidence. "
        "FVM provides a cell-centred control-volume formulation "
        "with explicit terminal heat-balance reporting."
    )

    body(
        "No single method is universally optimal. The most "
        "appropriate solver is the one whose numerical "
        "formulation and computational cost best match "
        "the requirements of the engineering problem."
    )

    story.append(Spacer(1, 12 * mm))

    note(
        "End of THERMEXIS Engineering Report."
    )


# --------------------------------------------------
# PDF GENERATION ENTRY POINT
# --------------------------------------------------

def generate_pdf():
    output = BytesIO()

    document = SimpleDocTemplate(
        output,
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title="THERMEXIS Engineering Report",
        author="THERMEXIS",
        subject="FEM FVM FDM Thermal Solver Comparison",
    )

    styles = create_styles()
    story = []

    build_report(story, styles)

    document.build(story)

    output.seek(0)
    return output.getvalue()
