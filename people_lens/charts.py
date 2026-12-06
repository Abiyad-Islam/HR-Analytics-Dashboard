"""Plotly charts in the People Lens palette: line, bars, grouped bars and survival curves."""
from __future__ import annotations

import plotly.graph_objects as go

from .dates import is_num as ok
from .insights import days, money, num, pct
from .theme import FONT_BODY, FONT_MONO, Palette, rgba


def _clean(vals):
    return [v if ok(v) else None for v in vals]


def _value_fmt(kind, sym):
    if kind == "pct":
        return lambda v: pct(v, 1)
    if kind == "days":
        return lambda v: days(v, 1)
    if kind == "money":
        return lambda v: money(v, sym)
    return lambda v: num(v, 1 if ok(v) and abs(v) < 100 and v % 1 else 0)


def _base(fig: go.Figure, p: Palette, height: int, kind: str = "num", sym: str = "£", legend: bool = False, ymin0: bool = True):
    fig.update_layout(
        height=height, margin=dict(l=6, r=10, t=14, b=6), paper_bgcolor=p.surface, plot_bgcolor=p.surface,
        font=dict(family=FONT_BODY, color=p.fg2, size=12), showlegend=legend,
        legend=dict(orientation="h", yanchor="top", y=-0.16, x=0, font=dict(color=p.fg2, size=12), bgcolor="rgba(0,0,0,0)"),
        hoverlabel=dict(bgcolor=p.fg, font=dict(color=p.bg, family=FONT_BODY, size=12), bordercolor=p.fg),
        bargap=0.3, hovermode="x unified" if legend else "closest",
    )
    fig.update_xaxes(showgrid=False, zeroline=False, linecolor=p.line_strong, ticks="", automargin=True, fixedrange=True, tickangle=0,
                     tickfont=dict(family=FONT_MONO, size=10.5, color=p.fg3))
    fig.update_yaxes(gridcolor=p.line, zeroline=True, zerolinecolor=p.line_strong, ticks="", automargin=True, fixedrange=True,
                     tickfont=dict(family=FONT_MONO, size=10.5, color=p.fg3), rangemode="tozero" if ymin0 else "normal")
    if kind == "pct":
        fig.update_yaxes(tickformat=".0%")
    elif kind == "days":
        fig.update_yaxes(ticksuffix=" d", tickformat=",.0f")
    elif kind == "money":
        fig.update_yaxes(tickprefix=sym.strip(), tickformat="~s")
    else:
        fig.update_yaxes(tickformat=",~f")
    return fig


def line(labels, series: list[dict], p: Palette, kind="num", height=250, sym="£") -> go.Figure:
    """series: dicts with name, values, and optional cls ('s1'/'s2'), area, dash, width."""
    fig = go.Figure()
    vf = _value_fmt(kind, sym)
    for se in series:
        col = p.s2 if se.get("cls") == "s2" else p.s1
        vals = _clean(se["values"])
        fig.add_trace(go.Scatter(
            x=labels, y=vals, mode="lines", name=se["name"], connectgaps=False,
            line=dict(color=col, width=se.get("width", 2.2), dash="dash" if se.get("dash") else "solid"),
            fill="tozeroy" if se.get("area") else None, fillcolor=rgba(col, 0.13) if se.get("area") else None,
            customdata=[vf(v) if v is not None else "—" for v in vals], hovertemplate=f"{se['name']}: %{{customdata}}<extra></extra>"))
        last = max((i for i, v in enumerate(vals) if v is not None), default=None)
        if last is not None:
            fig.add_trace(go.Scatter(x=[labels[last]], y=[vals[last]], mode="markers", showlegend=False, hoverinfo="skip",
                                     marker=dict(size=8, color=col, line=dict(color=p.surface, width=2))))
    _base(fig, p, height, kind, sym, legend=len(series) > 1, ymin0=kind != "num")
    if kind == "num":  # levels such as headcount: fit the axis to the data instead of starting at zero
        vals = [v for se in series for v in se["values"] if ok(v)]
        if vals:
            lo, hi = min(vals), max(vals)
            pad = (hi - lo) * 0.12 or abs(hi) * 0.05 or 1
            fig.update_yaxes(range=[lo - pad, hi + pad])
    fig.update_xaxes(categoryorder="array", categoryarray=list(labels), nticks=8)
    return fig


def _wrap(label, width=11) -> str:
    words, lines, cur = str(label).split(), [], ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > width:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    lines.append(cur)
    return "<br>".join(lines[:3])


def bars(labels, values, p: Palette, kind="num", height=220, highlight=None, text=None, tips=None, sym="£") -> go.Figure:
    vals = [v if ok(v) else 0 for v in values]
    if highlight == "max" and vals:
        hi = vals.index(max(vals))
    elif isinstance(highlight, int):
        hi = highlight
    else:
        hi = None
    colors = [p.s1 if highlight is None or i == hi else p.s1_soft for i in range(len(vals))]
    vf = _value_fmt(kind, sym)
    if text is None:
        text = [vf(values[i]) if i == hi else "" for i in range(len(vals))]
    fig = go.Figure(go.Bar(
        x=[_wrap(l) for l in labels], y=vals, marker=dict(color=colors, cornerradius=3), text=text, textposition="outside",
        textfont=dict(color=p.fg2, size=11), cliponaxis=False,
        customdata=tips or [f"{l}: {vf(v) if ok(v) else '—'}" for l, v in zip(labels, values)],
        hovertemplate="%{customdata}<extra></extra>"))
    _base(fig, p, height, kind, sym)
    fig.update_yaxes(range=[0, (max(vals + [0]) or 1) * 1.18])
    fig.update_xaxes(type="category", tickangle=0)
    return fig


def grouped(labels, series: list[dict], p: Palette, height=210) -> go.Figure:
    fig = go.Figure()
    for se in series:
        col = p.s2 if se.get("cls") == "s2" else p.s1
        fig.add_trace(go.Bar(x=list(labels), y=_clean(se["values"]), name=se["name"], marker=dict(color=col, cornerradius=2),
                             hovertemplate=f"{se['name']}: %{{y:,.0f}}<extra></extra>"))
    _base(fig, p, height, "num", legend=True)
    fig.update_layout(barmode="group", bargap=0.25, bargroupgap=0.08)
    fig.update_xaxes(categoryorder="array", categoryarray=list(labels), nticks=8)
    return fig


def survival(curves: list[dict], p: Palette, height=280) -> go.Figure:
    fig = go.Figure()
    styles = [(p.s1, 2.6, "solid"), (p.s2, 1.8, "solid"), (p.fg3, 1.8, "dash")]
    for k, c in enumerate(curves):
        col, w, dash = styles[min(k, 2)]
        fig.add_trace(go.Scatter(x=[pt["month"] for pt in c["curve"]], y=[pt["survival"] for pt in c["curve"]], mode="lines",
                                 name=str(c["name"]), line=dict(color=col, width=w, dash=dash, shape="hv"),
                                 hovertemplate=f"{c['name']}: %{{y:.0%}}<extra></extra>"))
    _base(fig, p, height, "pct", legend=True)
    fig.update_yaxes(range=[0, 1.02])
    fig.update_xaxes(tickvals=list(range(0, 37, 6)), ticktext=[f"{m}m" for m in range(0, 37, 6)], range=[0, 36.5])
    return fig
