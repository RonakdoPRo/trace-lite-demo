"""Plotly views. Arrowheads use the tangent to each individual arc."""

from collections import defaultdict
from html import escape
from math import atan2, cos, degrees, pi, sin

import networkx as nx
import plotly.graph_objects as go

from .data import money
from .scoring import HIGH, LOW, MID

COLORS = {HIGH: "#C32843", MID: "#995200", LOW: "#00765D"}
INK = "#112E52"


def base(height):
    fig = go.Figure()
    fig.update_layout(
        height=height,
        margin=dict(t=12, b=12, l=12, r=12),
        xaxis=dict(visible=False),
        yaxis=dict(visible=False),
        font=dict(family="Arial, sans-serif", color=INK),
        showlegend=False,
        plot_bgcolor="rgba(255,255,255,0)",
        paper_bgcolor="rgba(255,255,255,0)",
        hoverlabel=dict(bgcolor=INK, font_color="white"),
        dragmode="pan",
    )
    return fig


def nodes(fig, result, coords, focus=None, labels=None):
    for name, (x, y) in coords.items():
        r = result.accounts.loc[name]
        color = COLORS[r.level]
        label = f"{escape(name)} · {r.level} · {r.risk_score}"
        size = 34 if name == focus else 23 if len(coords) < 25 else 14
        fig.add_trace(
            go.Scatter(
                x=[x],
                y=[y],
                mode="markers+text",
                marker=dict(
                    size=size,
                    color=color,
                    line=dict(color=INK if name == focus else "white", width=3),
                ),
                text=[f"<b>{r.risk_score}</b>" if size > 30 else ""],
                textfont=dict(size=12, color="white"),
                textposition="middle center",
                name=escape(name),
                hovertemplate=label + "<extra></extra>",
            )
        )
        if labels is None or name in labels:
            fig.add_annotation(
                x=x,
                y=y,
                yshift=-25,
                showarrow=False,
                text=f"<b>{escape(name)}</b>",
                bgcolor="rgba(255,255,255,0.87)",
                font=dict(size=11, color=color),
            )


def spatial_layout(graph, focus):
    if len(graph) <= 2:
        return {node: (i, 0) for i, node in enumerate(sorted(graph))}
    dist = nx.single_source_shortest_path_length(graph.to_undirected(as_view=True), focus)
    layout = {focus: (0, 0)}
    for depth in (1, 2):
        ring = sorted(node for node, d in dist.items() if d == depth)
        if depth == 2:
            # Keep related leaves on the same part of the outer ring.
            def direction(node):
                for near in sorted(nx.all_neighbors(graph, node)):
                    if dist[near] == 1:
                        x, y = layout[near]
                        return atan2(y, x) % (2 * pi)

            ring.sort(key=direction)
        for i, name in enumerate(ring):
            angle = 2 * pi * i / len(ring)
            layout[name] = (depth * cos(angle), depth * sin(angle))
    return layout


def network_plot(result, graph, focus, highlight=()):
    coords = spatial_layout(graph, focus)
    fig = base(465 if len(graph) < 25 else 620)
    groups = defaultdict(list)
    for a, b, key in graph.edges(keys=True):
        groups[tuple(sorted((a, b)))].append((a, b, key))
    hovers, arrows = [], []
    traces = defaultdict(lambda: ([], []))
    for (u, v), edges in groups.items():
        x, y = coords[u]
        dx, dy = coords[v][0] - x, coords[v][1] - y
        for j, (a, b, key) in enumerate(sorted(edges)):
            tx = result.transactions.loc[key]
            color = COLORS[tx.level] if key in highlight or tx.level != LOW else "#5B799F"
            width = 4 if key in highlight else 1.6 if len(graph) < 35 else 1
            bend = (j - (len(edges) - 1) / 2) * min(0.16, 0.85 / len(edges))
            points = []
            for i in range(25):
                s = i / 24
                off = 4 * s * (1 - s) * bend
                if u == v:
                    radius = 0.15 + 0.08 * j
                    points.append((x + radius * sin(s * 2 * pi), y + radius * (1 - cos(s * 2 * pi))))
                else:
                    points.append((x + s * dx - dy * off, y + s * dy + dx * off))
            if a != u:
                points.reverse()
            xs, ys = traces[(color, width)]
            xs.extend([p[0] for p in points] + [None])
            ys.extend([p[1] for p in points] + [None])
            x0, y0 = points[15]
            x1, y1 = points[16]
            desc = (
                f"<b>{escape(key)}</b> · {money(tx.amount)}<br>{escape(a)} → {escape(b)}"
                f"<br>{tx.timestamp:%d.%m.%Y %H:%M:%S}<br>{tx.level} · {tx.risk_score}"
            )
            arrows.append((x1, y1, degrees(atan2(x1 - x0, y1 - y0)), color, desc))
            hovers.extend((px, py, desc) for px, py in points[4:21:4])
            if len(graph.edges) <= 8 and len(edges) == 1:
                fig.add_annotation(
                    x=points[12][0],
                    y=points[12][1],
                    showarrow=False,
                    text=escape(key),
                    bgcolor="white",
                    font=dict(size=11, color=color),
                )
    for (color, width), (xs, ys) in sorted(traces.items(), key=lambda pair: pair[0][1]):
        fig.add_trace(
            go.Scatter(
                x=xs, y=ys, mode="lines", line=dict(color=color, width=width), hoverinfo="skip"
            )
        )
    if arrows:
        ax, ay, angles, colors, descriptions = zip(*arrows)
        fig.add_trace(
            go.Scatter(
                x=ax,
                y=ay,
                mode="markers",
                marker=dict(
                    symbol="triangle-up",
                    angle=angles,
                    size=13 if len(coords) < 35 else 9,
                    color=colors,
                ),
                text=descriptions,
                hovertemplate="%{text}<extra></extra>",
            )
        )
        hx, hy, ht = zip(*hovers)
        fig.add_trace(
            go.Scatter(
                x=hx,
                y=hy,
                text=ht,
                mode="markers",
                marker=dict(size=12, opacity=0),
                hovertemplate="%{text}<extra></extra>",
            )
        )
    labels = {focus} | {n for n in coords if result.accounts.at[n, "level"] == HIGH}
    nodes(fig, result, coords, focus, None if len(coords) < 22 else labels)
    fig.update_yaxes(scaleanchor="x", scaleratio=1)
    fig.update_xaxes(autorange=True)
    return fig
