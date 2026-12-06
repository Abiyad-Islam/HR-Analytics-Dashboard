"""Small HTML builders for the dashboard: KPI strip, tables with inline bars, insight lists, 9-box.

Everything returns one HTML string without blank lines so Streamlit renders it as a single block.
"""
from __future__ import annotations

import html

from .dates import is_num as ok
from .insights import TONES, fixed, num, pct, pp
from .theme import Palette, mix

E = html.escape

ICON = {
    "good": '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 11l4-4 3 3 4-5"/></svg>',
    "warn": '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"><path d="M8 2.5l6 11H2z"/><path d="M8 7v3" stroke-linecap="round"/></svg>',
    "bad": '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><circle cx="8" cy="8" r="6"/><path d="M8 5v3.5"/></svg>',
    "info": '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><circle cx="8" cy="8" r="6"/><path d="M8 7.5V11"/></svg>',
}


def chip(tone: str, text: str | None = None) -> str:
    return f'<span class="pl-tone {tone}">{ICON[tone]}{E(text or TONES[tone])}</span>'


def delta_html(cur, prev, kind=None, inverse=False) -> str:
    if not (ok(cur) and ok(prev)):
        return ""
    if kind in ("pct", None):
        if not prev:
            return ""
        d = (cur - prev) / abs(prev)
        txt = pct(d, 1, True)
    elif kind == "pp":
        d = cur - prev
        txt = pp(d)
    elif kind == "days":
        d = cur - prev
        txt = f"{'+' if d > 0 else '−' if d < 0 else '±'}{fixed(abs(d), 0)} d"
    else:
        d = cur - prev
        txt = f"{'+' if d > 0 else '−' if d < 0 else '±'}{num(abs(d), 1 if abs(d) < 10 else 0)}"
    flat = abs(d) < 0.0005 if kind in ("pct", "pp", None) else abs(d) < 0.5
    if flat and txt[:1] in "+−-":
        txt = "±" + txt[1:]
    cls = "flat" if flat else ("up" if (d > 0) != bool(inverse) else "down")
    arrow = "" if flat else ("▲" if d > 0 else "▼")
    return f'<span class="pl-delta {cls}">{arrow} {E(txt)}</span>'


def kpis(tiles: list[dict], caption: tuple | None = None) -> str:
    h = ""
    if caption:
        h += f'<div class="pl-kcap"><span class="pl-eyebrow">{E(caption[0])}</span><span class="pl-eyebrow">{E(caption[1])}</span></div>'
    h += f'<div class="pl-kpis" style="--n:{len(tiles)}">'
    for t in tiles:
        d = delta_html(t.get("cur"), t.get("prev"), t.get("kind"), t.get("inverse")) if t.get("prev") is not None else ""
        cap = f'<span class="pl-cap">{E(t["cap"])}</span>' if t.get("cap") else ""
        h += (f'<div class="pl-kpi" title="{E(t.get("help", ""))}"><div class="l">{E(t["label"])}</div>'
              f'<div class="v">{E(t["value"])}</div><div class="f">{d}{cap}</div></div>')
    return h + "</div>"


def sec(title: str, sub: str | None = None) -> str:
    return f'<div class="pl-sec">{E(title)}</div>' + (f'<div class="pl-sub">{E(sub)}</div>' if sub else '<div style="height:8px"></div>')


def defn(text: str) -> str:
    return f'<div class="pl-def"><b>Definition</b> · {E(text)}</div>'


def empty(text: str) -> str:
    return f'<div class="pl-empty">{E(text)}</div>'


def mini(items) -> str:
    return '<div class="pl-mini">' + "".join(f"<div><b>{E(v)}</b>{E(k)}</div>" for k, v in items) + "</div>"


def notes(items) -> str:
    return '<ul class="pl-notes">' + "".join(f"<li>{x}</li>" for x in items) + "</ul>"


def table(cols: list[dict], rows: list[dict], min_group: int = 5, max_rows: int | None = None,
          bar_max: float | None = None, sup_key: str = "suppressed") -> str:
    """cols: dicts with key, label, and optional fmt, num, bar, raw, muted, sensitive."""
    if not rows:
        return empty("No rows for this period.")
    shown = rows[:max_rows] if max_rows else rows
    head = "".join(f'<th class="{"n" if c.get("num") else ""}">{E(c["label"])}</th>' for c in cols)
    body = []
    for r in shown:
        sup = bool(r.get(sup_key))
        tds = []
        for ci, c in enumerate(cols):
            v = r.get(c["key"])
            cls = "n" if c.get("num") else ""
            if sup and c.get("sensitive", True) and ci > 0:
                tds.append(f'<td class="{cls}"><span class="pl-sup">&lt;{min_group}</span></td>')
                continue
            fmt = c.get("fmt") or (lambda x: "—" if x is None else str(x))
            if c.get("bar"):
                mx = bar_max or max([x.get(c["key"]) if ok(x.get(c["key"])) else 0 for x in shown if not x.get(sup_key)] + [0]) or 1
                w = max(0.0, min(1.0, v / mx)) * 100 if ok(v) else 0
                tds.append(f'<td><div class="pl-bar"><div class="tr"><div class="fi" style="width:{w:.1f}%"></div></div>'
                           f'<span class="v">{E(fmt(v))}</span></div></td>')
            elif c.get("raw"):
                tds.append(f"<td>{c['raw'](v, r)}</td>")
            else:
                tds.append(f'<td class="{cls}{" muted" if c.get("muted") else ""}">{E(fmt(v))}</td>')
        body.append("<tr>" + "".join(tds) + "</tr>")
    more = f'<div class="pl-more">Showing {len(shown)} of {len(rows)}.</div>' if max_rows and len(rows) > max_rows else ""
    return f'<div class="pl-tw"><table class="pl-t"><thead><tr>{head}</tr></thead><tbody>{"".join(body)}</tbody></table></div>{more}'


def kv_table(rows) -> str:
    return '<div class="pl-tw"><table class="pl-t"><tbody>' + "".join(
        f"<tr><td><b>{E(k)}</b></td><td>{E(v)}</td></tr>" for k, v in rows) + "</tbody></table></div>"


def insight_list(items: list[dict]) -> str:
    if not items:
        return '<ul class="pl-ins"><li><p>Nothing in this group.</p></li></ul>'
    out = []
    for i in items:
        out.append(f'<li><div class="h">{chip(i["tone"])}<span class="pl-area">{E(i["area"])}</span>'
                   f'<span class="pl-metric">{E(i["metric"])}</span></div><h4>{E(i["title"])}</h4><p>{E(i["body"])}</p>'
                   f'<p class="a"><b>Next step</b>{E(i["action"])}</p></li>')
    return '<ul class="pl-ins">' + "".join(out) + "</ul>"


def nine_box(nb: dict, p: Palette) -> str:
    mx = max([x["count"] for x in nb["grid"]] + [1])
    h = '<div class="pl-nine"><div class="h"></div>' + "".join(f'<div class="h">{x} performance</div>' for x in ("Low", "Medium", "High"))
    for pot in ("High", "Medium", "Low"):
        h += f'<div class="h">{pot} potential</div>'
        for perf in ("Low", "Medium", "High"):
            x = next(z for z in nb["grid"] if z["potential"] == pot and z["performance"] == perf)
            t = x["count"] / mx
            bg = mix(p.surface, p.s1, 0.08 + 0.8 * t)
            fg = p.on_strong if t > 0.55 else p.fg
            h += f'<div class="c" style="background:{bg};color:{fg}"><b>{x["count"]}</b>{pct(x["share"], 0)}</div>'
    return h + "</div>"
