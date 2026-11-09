"""OpenRouter model explorer — Streamlit dashboard for the latest snapshot.

Run from the project folder:
    uv run streamlit run app.py

DATA_DIR note: by default this reads the project's own data/parquet folder.
If you sync your Google Drive "Openrouter" folder to your PC instead, point
DATA_DIR at that synced folder and the dashboard reads the snapshots there.
"""
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

# --- Data location ---------------------------------------------------------
# Change this to your synced Drive folder path to read snapshots from Drive,
# e.g. Path(r"C:\Users\you\My Drive\Openrouter")
DATA_DIR = Path("data/parquet")


@st.cache_data
def load_snapshots(
    file_manifest: tuple[tuple[str, int, int], ...],
) -> pd.DataFrame:
    files = [Path(file_path) for file_path, _, _ in file_manifest]
    if not files:
        return pd.DataFrame()
    frames = [pd.read_parquet(f) for f in files]
    df = pd.concat(frames, ignore_index=True)
    if "modality" in df:
        parts = df["modality"].fillna("").str.partition("->")
        if "input_modality" not in df:
            df["input_modality"] = pd.NA
        if "output_modality" not in df:
            df["output_modality"] = pd.NA
        df["input_modality"] = df["input_modality"].fillna(
            parts[0].str.strip().replace("", pd.NA)
        )
        df["output_modality"] = df["output_modality"].fillna(
            parts[2].str.strip().replace("", pd.NA)
        )
    df["snapshot_date"] = pd.to_datetime(df["snapshot_date"]).dt.date
    return df


def main() -> None:
    st.set_page_config(page_title="OpenRouter Models API explorer", layout="wide")
    st.title("OpenRouter Models API explorer")
    st.caption("Daily LLM model pricing snapshots — input/output prices in $ per 1M tokens.")

    snapshot_files = sorted(DATA_DIR.glob("openrouter_models_*.parquet"))
    file_manifest = tuple(
        (str(file_path), file_path.stat().st_mtime_ns, file_path.stat().st_size)
        for file_path in snapshot_files
    )
    df = load_snapshots(file_manifest)
    if df.empty:
        st.info(
            "No snapshots found in `data/parquet/` yet. "
            "Run `uv run python src\\ingest_openrouter.py` once to create the first one, "
            "then refresh this page."
        )
        st.stop()

    st.caption(
        "Data was sourced from OpenRouter from "
        f"{df['snapshot_date'].min()} to {df['snapshot_date'].max()}."
    )

    input_prices = pd.to_numeric(df["input_usd_per_1m"], errors="coerce")
    if input_prices.notna().any():
        min_edge = int((input_prices.min() // 5) * 5)
        max_edge = int((input_prices.max() // 5) * 5 + 5)
        bin_edges = list(range(min_edge, max_edge + 5, 5))
    else:
        bin_edges = [0, 5]
    bin_labels = [
        f"${lower:g} to < ${upper:g}"
        for lower, upper in zip(bin_edges, bin_edges[1:])
    ]
    df["input_price_bin"] = (
        pd.cut(input_prices, bins=bin_edges, labels=bin_labels, right=False)
        .astype("string")
        .fillna("(Missing)")
        .astype("category")
    )

    st.sidebar.header("Filters")
    dates = [str(date) for date in sorted(df["snapshot_date"].unique(), reverse=True)]
    snapshot_dates = st.sidebar.multiselect(
        "Snapshot date",
        ["All dates"] + dates,
        format_func=str,
        key="filter_snapshot_date",
        default=dates[:1],
    )
    view = df.copy()
    if "All dates" not in snapshot_dates:
        view = view[view["snapshot_date"].astype(str).isin(snapshot_dates)]

    input_price_bins = sorted(
        view["input_price_bin"].dropna().astype(str).unique()
    )
    selected_price_bins = st.sidebar.multiselect(
        "Input price bin",
        ["All bins"] + input_price_bins,
        key="filter_input_price_bin",
        default=["All bins"],
    )
    if "All bins" not in selected_price_bins:
        view = view[
            view["input_price_bin"].astype("string").isin(selected_price_bins)
        ]

    filters = (
        ("company_name", "Company"),
        ("model_name", "Model"),
        ("input_modality", "Input modality"),
    )
    for column, label in filters:
        options = sorted(view[column].dropna().astype(str).unique())
        selections = st.sidebar.multiselect(
            label, options, key=f"filter_{column}"
        )
        if selections:
            view = view[view[column].astype("string").isin(selections)]

    st.subheader("Average prices and model count by")
    groupings = (
        ("snapshot_date", "Snapshot date"),
        ("input_modality", "Input modality"),
        ("input_price_bin", "Input price bin"),
        ("company_name", "Company"),
        ("model_name", "Model name"),
    )
    for column, label in groupings:
        aggregation = (
            view.groupby(column, dropna=False)
            .agg(
                **{
                    "Minimum input price": ("input_usd_per_1m", "min"),
                    "Average input price": ("input_usd_per_1m", "mean"),
                    "Maximum input price": ("input_usd_per_1m", "max"),
                    "Minimum output price": ("output_usd_per_1m", "min"),
                    "Average output price": ("output_usd_per_1m", "mean"),
                    "Maximum output price": ("output_usd_per_1m", "max"),
                    "Number of models": ("model_id", "nunique"),
                }
            )
            .reset_index()
            .sort_values(
                "Number of models",
                ascending=False,
                na_position="last",
                kind="stable",
            )
            .rename(columns={column: label})
        )
        display_aggregation = aggregation
        if len(aggregation) > 20:
            if column == "snapshot_date":
                recent_groups = aggregation.nlargest(
                    20, label, keep="first"
                )[label]
                display_aggregation = aggregation[
                    aggregation[label].isin(recent_groups)
                ]
            else:
                display_aggregation = aggregation.nlargest(
                    20, "Number of models", keep="first"
                )

        st.markdown(f"**By {label.lower()}**")
        st.dataframe(display_aggregation, width="stretch", hide_index=True)

        if len(display_aggregation) > 1:
            plot_data = display_aggregation.copy()
            plot_data[label] = (
                plot_data[label].astype("string").fillna("(Missing)")
            )
            metrics = (
                "Average input price",
                "Average output price",
                "Number of models",
            )
            figure = make_subplots(
                rows=1,
                cols=3,
                subplot_titles=metrics,
            )
            for index, metric in enumerate(metrics, start=1):
                metric_data = plot_data.sort_values(
                    metric,
                    ascending=metric != "Number of models",
                    na_position="last",
                )
                figure.add_trace(
                    go.Bar(
                        x=metric_data[label],
                        y=metric_data[metric],
                        name=metric,
                        showlegend=False,
                    ),
                    row=1,
                    col=index,
                )
                figure.update_xaxes(tickangle=-45, row=1, col=index)
            figure.update_layout(height=400, margin={"b": 120})
            st.plotly_chart(figure, width="stretch", key=f"chart_{column}")

    st.subheader("Model details")
    model_details = view.sort_values(
        ["snapshot_date", "company_name", "model_name"], na_position="last"
    )[
        [
            "snapshot_date",
            "model_id",
            "company_name",
            "model_name",
            "input_modality",
            "input_price_bin",
            "output_modality",
            "context_length",
            "input_usd_per_1m",
            "output_usd_per_1m",
            "cache_read_usd_per_1m",
            "cache_write_usd_per_1m",
        ]
    ]
    st.dataframe(model_details, width="stretch", hide_index=True)


if __name__ == "__main__":
    main()
