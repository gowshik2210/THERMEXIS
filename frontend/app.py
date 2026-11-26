

import sys
from pathlib import Path
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st
import pandas as pd
import plotly.express as px
import streamlit.components.v1 as components

FRONTEND_DIR = Path(__file__).resolve().parent
ROOT_DIR = FRONTEND_DIR.parent

sys.path.insert(0, str(FRONTEND_DIR))

from config import (
    SOLVERS,
    RESULTS_DIR,
    GEOMETRY_DIR,
    DEFAULT_GRID_SPACING_MM,
    CONDUCTIVITY,
    HOT_TEMPERATURE,
    COLD_TEMPERATURE,
)

from solver_runner import run_solver, load_solver_result
from report_generator import generate_pdf


st.set_page_config(
    page_title="THERMEXIS | Thermal Simulation",
    page_icon="🌡️",
    layout="wide",
    initial_sidebar_state="expanded",
)


# --------------------------------------------------
# THEME
# --------------------------------------------------

st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

    html, body, [class*="css"] {
        font-family: 'Inter', sans-serif;
    }

    .stApp {
        background: #080D18;
        color: #E8EEF8;
    }

    [data-testid="stSidebar"] {
        background: #0D1524;
        border-right: 1px solid #243149;
    }

    /* COMPACT METRIC CARDS */

    [data-testid="stMetric"] {
        background: #111D30;
        border: 1px solid #243149;
        padding: 12px 14px;
        border-radius: 12px;
        min-width: 0;
        overflow: hidden;
    }

    [data-testid="stMetricLabel"] {
        font-size: 0.82rem !important;
        color: #A7B7CD !important;
    }

    [data-testid="stMetricValue"] {
        color: #F1F5F9 !important;
        font-size: 1.3rem !important;
        line-height: 1.4 !important;
        white-space: nowrap !important;
        overflow: hidden !important;
        text-overflow: ellipsis !important;
    }

    [data-testid="stMetricValue"] div {
        font-size: 1.3rem !important;
        line-height: 1.4 !important;
    }

    [data-testid="stMetricDelta"] {
        font-size: 0.75rem !important;
    }

    .hero {
        padding: 26px;
        border-radius: 16px;
        background: linear-gradient(120deg, #12233B, #101827);
        border: 1px solid #263C5C;
        margin-bottom: 22px;
    }

    .hero h1 {
        font-size: 34px;
        font-weight: 800;
        margin-bottom: 5px;
        color: #F8FAFC;
    }

    .hero p {
        color: #A7B7CD;
        margin-bottom: 0;
    }

    .section-title {
        color: #E5EDF8;
        font-size: 21px;
        font-weight: 700;
        margin-top: 16px;
        margin-bottom: 12px;
    }

    .solver-card {
        background: #111D30;
        border: 1px solid #263A56;
        border-radius: 13px;
        padding: 18px;
        min-height: 125px;
    }

    .solver-card h3 {
        margin: 0;
        color: #F1F5F9;
    }

    .solver-card p {
        color: #9CAFC8;
        font-size: 13px;
    }

    .stButton > button {
        border-radius: 9px;
        font-weight: 600;
        min-height: 42px;
    }

    div[data-testid="stAlert"] {
        border-radius: 10px;
    }

    </style>
    """,
    unsafe_allow_html=True,
)


# --------------------------------------------------
# SIDEBAR
# --------------------------------------------------

st.sidebar.markdown("## 🌡️ THERMEXIS")
st.sidebar.caption("ADVANCED THERMAL SIMULATION PLATFORM")
st.sidebar.divider()

pages = [
    "Dashboard",
    "Geometry Viewer",
    "FEM Simulation",
    "FVM Simulation",
    "FDM Simulation",
    "Solver Comparison",
    "Solver Intelligence",
    "Reports & Export",
]

page = st.sidebar.radio(
    "NAVIGATION",
    pages,
    label_visibility="visible",
)

st.sidebar.divider()

st.sidebar.markdown("### PHYSICAL MODEL")
st.sidebar.caption("Material: Aluminium")
st.sidebar.caption(f"Conductivity: {CONDUCTIVITY} W/(m·K)")
st.sidebar.caption(f"Hot terminal: {HOT_TEMPERATURE} °C")
st.sidebar.caption(f"Cold terminal: {COLD_TEMPERATURE} °C")
st.sidebar.caption("Geometry: 3D L-shaped solid")

st.sidebar.divider()
st.sidebar.caption("THERMEXIS v1.0.0")


# --------------------------------------------------
# COMMON FUNCTIONS
# --------------------------------------------------

def show_hero(title, subtitle):
    st.markdown(
        f"""
        <div class="hero">
            <h1>{title}</h1>
            <p>{subtitle}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def show_temperature_chart(dataframe, solver_name):

    chart = px.scatter_3d(
        dataframe,
        x="X_mm",
        y="Y_mm",
        z="Z_mm",
        color="Temperature_C",
        color_continuous_scale="Turbo",
        hover_data=["Temperature_C"],
        title=f"{solver_name} Temperature Distribution",
    )

    chart.update_layout(
        template="plotly_dark",
        paper_bgcolor="#111D30",
        plot_bgcolor="#111D30",
        font_color="#E8EEF8",
        height=560,
        margin=dict(l=0, r=0, t=50, b=0),
        scene=dict(
            xaxis_title="X (mm)",
            yaxis_title="Y (mm)",
            zaxis_title="Z (mm)",
            aspectmode="data",
        ),
    )

    st.plotly_chart(chart, use_container_width=True)


def show_solver_metrics(result):

    metrics = result["metadata"]["metrics"]

    columns = st.columns(4)

    display_items = [
        ("Minimum Temperature", "MIN_TEMP", "°C"),
        ("Maximum Temperature", "MAX_TEMP", "°C"),
        ("Average Temperature", "AVG_TEMP", "°C"),
        ("Execution Time", "TIME_MS", "ms"),
    ]

    for column, (label, key, unit) in zip(columns, display_items):

        value = metrics.get(key)

        if value is not None:
            formatted_value = f"{float(value):,.2f} {unit}"
            column.metric(label, formatted_value)
        else:
            column.metric(label, "N/A")
CONVERGENCE_DIR = ROOT_DIR / "results" / "convergence"
SOLVER_RUNS_DIR = CONVERGENCE_DIR / "solver_runs"
BENCHMARK_DIR = ROOT_DIR / "results" / "performance_benchmark"
def get_current_session_results():

    solver_names = ("FEM", "FVM", "FDM")
    current_results = {}

    for solver in solver_names:

        run_completed = st.session_state.get(
            f"{solver}_run_completed",
            False,
        )

        result = st.session_state.get(
            f"{solver}_result"
        )

        if not run_completed or result is None:
            continue

        metadata = result.get("metadata", {})
        dataframe = result.get("dataframe")

        if metadata.get("status") != "SUCCESS":
            continue

        if dataframe is None or dataframe.empty:
            continue

        current_results[solver] = {
            "metadata": metadata,
            "dataframe": dataframe.copy(),
            "metrics": metadata.get("metrics", {}).copy(),
        }

    return current_results




def load_comparison_temperature_data(results):

    data = {}

    for solver, result in results.items():

        if result is None:
            continue

        df = result["dataframe"].copy()

        required = {
            "X_mm", "Y_mm", "Z_mm", "Temperature_C"
        }

        missing = required - set(df.columns)

        if missing:
            raise ValueError(
                f"{solver} result missing columns: {sorted(missing)}"
            )

        if df[list(required)].isnull().any().any():
            raise ValueError(
                f"{solver} result contains missing values."
            )

        data[solver] = df

    return data


def show_comparison_temperature_plot(data):

    solvers = list(data.keys())
    count = len(solvers)

    fig = make_subplots(
        rows=1,
        cols=count,
        specs=[[{"type": "scene"} for _ in solvers]],
        subplot_titles=[
            f"{solver} Temperature Distribution"
            for solver in solvers
        ],
        horizontal_spacing=0.04,
    )

    for column, solver in enumerate(solvers, start=1):

        df = data[solver]

        fig.add_trace(
            go.Scatter3d(
                x=df["X_mm"],
                y=df["Y_mm"],
                z=df["Z_mm"],
                mode="markers",
                marker=dict(
                    size=2.8,
                    color=df["Temperature_C"],
                    colorscale="Turbo",
                    cmin=25,
                    cmax=100,
                    showscale=(column == count),
                    colorbar=dict(
                        title="Temperature (°C)",
                        x=1.02,
                    ),
                    opacity=0.95,
                ),
                name=solver,
                showlegend=False,
                hovertemplate=(
                    "X: %{x:.2f} mm<br>"
                    "Y: %{y:.2f} mm<br>"
                    "Z: %{z:.2f} mm<br>"
                    "Temperature: %{marker.color:.3f} °C"
                    f"<extra>{solver}</extra>"
                ),
            ),
            row=1,
            col=column,
        )

        fig.update_scenes(
            dict(
                xaxis_title="X (mm)",
                yaxis_title="Y (mm)",
                zaxis_title="Z (mm)",
                aspectmode="data",
                bgcolor="#111D30",
                xaxis=dict(gridcolor="#334155"),
                yaxis=dict(gridcolor="#334155"),
                zaxis=dict(gridcolor="#334155"),
            ),
            row=1,
            col=column,
        )

    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="#111D30",
        plot_bgcolor="#111D30",
        font_color="#E8EEF8",
        height=590,
        margin=dict(l=0, r=80, t=65, b=0),
    )

    st.plotly_chart(
        fig,
        use_container_width=True,
        key="comparison_temperature_plot",
    )




def load_convergence_data(selected_solvers):

    files = {
        "FEM": CONVERGENCE_DIR / "fem_connectivity_validation.csv",
        "FVM": CONVERGENCE_DIR / "fvm_connectivity_validation.csv",
        "FDM": CONVERGENCE_DIR / "fdm_connectivity_validation.csv",
    }

    frames = []

    for solver in selected_solvers:

        path = files[solver]

        if not path.exists():
            st.warning(
                f"{solver} convergence data unavailable. "
                "Its convergence curve will be omitted."
            )
            continue

        df = pd.read_csv(path)

        required = {"level", "MAE_C"}
        missing = required - set(df.columns)

        if missing:
            raise ValueError(
                f"{solver} convergence CSV missing: {sorted(missing)}"
            )

        df = df[["level", "MAE_C"]].copy()
        df["Solver"] = solver

        frames.append(df)

    if not frames:
        return pd.DataFrame(
            columns=["level", "MAE_C", "Solver"]
        )

    result = pd.concat(frames, ignore_index=True)

    result["level"] = pd.Categorical(
        result["level"],
        categories=["coarse", "medium", "fine", "very_fine"],
        ordered=True,
    )

    result["MAE_C"] = pd.to_numeric(
        result["MAE_C"],
        errors="raise",
    )

    return result



def show_convergence_plot(data):

    fig = px.line(
        data,
        x="level",
        y="MAE_C",
        color="Solver",
        markers=True,
        category_orders={
            "level": ["coarse", "medium", "fine", "very_fine"]
        },
        title="Mesh / Grid Convergence",
        labels={
            "level": "Mesh refinement level",
            "MAE_C": "Mean Absolute Error (°C)",
            "Solver": "Numerical method",
        },
    )

    fig.update_traces(
        line=dict(width=3),
        marker=dict(size=9),
    )

    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="#111D30",
        plot_bgcolor="#111D30",
        font_color="#E8EEF8",
        height=430,
        hovermode="x unified",
        legend_title="Solver",
    )

    st.plotly_chart(
        fig,
        use_container_width=True,
        key="solver_convergence_plot",
    )



def load_execution_benchmark(selected_solvers):

    summary_file = BENCHMARK_DIR / "performance_summary.csv"
    raw_file = BENCHMARK_DIR / "benchmark_runs.csv"

    path = summary_file if summary_file.exists() else raw_file

    if not path.exists():
        raise FileNotFoundError(
            "Performance benchmark CSV was not found."
        )

    df = pd.read_csv(path)

    columns = {
        str(column).strip().lower(): column
        for column in df.columns
    }

    def find_column(candidates):
        for candidate in candidates:
            if candidate in columns:
                return columns[candidate]
        return None

    solver_col = find_column(["solver", "solver_name"])
    level_col = find_column(["level", "mesh_level"])
    time_col = find_column([
        "median_solver_time_ms",
        "median_execution_time_ms",
        "median_time_ms",
        "solver_time_ms",
        "execution_time_ms",
        "time_ms",
    ])

    if not all([solver_col, level_col, time_col]):
        raise ValueError(
            "Benchmark CSV is missing required columns. "
            f"Found: {list(df.columns)}"
        )

    result = df[
        [solver_col, level_col, time_col]
    ].copy()

    result.columns = ["Solver", "Level", "Execution_ms"]

    result["Solver"] = (
        result["Solver"].astype(str).str.upper()
    )

    result["Level"] = (
        result["Level"].astype(str).str.lower()
    )

    result["Execution_ms"] = pd.to_numeric(
        result["Execution_ms"],
        errors="coerce",
    )

    result = result.dropna(
        subset=["Solver", "Level", "Execution_ms"]
    )

    result = result[
        result["Solver"].isin(selected_solvers)
        & result["Level"].isin(["coarse", "medium"])
    ]

    result = (
        result.groupby(
            ["Solver", "Level"],
            as_index=False,
        )["Execution_ms"]
        .median()
    )

    return result



def show_execution_time_plot(data):

    fig = px.bar(
        data,
        x="Level",
        y="Execution_ms",
        color="Solver",
        barmode="group",
        category_orders={
            "Level": ["coarse", "medium"]
        },
        title="Solver Execution Time",
        labels={
            "Level": "Mesh resolution",
            "Execution_ms": "Median execution time (ms)",
            "Solver": "Numerical method",
        },
        text_auto=".2f",
    )


    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="#111D30",
        plot_bgcolor="#111D30",
        font_color="#E8EEF8",
        height=450,
        legend_title="Solver",
        yaxis=dict(
            type="log",
            title="Median execution time (ms) – Log Scale",
            gridcolor="#334155",
        ),
        xaxis=dict(
            title="Mesh resolution",
        ),
    )


    st.plotly_chart(
        fig,
        use_container_width=True,
        key="solver_execution_plot",
    )



# --------------------------------------------------
# SIMULATION PAGE
# --------------------------------------------------




def simulation_page(solver_name):

    description = SOLVERS[solver_name]["description"]

    show_hero(
        f"{solver_name} Simulation",
        f"Independent thermal analysis using {description}.",
    )

    st.markdown("### Simulation Configuration")

    col1, col2, col3 = st.columns(3)

    col1.metric("Conductivity", f"{CONDUCTIVITY} W/(m·K)")
    col2.metric("Hot Terminal", f"{HOT_TEMPERATURE} °C")
    col3.metric("Cold Terminal", f"{COLD_TEMPERATURE} °C")

    result_key = f"{solver_name}_result"
    run_key = f"{solver_name}_run_completed"

    if run_key not in st.session_state:
        st.session_state[run_key] = False

    if result_key not in st.session_state:
        st.session_state[result_key] = None

    grid_spacing = DEFAULT_GRID_SPACING_MM

    # -------------------------------------------------
    # FDM GRID SPACING - PERSISTENT SESSION STATE
    # -------------------------------------------------

    if solver_name == "FDM":

        # Persistent value survives navigation between pages.
        if "fdm_grid_spacing_value" not in st.session_state:
            st.session_state["fdm_grid_spacing_value"] = 10.0

        # Recreate the widget state when returning to FDM page.
        if "fdm_grid_spacing_widget" not in st.session_state:
            st.session_state["fdm_grid_spacing_widget"] = (
                st.session_state["fdm_grid_spacing_value"]
            )

        def save_fdm_grid_spacing():
            st.session_state["fdm_grid_spacing_value"] = (
                st.session_state["fdm_grid_spacing_widget"]
            )

        st.selectbox(
            "Structured grid spacing (mm)",
            options=[2.5, 5.0, 10.0],
            format_func=lambda value: f"{value:g} mm",
            help="Select a grid spacing that divides both 100 mm and 20 mm exactly.",
            key="fdm_grid_spacing_widget",
            on_change=save_fdm_grid_spacing,
        )

        grid_spacing = st.session_state["fdm_grid_spacing_value"]

        # Enable a new run whenever the selected spacing
        # differs from the last successful simulation.

        completed_spacing = st.session_state.get(
            "FDM_completed_grid_spacing"
        )

        if (
            st.session_state[run_key]
            and grid_spacing != completed_spacing
        ):
            st.session_state[run_key] = False
            st.session_state[result_key] = None

    st.info(
        "Run the simulation to generate the temperature "
        "distribution and visualization."
    )

    run_completed = st.session_state[run_key]

    button_label = (
        f"✓ {solver_name} Simulation Completed"
        if run_completed
        else f"▶ Run {solver_name} Simulation"
    )

    if st.button(
        button_label,
        type="primary",
        use_container_width=True,
        key=f"run_{solver_name.lower()}",
        disabled=run_completed,
    ):

        st.session_state[result_key] = None

        try:

            with st.spinner(
                f"Running independent {solver_name} simulation..."
            ):

                result = run_solver(
                    solver_name,
                    grid_spacing_mm=grid_spacing,
                )

            st.session_state[result_key] = result
            st.session_state[run_key] = True

            if solver_name == "FDM":

                st.session_state[
                    "FDM_completed_grid_spacing"
                ] = grid_spacing

            st.rerun()

        except Exception as error:

            st.session_state[result_key] = None
            st.session_state[run_key] = False

            st.error(f"Simulation failed: {error}")

    result = st.session_state[result_key]

    if result is None:

        st.divider()

        st.markdown("### Simulation Preview")

        st.info(
            f"{solver_name} temperature visualization will appear "
            "here after successful simulation."
        )

        return

    st.divider()

    st.markdown("### Simulation Results")

    show_solver_metrics(result)

    if solver_name in ("FVM", "FDM"):

        metrics = result["metadata"]["metrics"]

        heat_col1, heat_col2, heat_col3 = st.columns(3)

        heat_col1.metric(
            "Heat entering",
            f"{metrics.get('HOT_HEAT_W', 0):,.3f} W",
        )

        heat_col2.metric(
            "Heat leaving",
            f"{metrics.get('COLD_HEAT_W', 0):,.3f} W",
        )

        heat_col3.metric(
            "Heat balance error",
            f"{metrics.get('HEAT_BALANCE_ERROR_PERCENT', 0):.6f}%",
        )

    st.markdown("### 3D Temperature Distribution")

    show_temperature_chart(
        result["dataframe"],
        solver_name,
    )

    st.markdown("### Numerical Data")

    st.dataframe(
        result["dataframe"],
        use_container_width=True,
        height=300,
    )

    st.download_button(
        "Download Simulation CSV",
        data=result["dataframe"].to_csv(index=False),
        file_name=f"{solver_name.lower()}_temperature.csv",
        mime="text/csv",
        use_container_width=True,
    )

    st.caption(
        f"Saved output: results/{solver_name.lower()}_temperature.csv"
    )

    if run_completed:

        st.success(
            f"{solver_name} has completed successfully. "
            "Select a different grid spacing to run another simulation."
            if solver_name == "FDM"
            else f"{solver_name} has already completed successfully. "
                 "The Run button is locked for this session."
        )




# --------------------------------------------------
# DASHBOARD
# --------------------------------------------------

if page == "Dashboard":

    show_hero(
        "THERMEXIS",
        "Advanced Thermal Simulation & Solver Analysis Platform",
    )

    st.markdown("### Engineering Workspace")

    completed = {
        name: load_solver_result(name)
        for name in ("FEM", "FVM", "FDM")
    }

    col1, col2, col3, col4 = st.columns(4)

    col1.metric("Solver Methods", "03")
    col2.metric(
        "Completed Runs",
        sum(value is not None for value in completed.values()),
    )
    col3.metric("Material", "Aluminium")
    col4.metric("Geometry", "L-Shape 3D")

    st.markdown("### Independent Solver Modules")

    columns = st.columns(3)

    for column, name in zip(columns, ("FEM", "FVM", "FDM")):

        with column:

            result = completed[name]

            status = "Completed" if result else "Not Run"

            st.markdown(
                f"""
                <div class="solver-card">
                    <h3>{name}</h3>
                    <p>{SOLVERS[name]['description']}</p>
                    <p>Run status: {status}</p>
                </div>
                """,
                unsafe_allow_html=True,
            )

    st.markdown("### Workflow")

    st.markdown(
        """
        1. Inspect the L-shaped geometry.
        2. Run FEM independently.
        3. Run FVM independently.
        4. Run FDM independently.
        5. Compare all completed solver results.
        6. Generate scenario-based engineering recommendations.
        """
    )


# --------------------------------------------------
# GEOMETRY VIEWER
# --------------------------------------------------

elif page == "Geometry Viewer":

    show_hero(
        "Geometry Viewer",
        "Inspect the three-dimensional L-shaped thermal domain.",
    )

    geometry_file = GEOMETRY_DIR / "l_shape_geometry.html"

    if geometry_file.exists():

        html_content = geometry_file.read_text(encoding="utf-8")

        components.html(
            html_content,
            height=700,
            scrolling=True,
        )

    else:

        st.warning("Geometry visualization HTML file was not found.")

    geometry_json = GEOMETRY_DIR / "l_shape_geometry.json"

    if geometry_json.exists():

        with st.expander("Geometry configuration"):

            st.json(
                pd.read_json(
                    geometry_json,
                    typ="series",
                ).to_dict()
            )


# --------------------------------------------------
# INDEPENDENT SOLVER PAGES
# --------------------------------------------------

elif page == "FEM Simulation":

    simulation_page("FEM")

elif page == "FVM Simulation":

    simulation_page("FVM")

elif page == "FDM Simulation":

    simulation_page("FDM")


# --------------------------------------------------
# COMPARISON
# --------------------------------------------------

elif page == "Solver Comparison":

    show_hero(
        "Solver Comparison",
        "Compare only the solvers successfully executed in this session.",
    )

    all_solver_names = ("FEM", "FVM", "FDM")

    # Only successful results from the current Streamlit session.
    results = {
        name: st.session_state.get(f"{name}_result")
        for name in all_solver_names
    }

    active_results = {
        name: result
        for name, result in results.items()
        if result is not None
    }

    selected_solvers = list(active_results.keys())
    solver_count = len(selected_solvers)

    st.markdown("### Current Session Status")

    status_columns = st.columns(3)

    for column, name in zip(status_columns, all_solver_names):

        if name in active_results:
            column.metric(name, "Completed")
        else:
            column.metric(name, "Not Run")

    st.divider()

    # No simulation has been completed.
    if solver_count == 0:

        st.info(
            "No simulations have been completed in this session. "
            "Run at least one solver to display its individual results."
        )

        st.markdown("### Comparison Preview")

        st.caption(
            "3D temperature distribution, convergence and execution "
            "graphs will appear here after successful simulation runs."
        )

    else:

        st.success(
            f"{solver_count} solver(s) successfully completed: "
            f"{', '.join(selected_solvers)}"
        )

        # --------------------------------------------------
        # CURRENT RUN METRICS
        # --------------------------------------------------

        st.markdown("### Completed Solver Results")

        comparison_rows = []

        for name, result in active_results.items():

            metrics = result["metadata"]["metrics"]

            comparison_rows.append({
                "Solver": name,
                "Minimum (°C)": metrics.get("MIN_TEMP"),
                "Maximum (°C)": metrics.get("MAX_TEMP"),
                "Average (°C)": metrics.get("AVG_TEMP"),
                "Execution (ms)": metrics.get("TIME_MS"),
                "Iterations": metrics.get("ITERATIONS"),
            })

        comparison_df = pd.DataFrame(comparison_rows)

        st.dataframe(
            comparison_df,
            use_container_width=True,
            hide_index=True,
        )

        st.divider()

        # --------------------------------------------------
        # 3D TEMPERATURE DISTRIBUTION
        # --------------------------------------------------

        st.markdown("### 1. 3D Temperature Distribution")

        st.caption(
            "Only successfully completed solvers are displayed. "
            "All views use the same temperature colour scale."
        )

        try:

            temperature_data = load_comparison_temperature_data(
                active_results
            )

            show_comparison_temperature_plot(
                temperature_data
            )

        except Exception as error:

            st.error(
                f"Temperature comparison unavailable: {error}"
            )

        st.divider()

        # --------------------------------------------------
        # MESH CONVERGENCE
        # --------------------------------------------------

        st.markdown("### 2. Mesh Convergence Analysis")

        st.caption(
            "Only the convergence curves of successfully completed "
            "solvers are displayed."
        )

        try:

            convergence_data = load_convergence_data(
                selected_solvers
            )

            if not convergence_data.empty:

                show_convergence_plot(
                    convergence_data
                )

                st.info(
                    "Each solver uses its designated numerical reference: "
                    "very-fine FEM, fine FVM and fine FDM. "
                    "These separate reference errors are not a direct "
                    "cross-solver accuracy ranking."
                )

            else:

                st.warning(
                    "No saved convergence data is available for the "
                    "completed solvers."
                )

        except Exception as error:

            st.error(
                f"Convergence comparison unavailable: {error}"
            )

        st.divider()

        # --------------------------------------------------
        # EXECUTION TIME
        # --------------------------------------------------

        st.markdown("### 3. Execution Time Comparison")

        st.caption(
            "Historical repeated benchmark measurements are filtered "
            "to show only the solvers completed in this session."
        )

        try:

            benchmark_data = load_execution_benchmark(
                selected_solvers
            )

            if not benchmark_data.empty:

                show_execution_time_plot(
                    benchmark_data
                )

                st.dataframe(
                    benchmark_data.rename(
                        columns={
                            "Level": "Mesh Level",
                            "Execution_ms": "Median Execution (ms)",
                        }
                    ),
                    use_container_width=True,
                    hide_index=True,
                )

            else:

                st.warning(
                    "No benchmark measurements are available for "
                    "the completed solvers."
                )

        except Exception as error:

            st.error(
                f"Execution-time comparison unavailable: {error}"
            )

        st.divider()

        st.caption(
            "Comparison is dynamically generated from successful "
            "simulation results in the current application session. "
            "Unrun and failed solvers are excluded."
        )



# --------------------------------------------------

# --------------------------------------------------
# SOLVER INTELLIGENCE
# --------------------------------------------------


elif page == "Solver Intelligence":

    show_hero(
        "Solver Intelligence",
        "Dynamic solver comparison and engineering recommendations "
        "based only on successful runs in the current session.",
    )

    # --------------------------------------------------
    # CURRENT SESSION DATA
    # --------------------------------------------------

    current_results = get_current_session_results()
    selected_solvers = list(current_results.keys())
    solver_count = len(selected_solvers)

    st.markdown("## 1. Current Session Overview")

    status_columns = st.columns(3)

    for column, name in zip(
        status_columns, ("FEM", "FVM", "FDM")
    ):
        if name in current_results:
            column.metric(name, "Completed")
        else:
            column.metric(name, "Not Run")

    if solver_count == 0:

        st.info(
            "No successful solver runs are available in this session. "
            "Run FEM, FVM or FDM to begin the analysis."
        )

    else:

        st.success(
            f"{solver_count} successful solver(s): "
            f"{', '.join(selected_solvers)}"
        )

        # --------------------------------------------------
        # METRIC EXTRACTION
        # --------------------------------------------------

        def get_numeric_metric(metrics, key):

            value = metrics.get(key)

            try:
                value = float(value)

                if pd.isna(value) or abs(value) == float("inf"):
                    return None

                return value

            except (TypeError, ValueError):
                return None

        comparison_rows = []

        for solver, result in current_results.items():

            metrics = result["metrics"]

            comparison_rows.append({
                "Solver": solver,
                "Minimum Temperature (°C)": get_numeric_metric(
                    metrics, "MIN_TEMP"
                ),
                "Maximum Temperature (°C)": get_numeric_metric(
                    metrics, "MAX_TEMP"
                ),
                "Average Temperature (°C)": get_numeric_metric(
                    metrics, "AVG_TEMP"
                ),
                "Execution Time (ms)": get_numeric_metric(
                    metrics, "TIME_MS"
                ),
                "Iterations": get_numeric_metric(
                    metrics, "ITERATIONS"
                ),
                "Heat Balance Error (%)": get_numeric_metric(
                    metrics, "HEAT_BALANCE_ERROR_PERCENT"
                ),
            })

        comparison_df = pd.DataFrame(comparison_rows)

        st.divider()

        # --------------------------------------------------
        # CURRENT RUN COMPARISON
        # --------------------------------------------------

        st.markdown("## 2. Current Run Comparison")

        st.dataframe(
            comparison_df,
            use_container_width=True,
            hide_index=True,
        )

        # --------------------------------------------------
        # EXECUTION TIME
        # --------------------------------------------------

        st.markdown("### Execution Time Comparison")

        execution_data = comparison_df.dropna(
            subset=["Execution Time (ms)"]
        ).copy()

        fastest_solver = None

        if not execution_data.empty:

            execution_chart = px.bar(
                execution_data,
                x="Solver",
                y="Execution Time (ms)",
                color="Solver",
                text_auto=".2f",
                title="Current Session Execution Time",
                labels={
                    "Execution Time (ms)": "Execution Time (ms)"
                },
            )

            execution_chart.update_layout(
                template="plotly_dark",
                paper_bgcolor="#111D30",
                plot_bgcolor="#111D30",
                showlegend=False,
            )

            st.plotly_chart(
                execution_chart,
                use_container_width=True,
            )

            fastest_row = execution_data.loc[
                execution_data["Execution Time (ms)"].idxmin()
            ]

            fastest_solver = fastest_row["Solver"]

            st.metric(
                "Fastest Solver in Current Session",
                fastest_solver,
                f"{fastest_row['Execution Time (ms)']:.3f} ms",
            )

        else:

            st.warning(
                "Execution-time metrics are unavailable for these runs."
            )

        # --------------------------------------------------
        # HEAT CONSERVATION
        # --------------------------------------------------

        st.divider()

        st.markdown("## 3. Heat Conservation Comparison")

        heat_data = comparison_df.dropna(
            subset=["Heat Balance Error (%)"]
        ).copy()

        best_heat_solver = None

        if not heat_data.empty:

            heat_chart = px.bar(
                heat_data,
                x="Solver",
                y="Heat Balance Error (%)",
                color="Solver",
                text_auto=".6f",
                title="Current Run Heat Balance Error",
                labels={
                    "Heat Balance Error (%)": "Heat Balance Error (%)"
                },
            )

            heat_chart.update_layout(
                template="plotly_dark",
                paper_bgcolor="#111D30",
                plot_bgcolor="#111D30",
                showlegend=False,
            )

            st.plotly_chart(
                heat_chart,
                use_container_width=True,
            )

            best_heat_row = heat_data.loc[
                heat_data["Heat Balance Error (%)"].idxmin()
            ]

            best_heat_solver = best_heat_row["Solver"]

            st.metric(
                "Lowest Measured Heat Balance Error",
                best_heat_solver,
                f"{best_heat_row['Heat Balance Error (%)']:.8f}%",
            )

            st.caption(
                "Only solvers that provide a measured heat-balance "
                "metric are included. Missing measurements are not "
                "treated as zero."
            )

        else:

            st.info(
                "No current-session heat-balance measurements "
                "are available."
            )


        # --------------------------------------------------
        # DYNAMIC SCENARIO-BASED RECOMMENDATION ENGINE
        # --------------------------------------------------

        st.divider()

        st.markdown("## 4. Intelligent Scenario-Based Recommendation")

        scenario_weights = {
            "Quick Preliminary Analysis": {
                "speed": 0.70,
                "heat": 0.20,
                "geometry": 0.10,
            },
            "Complex 3D Geometry": {
                "speed": 0.20,
                "heat": 0.20,
                "geometry": 0.60,
            },
            "Structured Regular Geometry": {
                "speed": 0.40,
                "heat": 0.10,
                "geometry": 0.50,
            },
            "Conservation-Focused Analysis": {
                "speed": 0.15,
                "heat": 0.70,
                "geometry": 0.15,
            },
        }

        # Engineering suitability ratings.
        # These are documented qualitative design assumptions,
        # not measured performance values.

        geometry_suitability = {
            "Quick Preliminary Analysis": {
                "FEM": 75,
                "FVM": 65,
                "FDM": 100,
            },
            "Complex 3D Geometry": {
                "FEM": 100,
                "FVM": 90,
                "FDM": 55,
            },
            "Structured Regular Geometry": {
                "FEM": 70,
                "FVM": 65,
                "FDM": 100,
            },
            "Conservation-Focused Analysis": {
                "FEM": 70,
                "FVM": 100,
                "FDM": 85,
            },
        }

        scenario = st.selectbox(
            "Select Engineering Scenario",
            list(scenario_weights.keys()),
            key="dynamic_solver_scenario",
        )

        weights = scenario_weights[scenario]
        suitability = geometry_suitability[scenario]

        # --------------------------------------------------
        # NORMALIZE MEASURED PERFORMANCE
        # --------------------------------------------------

        valid_execution = comparison_df[
            comparison_df["Execution Time (ms)"].notna()
            & (comparison_df["Execution Time (ms)"] > 0)
        ]

        fastest_time = (
            valid_execution["Execution Time (ms)"].min()
            if not valid_execution.empty
            else None
        )

        valid_heat = comparison_df[
            comparison_df["Heat Balance Error (%)"].notna()
            & (comparison_df["Heat Balance Error (%)"] >= 0)
        ]

        best_heat_error = (
            valid_heat["Heat Balance Error (%)"].min()
            if not valid_heat.empty
            else None
        )

        score_rows = []

        for _, row in comparison_df.iterrows():

            solver = row["Solver"]

            execution_time = row["Execution Time (ms)"]
            heat_error = row["Heat Balance Error (%)"]

            components = []
            used_weight = 0.0
            weighted_score = 0.0

            speed_score = None
            heat_score = None

            # Speed score
            if (
                pd.notna(execution_time)
                and execution_time > 0
                and fastest_time is not None
            ):

                speed_score = (
                    fastest_time / execution_time
                ) * 100

                weighted_score += weights["speed"] * speed_score
                used_weight += weights["speed"]

            # Heat conservation score
            if (
                pd.notna(heat_error)
                and heat_error >= 0
                and best_heat_error is not None
            ):

                if best_heat_error == 0:
                    heat_score = (
                        100.0 if heat_error == 0 else 0.0
                    )
                else:
                    heat_score = (
                        best_heat_error / heat_error
                    ) * 100

                weighted_score += weights["heat"] * heat_score
                used_weight += weights["heat"]

            # Geometry suitability score
            geometry_score = suitability[solver]

            weighted_score += (
                weights["geometry"] * geometry_score
            )
            used_weight += weights["geometry"]

            # Renormalize only across available evidence.
            raw_score = (
                weighted_score / used_weight
                if used_weight > 0
                else None
            )

            if speed_score is not None:
                components.append("Speed")

            if heat_score is not None:
                components.append("Heat balance")

            components.append("Geometry suitability")

            score_rows.append({
                "Solver": solver,
                "Speed Score": (
                    round(speed_score, 2)
                    if speed_score is not None else None
                ),
                "Heat Score": (
                    round(heat_score, 2)
                    if heat_score is not None else None
                ),
                "Geometry Score": geometry_score,
                "Raw Score": raw_score,
                "Evidence Used": ", ".join(components),
            })

        score_df = pd.DataFrame(score_rows)

        # --------------------------------------------------
        # RELATIVE RECOMMENDATION PERCENTAGES
        # --------------------------------------------------
        # Exclude solvers without heat-balance evidence
        # from conservation-focused recommendations.

        if scenario == "Conservation-Focused Analysis":

            score_df = score_df[
                score_df["Solver"].isin(
                    valid_heat["Solver"].tolist()
                )
            ].copy()
        eligible_scores = score_df.dropna(
            subset=["Raw Score"]
        ).copy()

        total_score = eligible_scores["Raw Score"].sum()

        if total_score > 0:

            eligible_scores["Recommendation (%)"] = (
                eligible_scores["Raw Score"] / total_score * 100
            )

        else:

            eligible_scores["Recommendation (%)"] = (
                100 / len(eligible_scores)
                if not eligible_scores.empty else None
            )

        eligible_scores = eligible_scores.sort_values(
            "Recommendation (%)",
            ascending=False,
        ).reset_index(drop=True)

        st.markdown("### Scenario Evaluation Results")

        display_scores = eligible_scores[
            [
                "Solver",
                "Speed Score",
                "Heat Score",
                "Geometry Score",
                "Recommendation (%)",
                "Evidence Used",
            ]
        ].copy()

        display_scores["Recommendation (%)"] = (
            display_scores["Recommendation (%)"].round(2)
        )

        st.dataframe(
            display_scores,
            use_container_width=True,
            hide_index=True,
        )

        # --------------------------------------------------
        # RECOMMENDATION DISTRIBUTION
        # --------------------------------------------------

        if not eligible_scores.empty:

            recommendation_chart = px.bar(
                eligible_scores,
                x="Solver",
                y="Recommendation (%)",
                color="Solver",
                text="Recommendation (%)",
                title=f"{scenario} – Recommendation Distribution",
                labels={
                    "Recommendation (%)": "Relative Recommendation Share (%)"
                },
            )

            recommendation_chart.update_traces(
                texttemplate="%{text:.2f}%",
                textposition="outside",
                cliponaxis=False,
            )

            recommendation_chart.update_layout(
                template="plotly_dark",
                paper_bgcolor="#111D30",
                plot_bgcolor="#111D30",
                showlegend=False,
                yaxis=dict(
                    range=[
                        0,
                        max(
                            110,
                            eligible_scores[
                                "Recommendation (%)"
                            ].max() * 1.15,
                        ),
                    ],
                    title="Recommendation Share (%)",
                ),
            )

            st.plotly_chart(
                recommendation_chart,
                use_container_width=True,
            )

            # --------------------------------------------------
            # BEST AVAILABLE SOLVER
            # --------------------------------------------------

            top_score = eligible_scores[
                "Recommendation (%)"
            ].max()

            top_solvers = eligible_scores[
                (
                    eligible_scores["Recommendation (%)"]
                    - top_score
                ).abs() < 0.01
            ]

            if len(top_solvers) == 1:

                winner = top_solvers.iloc[0]

                st.success(
                    f"Recommended Solver: {winner['Solver']} "
                    f"({winner['Recommendation (%)']:.2f}%)"
                )

                st.markdown("### Engineering Justification")

                st.write(
                    f"For **{scenario}**, {winner['Solver']} "
                    f"has the highest relative recommendation share "
                    f"among the {solver_count} successfully completed "
                    f"solvers in this session."
                )

            else:

                st.info(
                    "The leading solvers have tied recommendation "
                    "percentages: "
                    + ", ".join(top_solvers["Solver"].tolist())
                )

            st.caption(
                "Recommendation percentages represent relative "
                "score shares among the available candidates. "
                "They are not statistical probabilities or "
                "absolute numerical accuracy percentages."
            )

            missing_heat_solvers = [
                solver
                for solver in selected_solvers
                if solver not in valid_heat["Solver"].tolist()
            ]

            if missing_heat_solvers:

                st.warning(
                    "Heat-balance measurements are unavailable for: "
                    + ", ".join(missing_heat_solvers)
                    + ". Their scores exclude the heat criterion "
                    "and are renormalized using available evidence."
                )

        else:

            st.warning(
                "Insufficient valid measurements to generate "
                "a scenario-based recommendation."
            )


        # --------------------------------------------------
        # FINAL ENGINEERING NOTE
        # --------------------------------------------------

        st.divider()

        st.markdown("## 5. Final Engineering Decision")

        if solver_count >= 2:

            st.write(
                f"Current-session comparison includes: "
                f"{', '.join(selected_solvers)}."
            )



            st.info(
                "The recommendation is scenario-dependent. "
                "Execution time and heat-balance error are evaluated "
                "separately. The fastest solver is not automatically "
                "the most accurate solver."
            )

        else:

            st.info(
                "A comparative engineering decision cannot be made "
                "until at least two solvers have completed successfully."
            )

        st.caption(
            "THERMEXIS Solver Intelligence | "
            "Only successful current-session solver results are used. "
            "Historical benchmark and convergence files are excluded."
        )




# --------------------------------------------------
# REPORTS
# --------------------------------------------------

elif page == "Reports & Export":

    show_hero(
        "Reports & Export",
        "Download individual simulation results and prepare the final report.",
    )

    for name in ("FEM", "FVM", "FDM"):

        result = load_solver_result(name)

        if result is None:

            st.warning(
                f"{name}: No completed production run found."
            )

            continue

        dataframe = result["dataframe"]

        st.markdown(f"### {name} Results")

        st.download_button(
            f"Download {name} CSV",
            data=dataframe.to_csv(index=False),
            file_name=f"{name.lower()}_temperature.csv",
            mime="text/csv",
            key=f"report_download_{name}",
        )

        st.divider()

    st.markdown("### Complete Engineering Report")

    st.write(
        "Generate a complete engineering PDF containing geometry, "
        "solver methodology, temperature distributions, convergence "
        "study, performance benchmarks, and engineering recommendations."
    )

    try:
        pdf_bytes = generate_pdf()

        st.download_button(
            label="Download THERMEXIS Engineering Report (PDF)",
            data=pdf_bytes,
            file_name="THERMEXIS_Engineering_Report.pdf",
            mime="application/pdf",
            key="download_thermexis_engineering_report",
            use_container_width=True,
        )

        st.success("Engineering PDF is ready.")

    except Exception as error:
        st.error(f"PDF generation failed: {error}")
