import streamlit as st
import plotly.graph_objects as go
from metering_designer.core.weights import CATEGORY_LABELS_TR
from metering_designer.core.i18n import get_text


@st.cache_data(max_entries=64, ttl=3600)
def _build_radar_figure(series: tuple[tuple[str, tuple[float, ...]], ...], categories: tuple[str, ...]) -> go.Figure:
    fig = go.Figure()
    colors = ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd"]
    cat_list = list(categories)
    theta_list = cat_list + [cat_list[0]] if cat_list else []

    for i, (name, scores_tuple) in enumerate(series):
        scores = list(scores_tuple)
        if scores:
            scores.append(scores[0])

        fig.add_trace(go.Scatterpolar(
            r=scores,
            theta=theta_list,
            name=name,
            line_color=colors[i % len(colors)],
            fill="toself" if i == len(series) - 1 else None,
            opacity=0.7,
        ))

    fig.update_layout(
        polar=dict(
            radialaxis=dict(visible=True, range=[0, 10]),
            angularaxis=dict(direction="clockwise"),
        ),
        showlegend=True,
        height=450,
        margin=dict(l=40, r=40, t=20, b=20),
    )
    return fig


def render_radar_chart(scored_meters: list):
    lang = st.session_state.get("lang", "tr")
    t = lambda k: get_text(k, lang)

    if not scored_meters:
        st.info(t("no_data"))
        return

    def cat_label(ck):
        return t(f"weights_cat_{ck}") if ck in CATEGORY_LABELS_TR else ck

    categories = tuple(cat_label(ck) for ck in CATEGORY_LABELS_TR)
    cat_keys = list(CATEGORY_LABELS_TR.keys())

    series_data = []
    for meter in scored_meters[:5]:
        scores = []
        for ck in cat_keys:
            cat = meter.categories.get(ck)
            scores.append(float(cat.score) if cat else 0.0)
        m_name = meter.name_tr if lang != "en" else meter.name_en
        label = f"{m_name} ({meter.total_score:.1f})"
        series_data.append((label, tuple(scores)))

    fig = _build_radar_figure(tuple(series_data), categories)
    st.plotly_chart(fig, use_container_width=True)