from __future__ import annotations

import plotly.graph_objects as go

CARD_BG = "rgba(15, 24, 34, 0.72)"
INK = "#E2E8F0"
MUTED = "#94A3B8"
SAGE = "#34D399"
TEAL = "#38BDF8"
CORAL = "#FB7185"
GRID = "rgba(148, 163, 184, 0.22)"


def _bar_color(score: int) -> str:
    if score >= 7:
        return SAGE
    if score >= 5:
        return TEAL
    return CORAL


def build_radar_chart(scorecard: dict) -> go.Figure:
    labels = ["Feasibility", "Market Logic", "Execution Resilience", "Ethics & Clarity"]
    values = [
        int(scorecard.get("feasibility", 5)),
        int(scorecard.get("market_logic", 5)),
        int(scorecard.get("execution_risk", 5)),
        int(scorecard.get("ethics_clarity", 5)),
    ]
    labels_closed = labels + [labels[0]]
    values_closed = values + [values[0]]

    fig = go.Figure()
    fig.add_trace(
        go.Scatterpolar(
            r=values_closed,
            theta=labels_closed,
            fill="toself",
            fillcolor="rgba(52, 211, 153, 0.22)",
            line=dict(color=SAGE, width=2.4),
            marker=dict(size=7, color="#A7F3D0", line=dict(color=SAGE, width=1.5)),
            name="Boardroom Score",
            hovertemplate="%{theta}: <b>%{r}/10</b><extra></extra>",
        )
    )
    fig.update_layout(
        polar=dict(
            bgcolor="rgba(11, 18, 25, 0.45)",
            radialaxis=dict(
                visible=True,
                range=[0, 10],
                tickvals=[2, 4, 6, 8, 10],
                gridcolor=GRID,
                linecolor=GRID,
                tickfont=dict(size=10, color=MUTED, family="monospace"),
            ),
            angularaxis=dict(
                gridcolor=GRID,
                linecolor=GRID,
                tickfont=dict(size=12, color=INK, family="Georgia, serif"),
            ),
        ),
        showlegend=False,
        paper_bgcolor=CARD_BG,
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=48, r=48, t=42, b=34),
        height=340,
        title=dict(
            text="Scorecard Profile",
            font=dict(size=15, color=INK, family="Georgia, serif"),
            x=0.03,
        ),
    )
    return fig


def build_score_breakdown_chart(scorecard: dict) -> go.Figure:
    labels = ["Ethics & Clarity", "Execution Resilience", "Market Logic", "Feasibility"]
    values = [
        int(scorecard.get("ethics_clarity", 5)),
        int(scorecard.get("execution_risk", 5)),
        int(scorecard.get("market_logic", 5)),
        int(scorecard.get("feasibility", 5)),
    ]
    colors = [_bar_color(v) for v in values]

    fig = go.Figure(
        go.Bar(
            x=values,
            y=labels,
            orientation="h",
            marker=dict(color=colors, line=dict(color="rgba(226, 232, 240, 0.25)", width=0.6)),
            text=[f"{v}/10" for v in values],
            textposition="outside",
            textfont=dict(size=12, color=INK, family="monospace"),
            hovertemplate="%{y}: <b>%{x}/10</b><extra></extra>",
        )
    )
    fig.update_layout(
        xaxis=dict(
            range=[0, 11.2],
            tickvals=[0, 2, 4, 6, 8, 10],
            gridcolor=GRID,
            zerolinecolor=GRID,
            tickfont=dict(size=11, color=MUTED, family="monospace"),
        ),
        yaxis=dict(
            tickfont=dict(size=12, color=INK, family="Georgia, serif"),
        ),
        paper_bgcolor=CARD_BG,
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=18, r=36, t=42, b=34),
        height=340,
        title=dict(
            text="Dimension Breakdown",
            font=dict(size=15, color=INK, family="Georgia, serif"),
            x=0.03,
        ),
    )
    return fig
