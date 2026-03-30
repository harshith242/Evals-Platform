import streamlit as st
from pathlib import Path


# ── Status color map (used by pages directly) ─────────────────────────────────
STATUS_DOT: dict[str, str] = {
    "running":   "#22d3ee",
    "completed": "#4ade80",
    "failed":    "#f87171",
    "cancelled": "#94a3b8",
    "queued":    "#f59e0b",
    "unknown":   "#64748b",
}

STATUS_EMOJI: dict[str, str] = {
    "running":   "🔵",
    "completed": "🟢",
    "failed":    "🔴",
    "cancelled": "⚪",
    "queued":    "🟡",
}


def status_badge_html(status: str) -> str:
    """Simple, safe single-element badge Streamlit can render reliably."""
    s = (status or "unknown").lower()
    color = STATUS_DOT.get(s, "#64748b")
    emoji = STATUS_EMOJI.get(s, "⚫")
    return (
        f'<span style="display:inline-flex;align-items:center;gap:6px;'
        f'padding:2px 10px 2px 7px;border-radius:100px;border:1px solid {color}33;'
        f'background:{color}11;font-size:0.73rem;font-weight:500;'
        f'font-family:\'IBM Plex Mono\',monospace;color:{color};letter-spacing:0.04em">'
        f'{emoji}&nbsp;{s.capitalize()}</span>'
    )


def panel_metric(label: str, value: str, subtle: str = "") -> None:
    """Simple panel metric kept for backward compatibility."""
    subtle_html = f'<div class="panel-subtle">{subtle}</div>' if subtle else ""
    st.markdown(
        f'<div class="panel">'
        f'<div class="panel-title">{label}</div>'
        f'<div class="panel-value">{value}</div>'
        f'{subtle_html}</div>',
        unsafe_allow_html=True,
    )


# ── Master CSS ────────────────────────────────────────────────────────────────
_CSS = """
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=Bricolage+Grotesque:opsz,wght@12..96,300;12..96,400;12..96,500;12..96,600;12..96,700&display=swap');

:root {
    --bg:         #060a12;
    --bg2:        #0b1020;
    --panel:      rgba(13,20,36,0.92);
    --panel-soft: rgba(11,16,30,0.88);
    --text:       #e2e8f0;
    --text2:      #94a3b8;
    --accent:     #f59e0b;
    --cyan:       #22d3ee;
    --green:      #4ade80;
    --red:        #f87171;
    --border:     rgba(148,163,184,0.13);
    --border-hi:  rgba(148,163,184,0.26);
    --mono:       'IBM Plex Mono', 'Fira Code', monospace;
    --sans:       'Bricolage Grotesque', system-ui, sans-serif;
    --r:          10px;
    --r-sm:       6px;
}

/* ── Typography ───────────────────────────────────────────── */
html, body, [class*="css"] {
    font-family: var(--sans) !important;
    -webkit-font-smoothing: antialiased;
}
code, pre, kbd, [data-testid="stCode"] * {
    font-family: var(--mono) !important;
}

/* ── Background ───────────────────────────────────────────── */
.stApp {
    background:
        radial-gradient(ellipse 1100px 700px at 0% -15%,  rgba(99,102,241,0.16) 0%, transparent 65%),
        radial-gradient(ellipse  900px 600px at 100% -5%, rgba(34,211,238,0.12) 0%, transparent 60%),
        radial-gradient(ellipse  600px 400px at 55%  95%, rgba(245,158,11,0.06) 0%, transparent 55%),
        var(--bg);
    color: var(--text);
}
.stApp::before {
    content: "";
    position: fixed; inset: 0; pointer-events: none; z-index: 0;
    background-image: radial-gradient(rgba(148,163,184,0.055) 1px, transparent 1px);
    background-size: 28px 28px;
}

/* ── Sidebar ──────────────────────────────────────────────── */
[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #080d18 0%, #060b14 100%) !important;
    border-right: 1px solid var(--border) !important;
}
[data-testid="stSidebarNav"] * { color: var(--text) !important; }
[data-testid="stSidebarNav"] a {
    border-radius: var(--r-sm) !important;
    font-family: var(--sans) !important;
    font-size: 0.85rem !important;
    font-weight: 500 !important;
    transition: background 140ms ease !important;
}
[data-testid="stSidebarNav"] a:hover { background: rgba(34,211,238,0.07) !important; }
[data-testid="stSidebar"]::before {
    content: "◈  EVALS PLATFORM";
    display: block;
    font-family: var(--mono); font-size: 0.65rem;
    letter-spacing: 0.22em; color: var(--cyan); opacity: 0.65;
    padding: 1.1rem 1.25rem 0.65rem;
    border-bottom: 1px solid var(--border); margin-bottom: 0.4rem;
}

/* ── Headings ─────────────────────────────────────────────── */
h1 {
    font-family: var(--sans) !important;
    font-weight: 700 !important; font-size: 1.55rem !important;
    letter-spacing: -0.025em !important;
    background: linear-gradient(100deg, #e2e8f0 25%, #22d3ee 100%);
    -webkit-background-clip: text; -webkit-text-fill-color: transparent;
    background-clip: text; color: transparent !important;
}
h2 {
    font-family: var(--sans) !important;
    font-weight: 600 !important; font-size: 1.1rem !important;
    letter-spacing: -0.01em !important; color: var(--text) !important;
    border-bottom: 1px solid var(--border); padding-bottom: 0.4rem;
    margin-top: 0.5rem !important;
}
h3, h4 { font-family: var(--sans) !important; font-weight: 600 !important; color: var(--text) !important; }
label, .stWidgetLabel label, p, .stMarkdown p { color: var(--text) !important; font-family: var(--sans) !important; }
label p {
    color: var(--cyan) !important; font-size: 0.76rem !important;
    font-weight: 600 !important; letter-spacing: 0.07em !important;
    text-transform: uppercase !important;
}
.stCaption, [data-testid="stCaptionContainer"] * {
    color: var(--text2) !important; font-size: 0.76rem !important;
    font-family: var(--mono) !important;
}

/* ── Inputs ───────────────────────────────────────────────── */
input, textarea {
    font-family: var(--mono) !important; font-size: 0.87rem !important;
    color: #e2e8f0 !important;
    background-color: rgba(11,16,28,0.9) !important;
    border: 1px solid var(--border) !important;
    border-radius: var(--r-sm) !important;
    transition: border-color 150ms ease, box-shadow 150ms ease !important;
}
input:focus, textarea:focus {
    border-color: rgba(34,211,238,0.5) !important;
    box-shadow: 0 0 0 3px rgba(34,211,238,0.11) !important;
    outline: none !important;
}
div[data-baseweb="select"] > div {
    font-family: var(--mono) !important; font-size: 0.85rem !important;
    color: #e2e8f0 !important;
    background-color: rgba(11,16,28,0.9) !important;
    border: 1px solid var(--border) !important;
    border-radius: var(--r-sm) !important;
}
[data-baseweb="popover"], li[role="option"] {
    background-color: #0c1526 !important; color: var(--text) !important;
    font-family: var(--sans) !important;
}
[data-baseweb="select"] * { color: #e2e8f0 !important; }

/* ── Primary buttons ──────────────────────────────────────── */
.stButton > button {
    font-family: var(--sans) !important; font-weight: 500 !important;
    font-size: 0.83rem !important; letter-spacing: 0.02em !important;
    border-radius: var(--r) !important;
    border: 1px solid rgba(245,158,11,0.28) !important;
    background: linear-gradient(160deg, rgba(245,158,11,0.15), rgba(245,158,11,0.04)) !important;
    color: #fff !important;
    box-shadow: 0 2px 8px rgba(0,0,0,0.35);
    transition: transform 130ms ease, box-shadow 130ms ease, border-color 130ms ease !important;
    padding: 0.45rem 1rem !important;
}
.stButton > button:hover {
    transform: translateY(-1px) !important;
    border-color: rgba(245,158,11,0.55) !important;
    box-shadow: 0 4px 20px rgba(245,158,11,0.13), 0 8px 32px rgba(0,0,0,0.4) !important;
}
.stButton > button:active { transform: translateY(0) !important; }

/* Download buttons: cyan accent */
div[data-testid="stDownloadButton"] button,
div[data-testid="stDownloadButton"] a {
    font-family: var(--sans) !important; font-weight: 500 !important;
    font-size: 0.83rem !important;
    border-radius: var(--r) !important;
    border: 1px solid rgba(34,211,238,0.24) !important;
    background: linear-gradient(160deg, rgba(34,211,238,0.11), rgba(34,211,238,0.02)) !important;
    color: var(--cyan) !important;
    transition: transform 130ms ease, border-color 130ms ease !important;
}
div[data-testid="stDownloadButton"] button:hover,
div[data-testid="stDownloadButton"] a:hover {
    transform: translateY(-1px) !important;
    border-color: rgba(34,211,238,0.5) !important;
}

/* ── Metrics ──────────────────────────────────────────────── */
[data-testid="stMetric"] {
    background: var(--panel) !important;
    border: 1px solid var(--border) !important;
    border-radius: var(--r) !important;
    padding: 0.85rem 1rem 0.9rem !important;
    position: relative; overflow: hidden;
}
[data-testid="stMetric"]::before {
    content: ""; position: absolute; top: 0; left: 0; right: 0;
    height: 2px; background: linear-gradient(90deg, var(--cyan), transparent);
}
[data-testid="stMetricValue"] {
    font-family: var(--mono) !important; font-size: 1.65rem !important;
    font-weight: 600 !important; color: #e2e8f0 !important;
    letter-spacing: -0.025em !important;
}
[data-testid="stMetricLabel"] {
    font-family: var(--sans) !important; font-size: 0.7rem !important;
    font-weight: 600 !important; letter-spacing: 0.09em !important;
    text-transform: uppercase !important; color: var(--text2) !important;
}
[data-testid="stMetricDelta"] { font-family: var(--mono) !important; font-size: 0.79rem !important; }

/* ── Progress bar ─────────────────────────────────────────── */
[data-testid="stProgressBar"] > div > div {
    background: linear-gradient(90deg, var(--cyan), #818cf8) !important;
    border-radius: 100px !important;
}
[data-testid="stProgressBar"] > div {
    background: rgba(148,163,184,0.11) !important;
    border-radius: 100px !important; height: 5px !important;
}

/* ── DataFrames ───────────────────────────────────────────── */
div[data-testid="stDataFrame"] {
    border: 1px solid var(--border) !important;
    border-radius: var(--r) !important;
    overflow: hidden !important;
    background: rgba(6,10,18,0.5) !important;
}
div[data-testid="stDataFrame"] [role="columnheader"],
div[data-testid="stDataFrame"] .ag-header-cell,
div[data-testid="stDataFrame"] thead th {
    background: rgba(11,16,28,0.97) !important;
    color: var(--text2) !important;
    font-family: var(--mono) !important; font-size: 0.7rem !important;
    font-weight: 600 !important; letter-spacing: 0.08em !important;
    text-transform: uppercase !important;
    border-bottom: 1px solid var(--border-hi) !important;
    border-color: var(--border-hi) !important;
}
div[data-testid="stDataFrame"] [role="cell"],
div[data-testid="stDataFrame"] .ag-cell,
div[data-testid="stDataFrame"] tbody td {
    font-family: var(--mono) !important; font-size: 0.81rem !important;
    color: var(--text) !important;
    background: transparent !important; border-color: var(--border) !important;
}
div[data-testid="stDataFrame"] .ag-row:hover { background: rgba(34,211,238,0.04) !important; }
div[data-testid="stDataFrame"] .ag-root,
div[data-testid="stDataFrame"] .ag-root-wrapper,
div[data-testid="stDataFrame"] .ag-theme-streamlit,
div[data-testid="stDataFrame"] [role="grid"],
div[data-testid="stDataFrame"] [role="table"] {
    background: rgba(6,10,18,0.5) !important;
}
div[data-testid="stDataFrame"] thead th {
    background: rgba(11,16,28,0.97) !important;
    border-color: var(--border-hi) !important;
}
div[data-testid="stDataFrame"] tbody td { background: transparent !important; }

/* ── Expanders ────────────────────────────────────────────── */
[data-testid="stExpander"] {
    border: 1px solid var(--border) !important;
    border-radius: var(--r) !important;
    background: var(--panel-soft) !important;
    margin-bottom: 0.4rem !important;
}
[data-testid="stExpander"] summary {
    font-family: var(--sans) !important; font-weight: 500 !important;
    font-size: 0.88rem !important; color: var(--text) !important;
    padding: 0.6rem 0.85rem !important;
}
[data-testid="stExpander"] summary:hover { background: rgba(34,211,238,0.04) !important; }

/* ── Alerts ───────────────────────────────────────────────── */
[data-testid="stAlert"] {
    border-radius: var(--r) !important;
    font-family: var(--sans) !important; font-size: 0.87rem !important;
    border-left-width: 3px !important;
}

/* ── Divider ──────────────────────────────────────────────── */
hr { border-color: var(--border) !important; margin: 1rem 0 !important; }

/* ── Charts ───────────────────────────────────────────────── */
/* ── Charts & Tooltips ────────────────────────────────────── */
.vega-embed, div[role="img"] { background: transparent !important; }
.vega-embed svg, .vega-embed .background { background: transparent !important; fill: transparent !important; }
.vega-embed .grid line { stroke: rgba(148,163,184,0.14) !important; }
.vega-embed .domain { stroke: rgba(148,163,184,0.32) !important; }
.vega-embed text, .vega-embed .tick text {
    fill: #94a3b8 !important; font-family: var(--mono) !important; font-size: 11px !important;
}

/* Fix Vega-lite tooltips (st.line_chart, st.bar_chart) */
#vg-tooltip-element, .vg-tooltip {
    background-color: #0b1020 !important;
    border: 1px solid rgba(34, 211, 238, 0.3) !important;
    font-family: 'IBM Plex Mono', monospace !important;
    border-radius: 6px !important;
    box-shadow: 0 4px 12px rgba(0,0,0,0.6) !important;
}
#vg-tooltip-element h2, .vg-tooltip h2 {
    color: #22d3ee !important;
    font-family: 'Bricolage Grotesque', sans-serif !important;
    font-size: 0.85rem !important;
    margin-bottom: 4px !important;
}
#vg-tooltip-element table td.key, .vg-tooltip table td.key {
    color: #94a3b8 !important; /* Slate color for labels */
}
#vg-tooltip-element table td.value, .vg-tooltip table td.value {
    color: #e2e8f0 !important; /* White text for data values */
    font-weight: 600 !important;
}
/* ── Code blocks ──────────────────────────────────────────── */
[data-testid="stCode"] {
    border-radius: var(--r) !important;
    border: 1px solid var(--border) !important;
    background: rgba(6,10,18,0.75) !important;
}
[data-testid="stCode"] pre { font-family: var(--mono) !important; font-size: 0.81rem !important; line-height: 1.65 !important; }

/* ── Spinner ──────────────────────────────────────────────── */
[data-testid="stSpinner"] * { font-family: var(--mono) !important; color: var(--cyan) !important; }

/* ── Radio ────────────────────────────────────────────────── */
[data-testid="stRadio"] label { font-family: var(--sans) !important; font-size: 0.85rem !important; }

/* ── Page header components ───────────────────────────────── */
.page-subtitle {
    font-family: 'IBM Plex Mono', monospace;
    font-size: 0.74rem; color: #94a3b8;
    letter-spacing: 0.02em; margin-bottom: 0.85rem; display: block;
}
.page-divider { border: none; border-top: 1px solid rgba(148,163,184,0.13); margin: 0 0 1rem; }

/* ── Panel (used by panel_metric) ────────────────────────── */
.panel {
    padding: 0.9rem 1rem; border-radius: 10px;
    border: 1px solid rgba(148,163,184,0.13);
    background: rgba(13,20,36,0.92); margin-bottom: 0.65rem;
    position: relative; overflow: hidden;
}
.panel::before {
    content: ""; position: absolute; top: 0; left: 0; right: 0;
    height: 2px; background: linear-gradient(90deg, #22d3ee, transparent);
}
.panel-title {
    font-family: 'Bricolage Grotesque', sans-serif; font-size: 0.69rem;
    font-weight: 600; letter-spacing: 0.09em; text-transform: uppercase;
    color: #94a3b8; margin-bottom: 0.28rem;
}
.panel-value {
    font-family: 'IBM Plex Mono', monospace; font-size: 1.45rem;
    font-weight: 600; color: #22d3ee; letter-spacing: -0.025em;
}
.panel-subtle {
    font-family: 'IBM Plex Mono', monospace; font-size: 0.72rem; color: #94a3b8; margin-top: 0.12rem;
}

/* ── Misc ─────────────────────────────────────────────────── */
[data-testid="stImage"] img { filter: invert(0.88) opacity(0.82); }
table { color: #e2e8f0; font-family: 'IBM Plex Mono', monospace; }
"""


def apply_theme(
    page_title: str,
    subtitle: str,
    icon_file: str | None = None,
    header_icon: str | None = None,
) -> None:
    st.markdown(f"<style>{_CSS}</style>", unsafe_allow_html=True)

    if header_icon:
        # Use native st.title so Streamlit handles it safely; subtitle via simple span
        st.title(page_title)
        st.markdown(
            f'<span class="page-subtitle">// {subtitle}</span>'
            f'<hr class="page-divider">',
            unsafe_allow_html=True,
        )
    elif icon_file:
        icon_path = Path(__file__).resolve().parents[1] / "images" / icon_file
        c1, c2 = st.columns([1, 20], vertical_alignment="center")
        with c1:
            if icon_path.exists():
                st.image(str(icon_path), width=34)
        with c2:
            st.title(page_title)
        st.markdown(f'<span class="page-subtitle">// {subtitle}</span><hr class="page-divider">', unsafe_allow_html=True)
    else:
        st.title(page_title)
        st.markdown(f'<span class="page-subtitle">// {subtitle}</span><hr class="page-divider">', unsafe_allow_html=True)