"""Oxblood, peach and espresso palette (light and dark) and the CSS for the custom HTML blocks."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Palette:
    mode: str
    bg: str
    surface: str
    surface2: str
    peach: str
    peach_soft: str
    line: str
    line_strong: str
    fg: str
    fg2: str
    fg3: str
    accent_ink: str
    band: str
    band2: str
    band_fg: str
    band_fg2: str
    s1: str
    s2: str
    s1_soft: str
    on_strong: str
    good: str
    good_bg: str
    warn: str
    warn_bg: str
    bad: str
    bad_bg: str
    info: str
    info_bg: str


LIGHT = Palette(
    mode="light", bg="#FCF4EE", surface="#FFFBF8", surface2="#F9E7DA", peach="#F3BE9C", peach_soft="#FBE4D4",
    line="#EDD7C8", line_strong="#D8B8A4", fg="#2C1810", fg2="#634539", fg3="#8E6E60", accent_ink="#7A1F2E",
    band="#5A1521", band2="#6E1C2A", band_fg="#FDEBDF", band_fg2="#EDB59A", s1="#A13646", s2="#E0895B", s1_soft="#E4BDC2",
    on_strong="#FFF5EE", good="#1D6E37", good_bg="#E2F0E3", warn="#865300", warn_bg="#FBEED0", bad="#A8202F",
    bad_bg="#F9DDDF", info="#634539", info_bg="#F4E5DA",
)
DARK = Palette(
    mode="dark", bg="#1A110D", surface="#231712", surface2="#2E1F18", peach="#E9A988", peach_soft="#3A271E",
    line="#3D2A21", line_strong="#5A4033", fg="#F7E6DA", fg2="#D5B9A8", fg3="#A68A79", accent_ink="#F0A592",
    band="#3F0F18", band2="#551522", band_fg="#FDEBDF", band_fg2="#E8AE93", s1="#B03A4C", s2="#CC7B4A", s1_soft="#5B2A31",
    on_strong="#FFF5EE", good="#79D08F", good_bg="#1B2C1F", warn="#F0C055", warn_bg="#33270F", bad="#F4848F",
    bad_bg="#3B181D", info="#D5B9A8", info_bg="#2E1F18",
)

FONT_DISPLAY = '"Bricolage Grotesque", "Avenir Next", "Segoe UI Variable Display", "Segoe UI", system-ui, sans-serif'
FONT_BODY = '"Instrument Sans", "Segoe UI Variable Text", "Segoe UI", system-ui, -apple-system, sans-serif'
FONT_MONO = '"JetBrains Mono", ui-monospace, "SF Mono", Menlo, Consolas, monospace'

LOGO_SVG = ('<svg width="34" height="34" viewBox="0 0 34 34" aria-hidden="true"><rect x="1" y="1" width="32" height="32" rx="7" fill="{peach}"/>'
            '<circle cx="13" cy="13" r="4" fill="#5A1521"/><circle cx="22.5" cy="14.5" r="3.2" fill="#5A1521"/>'
            '<path d="M6.5 26c.8-4.6 3.4-7 6.5-7s5.7 2.4 6.5 7M18 25c.6-3.3 2.5-5 4.6-5s4 1.7 4.6 5" fill="none" stroke="#5A1521" '
            'stroke-width="2.2" stroke-linecap="round"/></svg>')


def get(mode: str | None) -> Palette:
    return DARK if mode == "dark" else LIGHT


def rgba(hex_color: str, alpha: float) -> str:
    h = hex_color.lstrip("#")
    return f"rgba({int(h[0:2], 16)},{int(h[2:4], 16)},{int(h[4:6], 16)},{alpha})"


def mix(hex_a: str, hex_b: str, t: float) -> str:
    a = [int(hex_a.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)]
    b = [int(hex_b.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(a, b))


def app_css(p: Palette) -> str:
    return f"""
<style>
.block-container {{ padding-top: 2.2rem; }}
.pl-band {{ background:{p.band}; color:{p.band_fg}; border-radius:8px; padding:14px 18px; display:flex; align-items:center; gap:12px; flex-wrap:wrap; }}
.pl-band h1 {{ font-family:{FONT_DISPLAY}; font-size:24px; font-weight:700; margin:0; padding:0; color:{p.band_fg}; line-height:1.1; }}
.pl-band .sub {{ color:{p.band_fg2}; font-size:13px; margin-top:2px; }}
.pl-band svg {{ flex:none; }}
.pl-note {{ background:{p.band2}; color:{p.band_fg}; border-radius:6px; padding:8px 14px; font-size:13px; margin-top:8px; }}
.pl-note b {{ color:{p.peach}; font-weight:600; }}
.pl-brief {{ display:grid; grid-template-columns:minmax(0,1fr) auto; gap:8px 28px; align-items:end; padding:8px 0 18px; border-bottom:1px solid {p.line}; margin-bottom:14px; }}
.pl-eyebrow {{ font-family:{FONT_MONO}; font-size:11px; letter-spacing:.08em; text-transform:uppercase; color:{p.fg3}; }}
.pl-brief h2 {{ font-family:{FONT_DISPLAY}; font-size:clamp(24px,3.2vw,36px); font-weight:700; line-height:1.08; letter-spacing:-.02em; color:{p.accent_ink}; margin:8px 0 0; padding:0; max-width:26ch; }}
.pl-brief p {{ color:{p.fg2}; margin:10px 0 0; max-width:70ch; font-size:15px; }}
.pl-brief p b {{ color:{p.accent_ink}; font-weight:600; }}
.pl-big {{ font-family:{FONT_DISPLAY}; font-weight:700; font-size:clamp(32px,4.6vw,56px); line-height:1; letter-spacing:-.03em; color:{p.fg}; text-align:right; }}
.pl-big small {{ display:block; font-family:{FONT_MONO}; font-size:11px; letter-spacing:.06em; text-transform:uppercase; color:{p.fg3}; font-weight:400; margin-top:6px; }}
@media (max-width:640px) {{ .pl-brief {{ grid-template-columns:1fr; }} .pl-big {{ text-align:left; }} }}
.pl-kcap {{ display:flex; justify-content:space-between; flex-wrap:wrap; gap:4px 12px; margin-bottom:8px; }}
.pl-kpis {{ display:grid; grid-template-columns:repeat(var(--n),minmax(0,1fr)); border:1px solid {p.line}; border-radius:6px; background:{p.surface}; margin-bottom:14px; }}
.pl-kpi {{ padding:14px 16px 12px; border-left:1px solid {p.line}; min-width:0; }}
.pl-kpi:first-child {{ border-left:0; }}
@media (max-width:1100px) {{ .pl-kpis {{ grid-template-columns:repeat(3,minmax(0,1fr)); }} .pl-kpi:nth-child(3n+1) {{ border-left:0; }} .pl-kpi:nth-child(n+4) {{ border-top:1px solid {p.line}; }} }}
@media (max-width:560px) {{ .pl-kpis {{ grid-template-columns:repeat(2,minmax(0,1fr)); }} .pl-kpi {{ border-left:0!important; border-top:1px solid {p.line}; }} .pl-kpi:nth-child(-n+2) {{ border-top:0; }} .pl-kpi:nth-child(even) {{ border-left:1px solid {p.line}!important; }} }}
.pl-kpi .l {{ font-size:12.5px; color:{p.fg2}; font-weight:500; }}
.pl-kpi .v {{ font-family:{FONT_DISPLAY}; font-size:25px; font-weight:650; letter-spacing:-.02em; line-height:1.15; color:{p.fg}; font-variant-numeric:tabular-nums; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
.pl-kpi .f {{ display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:4px 6px; min-height:24px; margin-top:4px; }}
.pl-delta {{ display:inline-flex; gap:3px; font-size:12px; font-weight:600; padding:1px 6px; border-radius:4px; white-space:nowrap; }}
.pl-delta.up {{ color:{p.good}; background:{p.good_bg}; }} .pl-delta.down {{ color:{p.bad}; background:{p.bad_bg}; }} .pl-delta.flat {{ color:{p.fg3}; background:{p.surface2}; }}
.pl-cap {{ font-size:11px; color:{p.fg3}; }}
.pl-sec {{ font-family:{FONT_BODY}; font-size:15.5px; font-weight:650; color:{p.fg}; margin:2px 0 0; padding:0; }}
.pl-sub {{ font-size:12.5px; color:{p.fg3}; margin:2px 0 10px; }}
.pl-h {{ font-family:{FONT_DISPLAY}; font-size:21px; font-weight:700; color:{p.fg}; margin:18px 0 8px; padding:0; letter-spacing:-.01em; }}
.pl-def {{ background:{p.surface2}; border-left:3px solid {p.peach}; border-radius:4px; padding:9px 13px; font-size:13px; color:{p.fg2}; margin:2px 0 16px; }}
.pl-def b {{ color:{p.fg}; }}
.pl-empty {{ color:{p.fg3}; font-size:13.5px; padding:16px; border:1px dashed {p.line_strong}; border-radius:6px; text-align:center; }}
.pl-tw {{ overflow-x:auto; }}
table.pl-t {{ width:100%; border-collapse:collapse; font-size:13px; color:{p.fg}; }}
table.pl-t th {{ text-align:left; font-weight:600; color:{p.fg2}; font-size:12px; padding:6px 8px; border-bottom:1px solid {p.line_strong}; white-space:nowrap; }}
table.pl-t td {{ padding:6px 8px; border-bottom:1px solid {p.line}; vertical-align:middle; }}
table.pl-t .n {{ text-align:right; font-variant-numeric:tabular-nums; white-space:nowrap; }}
table.pl-t .muted {{ color:{p.fg3}; }}
.pl-sup {{ color:{p.fg3}; font-size:11.5px; background:{p.surface2}; border-radius:3px; padding:0 4px; }}
.pl-bar {{ display:flex; align-items:center; gap:8px; min-width:120px; }}
.pl-bar .tr {{ flex:1; height:6px; background:{p.surface2}; border-radius:3px; overflow:hidden; }}
.pl-bar .fi {{ height:100%; background:{p.s1}; border-radius:3px; }}
.pl-bar .v {{ font-variant-numeric:tabular-nums; min-width:54px; text-align:right; white-space:nowrap; }}
.pl-more {{ font-size:12px; color:{p.fg3}; margin-top:6px; }}
.pl-mini {{ display:flex; flex-wrap:wrap; gap:8px 26px; font-size:12.5px; color:{p.fg2}; margin:4px 0 12px; }}
.pl-mini b {{ display:block; font-family:{FONT_DISPLAY}; font-size:19px; font-weight:650; color:{p.fg}; font-variant-numeric:tabular-nums; }}
.pl-notes {{ margin:6px 0 0; padding-left:18px; color:{p.fg2}; font-size:13px; }}
.pl-notes li {{ margin:4px 0; }}
.pl-ins {{ list-style:none; margin:0; padding:0; }}
.pl-ins li {{ padding:13px 0; border-top:1px solid {p.line}; }}
.pl-ins li:first-child {{ border-top:0; padding-top:2px; }}
.pl-ins .h {{ display:flex; align-items:center; gap:8px; flex-wrap:wrap; }}
.pl-tone {{ display:inline-flex; align-items:center; gap:4px; font-size:11.5px; font-weight:600; padding:1px 7px 1px 5px; border-radius:4px; white-space:nowrap; }}
.pl-tone svg {{ width:13px; height:13px; }}
.pl-tone.good {{ color:{p.good}; background:{p.good_bg}; }} .pl-tone.warn {{ color:{p.warn}; background:{p.warn_bg}; }}
.pl-tone.bad {{ color:{p.bad}; background:{p.bad_bg}; }} .pl-tone.info {{ color:{p.info}; background:{p.info_bg}; }}
.pl-area {{ font-family:{FONT_MONO}; font-size:11px; text-transform:uppercase; letter-spacing:.06em; color:{p.fg3}; }}
.pl-metric {{ margin-left:auto; font-family:{FONT_DISPLAY}; font-weight:650; font-size:16px; color:{p.fg}; font-variant-numeric:tabular-nums; }}
.pl-ins h4 {{ font-family:{FONT_BODY}; font-size:15px; font-weight:650; line-height:1.3; color:{p.fg}; margin:5px 0 3px; padding:0; }}
.pl-ins p {{ margin:0; color:{p.fg2}; font-size:13.5px; line-height:1.5; }}
.pl-ins p.a {{ color:{p.fg}; margin-top:3px; }}
.pl-ins p.a b {{ color:{p.accent_ink}; font-weight:600; margin-right:4px; }}
.pl-nine {{ display:grid; grid-template-columns:96px repeat(3,minmax(0,1fr)); gap:4px; font-size:12px; }}
.pl-nine .h {{ color:{p.fg3}; display:flex; align-items:center; justify-content:center; text-align:center; padding:4px; }}
.pl-nine .c {{ border-radius:5px; padding:12px 6px; text-align:center; line-height:1.25; }}
.pl-nine .c b {{ display:block; font-family:{FONT_DISPLAY}; font-size:20px; }}
.pl-chip {{ display:inline-block; font-size:11px; padding:0 6px; border-radius:3px; background:{p.bad_bg}; color:{p.bad}; }}
.pl-foot {{ font-size:12px; color:{p.fg3}; line-height:1.7; }}
[data-testid="stTabs"] button p {{ font-weight:600; }}
code {{ font-size:12px; }}
</style>
"""
