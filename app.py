from __future__ import annotations

import base64
import html
from pathlib import Path
from typing import Dict, List

import streamlit as st
from dotenv import load_dotenv

from src.charts import build_radar_chart, build_score_breakdown_chart
from src.debate_engine import (
    CitationItem,
    DebateEngine,
    DebateMessage,
    DebateResult,
    JudgeScorecard,
    build_markdown_report,
)
from src.fact_checker import FactCheckReport, run_fact_check
from src.ingest import extract_pdf_chunks, load_starter_personas
from src.llm_client import LLMClient
from src.supabase_store import SupabaseStore
from src.vector_store import DualRAGStore

load_dotenv()

st.set_page_config(
    page_title="Boardroom of Devil's Advocates",
    page_icon="⚖️",
    layout="wide",
    initial_sidebar_state="expanded",
)


# ---------------------------------------------------------------------------
# Nordic Mist v3 Theme (Twilight Fjord Backdrop + Mobile-Responsive CSS)
# ---------------------------------------------------------------------------
@st.cache_data(show_spinner=False)
def _load_bg_base64(path_str: str) -> str:
    p = Path(path_str)
    if not p.exists():
        return ""
    return base64.b64encode(p.read_bytes()).decode("ascii")


def inject_nordic_mist_css() -> None:
    bg_b64 = _load_bg_base64("assets/nordic_mist_bg.jpg")
    bg_rule = (
        f"background-image: linear-gradient(180deg, rgba(10, 18, 25, 0.28) 0%, "
        f"rgba(10, 18, 25, 0.72) 45%, rgba(8, 14, 21, 0.90) 100%), "
        f"url('data:image/jpeg;base64,{bg_b64}');"
        if bg_b64
        else "background: linear-gradient(180deg, #1E2C36 0%, #0F1822 45%, #0B1219 100%);"
    )

    css = f"""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Newsreader:ital,opsz,wght@0,6..72,400;0,6..72,600;1,6..72,400&family=JetBrains+Mono:wght@400;500&family=Inter:wght@400;500;600&display=swap');

    :root {{
        --bg-deep: #0B1219;
        --glass-surface: rgba(13, 22, 32, 0.78);
        --glass-elevated: rgba(18, 30, 43, 0.86);
        --sidebar-bg: rgba(10, 18, 26, 0.92);
        --ink: #E2E8F0;
        --muted: #94A3B8;
        --sage: #34D399;
        --teal: #38BDF8;
        --coral: #FB7185;
        --border: rgba(148, 163, 184, 0.22);
    }}

    html, body, [data-testid="stAppViewContainer"] {{
        {bg_rule}
        background-size: cover;
        background-position: center center;
        background-attachment: fixed;
        color: var(--ink);
        font-family: 'Inter', system-ui, -apple-system, sans-serif;
    }}

    [data-testid="stHeader"] {{
        background: transparent !important;
    }}

    [data-testid="stSidebar"] {{
        background-color: var(--sidebar-bg);
        backdrop-filter: blur(14px);
        -webkit-backdrop-filter: blur(14px);
        border-right: 1px solid var(--border);
    }}

    h1, h2, h3, .editorial-serif {{
        font-family: 'Newsreader', Georgia, 'Times New Roman', serif !important;
        color: #F8FAFC !important;
        letter-spacing: -0.01em;
    }}

    .mono, code, .citation-pill, .score-num {{
        font-family: 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, monospace !important;
    }}

    .auth-shell {{
        max-width: 520px;
        margin: 28px auto 16px auto;
        background: rgba(12, 21, 30, 0.84);
        backdrop-filter: blur(16px);
        -webkit-backdrop-filter: blur(16px);
        border: 1px solid var(--border);
        border-top: 3px solid var(--sage);
        border-radius: 12px;
        padding: 26px 28px;
        box-shadow: 0 18px 42px rgba(0, 0, 0, 0.38);
    }}

    .masthead {{
        background: rgba(12, 21, 30, 0.68);
        backdrop-filter: blur(12px);
        -webkit-backdrop-filter: blur(12px);
        border: 1px solid var(--border);
        border-left: 3px solid var(--sage);
        border-radius: 10px;
        padding: 18px 22px;
        margin-bottom: 18px;
    }}

    .masthead-kicker {{
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.72rem;
        text-transform: uppercase;
        letter-spacing: 0.12em;
        color: var(--sage);
        margin-bottom: 4px;
    }}

    .masthead-title {{
        font-family: 'Newsreader', Georgia, serif;
        font-size: 2.15rem;
        font-weight: 600;
        line-height: 1.15;
        margin: 0;
        color: #F8FAFC;
    }}

    .masthead-sub {{
        font-size: 0.94rem;
        color: #CBD5E1;
        margin-top: 6px;
    }}

    .editorial-card {{
        background-color: var(--glass-surface);
        backdrop-filter: blur(12px);
        -webkit-backdrop-filter: blur(12px);
        border: 1px solid var(--border);
        border-radius: 10px;
        padding: 18px 20px;
        margin-bottom: 14px;
        box-shadow: 0 8px 24px rgba(0, 0, 0, 0.24);
    }}

    .stone-card {{
        background-color: var(--glass-elevated);
        backdrop-filter: blur(12px);
        -webkit-backdrop-filter: blur(12px);
        border: 1px solid var(--border);
        border-radius: 10px;
        padding: 14px 16px;
        margin-bottom: 12px;
    }}

    .kpi-strip {{
        display: grid;
        grid-template-columns: repeat(4, minmax(0, 1fr));
        gap: 12px;
        margin: 14px 0 18px 0;
    }}

    .kpi-box {{
        background: var(--glass-surface);
        backdrop-filter: blur(10px);
        -webkit-backdrop-filter: blur(10px);
        border: 1px solid var(--border);
        border-top: 2px solid var(--sage);
        border-radius: 8px;
        padding: 12px 14px;
    }}

    .kpi-label {{
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.72rem;
        text-transform: uppercase;
        color: var(--muted);
        letter-spacing: 0.06em;
    }}

    .kpi-value {{
        font-family: 'JetBrains Mono', monospace;
        font-size: 1.50rem;
        font-weight: 500;
        color: #F8FAFC;
        margin-top: 4px;
    }}

    .status-badge {{
        display: inline-block;
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.72rem;
        font-weight: 500;
        padding: 2px 9px;
        border-radius: 4px;
        border: 1px solid var(--border);
        text-transform: uppercase;
        letter-spacing: 0.05em;
    }}

    .badge-supported {{
        background-color: rgba(52, 211, 153, 0.16);
        color: #6EE7B7;
        border-color: rgba(52, 211, 153, 0.42);
    }}

    .badge-disputed {{
        background-color: rgba(251, 113, 133, 0.16);
        color: #FDA4AF;
        border-color: rgba(251, 113, 133, 0.42);
    }}

    .badge-unverified {{
        background-color: rgba(56, 189, 248, 0.14);
        color: #7DD3FC;
        border-color: rgba(56, 189, 248, 0.35);
    }}

    .speaker-header {{
        display: flex;
        justify-content: space-between;
        align-items: baseline;
        border-bottom: 1px solid var(--border);
        padding-bottom: 8px;
        margin-bottom: 10px;
        gap: 10px;
        flex-wrap: wrap;
    }}

    .speaker-name {{
        font-family: 'Newsreader', Georgia, serif;
        font-size: 1.28rem;
        font-weight: 600;
        color: #F8FAFC;
    }}

    .speaker-lens {{
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.75rem;
        color: var(--sage);
    }}

    .citation-pill {{
        display: inline-block;
        font-size: 0.72rem;
        background-color: rgba(52, 211, 153, 0.10);
        color: #A7F3D0;
        border: 1px solid rgba(52, 211, 153, 0.28);
        border-radius: 4px;
        padding: 2px 7px;
        margin: 2px 4px 2px 0;
    }}

    .quote-block {{
        border-left: 3px solid var(--coral);
        background-color: rgba(251, 113, 133, 0.08);
        border-radius: 0 6px 6px 0;
        padding: 12px 16px;
        font-family: 'Newsreader', Georgia, serif;
        font-style: italic;
        color: #F1F5F9;
        margin: 8px 0 14px 0;
    }}

    .rewrite-block {{
        border-left: 3px solid var(--sage);
        background-color: rgba(52, 211, 153, 0.09);
        border-top: 1px solid var(--border);
        border-right: 1px solid var(--border);
        border-bottom: 1px solid var(--border);
        border-radius: 0 6px 6px 0;
        padding: 14px 16px;
        color: #F8FAFC;
        margin: 8px 0 14px 0;
    }}

    .byok-note {{
        font-size: 0.74rem;
        color: #94A3B8;
        line-height: 1.4;
        margin-top: 4px;
    }}

    .stTabs [data-baseweb="tab-list"] {{
        gap: 6px;
        border-bottom: 1px solid var(--border);
        flex-wrap: wrap;
    }}

    .stTabs [data-baseweb="tab"] {{
        background-color: rgba(15, 24, 34, 0.50);
        border: 1px solid transparent;
        border-radius: 6px 6px 0 0;
        padding: 8px 14px;
        color: var(--muted);
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.80rem;
    }}

    .stTabs [aria-selected="true"] {{
        background-color: var(--glass-elevated) !important;
        border: 1px solid var(--border) !important;
        border-bottom: 2px solid var(--sage) !important;
        color: #F8FAFC !important;
        font-weight: 600;
    }}

    /* Mobile & Tablet Responsive Layout */
    @media (max-width: 768px) {{
        .masthead-title {{
            font-size: 1.55rem;
        }}
        .kpi-strip {{
            grid-template-columns: repeat(2, minmax(0, 1fr));
        }}
        .editorial-card {{
            padding: 14px 14px;
        }}
        .speaker-header {{
            flex-direction: column;
            align-items: flex-start;
            gap: 4px;
        }}
        .auth-shell {{
            margin: 12px 6px;
            padding: 18px 16px;
        }}
    }}
    </style>
    """
    st.markdown(css, unsafe_allow_html=True)


inject_nordic_mist_css()


# ---------------------------------------------------------------------------
# Cached Resources & Per-Session State
# ---------------------------------------------------------------------------
@st.cache_resource(show_spinner=False)
def get_rag_store() -> DualRAGStore:
    return DualRAGStore(persist_path="./chroma_data")


@st.cache_resource(show_spinner=False)
def get_persistence_store() -> SupabaseStore:
    return SupabaseStore()


def build_session_llm_client() -> LLMClient:
    """Per-session LLMClient using the visitor's browser-session API key.
    Never cached with @st.cache_resource so keys stay isolated per browser session.
    """
    provider = str(st.session_state.get("user_api_provider", "gemini")).strip().lower()
    raw_key = str(st.session_state.get("user_api_key", "")).strip()
    return LLMClient(
        gemini_key=raw_key if provider == "gemini" else "",
        groq_key=raw_key if provider == "groq" else "",
        openrouter_key=raw_key if provider == "openrouter" else "",
        preferred_provider=provider if raw_key else "",
        allow_env_fallback=True,
    )


def init_session_state(store: SupabaseStore) -> None:
    if "characters" not in st.session_state:
        starters = load_starter_personas("data/personas")
        st.session_state["characters"] = store.load_characters(starters)

    if "selected_slugs" not in st.session_state:
        favs = [c["slug"] for c in st.session_state["characters"] if c.get("is_favourite")]
        default_pool = favs if len(favs) >= 3 else [c["slug"] for c in st.session_state["characters"]]
        st.session_state["selected_slugs"] = default_pool[:3]

    defaults = {
        "auth_user": None,
        "user_api_provider": "gemini",
        "user_api_key": "",
        "doc_name": "",
        "doc_bytes": None,
        "doc_text": "",
        "doc_page_count": 0,
        "doc_chunk_count": 0,
        "pdf_storage_path": "",
        "fact_check_report": None,
        "debate_result": None,
        "active_session_id": "",
        "markdown_report": "",
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


def refresh_characters(store: SupabaseStore) -> None:
    starters = load_starter_personas("data/personas")
    st.session_state["characters"] = store.load_characters(starters)


def ingest_uploaded_pdf(doc_name: str, pdf_bytes: bytes, rag_store: DualRAGStore, store: SupabaseStore) -> None:
    chunks, full_text, page_count = extract_pdf_chunks(pdf_bytes=pdf_bytes, filename=doc_name)
    indexed = rag_store.index_document(doc_name=doc_name, chunks=chunks)
    storage_path = store.upload_pdf(doc_name=doc_name, pdf_bytes=pdf_bytes)

    st.session_state["doc_name"] = doc_name
    st.session_state["doc_bytes"] = pdf_bytes
    st.session_state["doc_text"] = full_text
    st.session_state["doc_page_count"] = page_count
    st.session_state["doc_chunk_count"] = indexed
    st.session_state["pdf_storage_path"] = storage_path


def hydrate_saved_session(session_data: dict) -> None:
    sc_raw = session_data.get("scorecard_json") or {}
    fc_raw = session_data.get("fact_checks_json") or {}
    raw_msgs = session_data.get("messages") or []

    scorecard = JudgeScorecard(
        feasibility=int(sc_raw.get("feasibility", 5)),
        market_logic=int(sc_raw.get("market_logic", 5)),
        execution_risk=int(sc_raw.get("execution_risk", 5)),
        ethics_clarity=int(sc_raw.get("ethics_clarity", 5)),
        overall_verdict=str(sc_raw.get("overall_verdict") or session_data.get("verdict") or ""),
        top_action_items=list(sc_raw.get("top_action_items") or []),
        weakest_section_quote=str(sc_raw.get("weakest_section_quote") or ""),
        rewritten_section=str(sc_raw.get("rewritten_section") or session_data.get("rewritten_section") or ""),
    )

    fact_report = FactCheckReport.model_validate(
        {
            "doc_name": session_data.get("doc_name", "Saved Document"),
            "claims": fc_raw.get("claims", []),
            "supported_count": fc_raw.get("supported_count", 0),
            "disputed_count": fc_raw.get("disputed_count", 0),
            "unverified_count": fc_raw.get("unverified_count", 0),
            "mode": fc_raw.get("mode", "offline-fallback"),
        }
    )

    r1: List[DebateMessage] = []
    r2: List[DebateMessage] = []
    all_cites: List[CitationItem] = []

    for m in raw_msgs:
        cites_raw = m.get("citations_json") if "citations_json" in m else m.get("citations", [])
        cites = [CitationItem.model_validate(c) for c in (cites_raw or [])]
        all_cites.extend(cites)
        msg_obj = DebateMessage(
            round_number=int(m.get("round_number", 1)),
            speaker=str(m.get("speaker", "Critic")),
            speaker_slug=str(m.get("speaker_slug", "saved")),
            speaker_lens=str(m.get("speaker_lens", "Board Member")),
            target=str(m.get("target", "Document")),
            content=str(m.get("content", "")),
            citations=cites,
            provider=str(m.get("provider", "saved")),
            model=str(m.get("model", "archive")),
        )
        if msg_obj.round_number == 1:
            r1.append(msg_obj)
        else:
            r2.append(msg_obj)

    persona_names = session_data.get("selected_personas") or []
    selected_personas = [
        {"name": str(n), "slug": str(n).lower().replace(" ", "_"), "lens": "Board Critic"}
        for n in persona_names
    ]

    result = DebateResult(
        doc_name=str(session_data.get("doc_name", "Saved Document")),
        selected_personas=selected_personas,
        fact_check_report=fact_report,
        round_1_messages=r1,
        round_2_messages=r2,
        scorecard=scorecard,
        all_citations=all_cites,
        providers_used=["archived-session"],
    )

    st.session_state["doc_name"] = result.doc_name
    st.session_state["fact_check_report"] = fact_report
    st.session_state["debate_result"] = result
    st.session_state["active_session_id"] = str(session_data.get("id", ""))
    st.session_state["markdown_report"] = build_markdown_report(result)


def badge_html(status: str) -> str:
    s = status.strip().lower()
    cls = "badge-unverified"
    if s == "supported":
        cls = "badge-supported"
    elif s == "disputed":
        cls = "badge-disputed"
    return f'<span class="status-badge {cls}">{html.escape(status)}</span>'


# ---------------------------------------------------------------------------
# Authentication Gate (Login & Registration with Supabase Auth + RBAC)
# ---------------------------------------------------------------------------
def render_auth_gate(store: SupabaseStore) -> None:
    db_status = store.status()
    db_badge_color = "#34D399" if db_status["connected"] else "#38BDF8"

    st.markdown(
        f"""
        <div class="auth-shell">
            <div class="masthead-kicker">Nordic Mist Boardroom · Secure Access</div>
            <h1 class="masthead-title" style="font-size:1.95rem;">Boardroom of Devil's Advocates</h1>
            <p style="color:#CBD5E1;font-size:0.92rem;margin-top:6px;">
                Sign in or create an account to stress-test proposals with 15 built-in critics,
                AI-generated favourite thinkers, automated claim fact-checking, and Supabase cloud persistence.
            </p>
            <div class="mono" style="font-size:0.74rem;color:{db_badge_color};margin-top:8px;">
                ● Auth &amp; DB Backend: {html.escape(db_status['mode'])}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    _, mid, _ = st.columns([0.18, 0.64, 0.18])
    with mid:
        tab_login, tab_register = st.tabs(["Sign In", "Create Account"])

        with tab_login:
            with st.form("login_form"):
                l_email = st.text_input("Email Address", placeholder="you@example.com")
                l_password = st.text_input("Password", type="password", placeholder="Enter your password")
                l_submit = st.form_submit_button("Sign In to Boardroom", type="primary", use_container_width=True)
                if l_submit:
                    ok, msg, profile = store.login_user(l_email, l_password)
                    if ok and profile:
                        st.session_state["auth_user"] = profile
                        st.success(msg)
                        st.rerun()
                    else:
                        st.error(msg)

        with tab_register:
            with st.form("register_form"):
                r_name = st.text_input("Full Name", placeholder="e.g., Kuntumalla Madan Kumar")
                r_email = st.text_input("Email Address", placeholder="you@example.com")
                r_password = st.text_input("Password (min 6 chars)", type="password")
                r_confirm = st.text_input("Confirm Password", type="password")
                r_role = st.selectbox(
                    "Account Role (RBAC)",
                    options=["analyst", "admin"],
                    format_func=lambda r: "Analyst (Standard User)" if r == "analyst" else "Admin (Boardroom Oversight)",
                )
                r_submit = st.form_submit_button("Register Account", type="primary", use_container_width=True)
                if r_submit:
                    if r_password != r_confirm:
                        st.error("Passwords do not match.")
                    else:
                        ok, msg, profile = store.register_user(r_email, r_password, r_name, r_role)
                        if ok and profile:
                            st.session_state["auth_user"] = profile
                            st.success(msg)
                            st.rerun()
                        else:
                            st.error(msg)

        # Quick local guest preview option ONLY when Supabase is not yet connected
        if not db_status["connected"]:
            st.caption("Testing offline before connecting Supabase? You can register above or enter Demo Guest Mode:")
            if st.button("Continue as Offline Demo Guest", use_container_width=True):
                st.session_state["auth_user"] = {
                    "id": "guest-offline-user",
                    "email": "guest@boardroom.local",
                    "full_name": "Demo Guest",
                    "role": "analyst",
                }
                st.rerun()


# ---------------------------------------------------------------------------
# Main Application Entry
# ---------------------------------------------------------------------------
store = get_persistence_store()
rag_store = get_rag_store()
init_session_state(store)

if st.session_state["auth_user"] is None:
    render_auth_gate(store)
    st.stop()

current_user: dict = st.session_state["auth_user"]
is_admin = str(current_user.get("role", "analyst")).lower() == "admin"

rag_store.index_personas(st.session_state["characters"])

# -------------------- SIDEBAR --------------------
with st.sidebar:
    # Logged-In User Profile & Logout
    role_badge = "ADMIN" if is_admin else "ANALYST"
    st.markdown(
        f"""
        <div class="stone-card" style="border-left:3px solid #34D399;padding:10px 12px;">
            <div style="display:flex;justify-content:space-between;align-items:center;">
                <span style="font-weight:600;color:#F8FAFC;font-size:0.90rem;">{html.escape(str(current_user.get('full_name') or 'User'))}</span>
                <span class="status-badge badge-supported">{role_badge}</span>
            </div>
            <div class="mono" style="font-size:0.72rem;color:#94A3B8;margin-top:2px;">{html.escape(str(current_user.get('email') or ''))}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if st.button("Sign Out", use_container_width=True):
        store.logout_user()
        st.session_state["auth_user"] = None
        st.session_state["debate_result"] = None
        st.rerun()

    st.markdown("### Boardroom Controls")

    # 0. Browser-Only API Key (BYOK)
    with st.expander("🔑 API Key (Browser-Only / Private)", expanded=True):
        provider_options = {
            "gemini": "Google Gemini (Free Tier)",
            "groq": "Groq (Free Tier)",
            "openrouter": "OpenRouter (Free Tier)",
        }
        chosen_provider = st.selectbox(
            "AI Provider",
            options=list(provider_options.keys()),
            index=list(provider_options.keys()).index(st.session_state["user_api_provider"]),
            format_func=lambda k: provider_options[k],
            key="provider_select_widget",
        )
        st.session_state["user_api_provider"] = chosen_provider

        entered_key = st.text_input(
            "Paste your API Key",
            value=st.session_state["user_api_key"],
            type="password",
            placeholder="Leave blank for Offline Demo Mode",
            help="Stays strictly inside your active browser session memory. Never saved to disk, logs, or database.",
        )
        st.session_state["user_api_key"] = entered_key.strip()

        if st.session_state["user_api_key"]:
            if st.button("Clear API Key", use_container_width=True):
                st.session_state["user_api_key"] = ""
                st.rerun()

        st.markdown(
            '<div class="byok-note">🔒 Isolated to this browser session only. Never saved to disk or shared with other users.</div>',
            unsafe_allow_html=True,
        )

    llm_client = build_session_llm_client()
    api_connected = not llm_client.is_offline_demo()

    # Status Card
    db_status = store.status()
    active_llms = llm_client.get_active_providers()
    if llm_client.using_browser_key:
        llm_label = f"{st.session_state['user_api_provider'].upper()} (Browser Key)"
        llm_color = "#34D399"
    elif active_llms:
        llm_label = ", ".join(p.upper() for p in active_llms)
        llm_color = "#34D399"
    else:
        llm_label = "Offline Demo Mode (15 Legends)"
        llm_color = "#38BDF8"

    db_color = "#34D399" if db_status["connected"] else "#38BDF8"

    st.markdown(
        f"""
        <div class="stone-card">
            <div class="mono" style="font-size:0.70rem;color:#94A3B8;">PERSISTENCE</div>
            <div class="mono" style="font-size:0.80rem;font-weight:600;color:{db_color};">● {html.escape(db_status['mode'])}</div>
            <div style="font-size:0.73rem;color:#94A3B8;margin-top:2px;">{html.escape(db_status['detail'])}</div>
            <hr style="margin:8px 0;border:none;border-top:1px solid rgba(148,163,184,0.22);"/>
            <div class="mono" style="font-size:0.70rem;color:#94A3B8;">LLM ENGINE</div>
            <div class="mono" style="font-size:0.80rem;font-weight:600;color:{llm_color};">● {html.escape(llm_label)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # 1. PDF Upload & Sample Loader
    st.markdown("#### 1. Briefing Document (PDF)")
    uploaded = st.file_uploader("Upload pitch deck, memo, or proposal", type=["pdf"], key="pdf_uploader")
    if uploaded is not None:
        raw_bytes = uploaded.getvalue()
        if st.session_state["doc_name"] != uploaded.name or st.session_state["doc_bytes"] != raw_bytes:
            with st.spinner("Indexing PDF into Dual-RAG store..."):
                ingest_uploaded_pdf(uploaded.name, raw_bytes, rag_store, store)
            st.success(f"Indexed `{uploaded.name}` ({st.session_state['doc_page_count']} pages).")

    sample_path = Path("tests/sample_pitch.pdf")
    if sample_path.exists():
        if st.button("Load Sample Pitch PDF (AetherGrid)", use_container_width=True):
            with st.spinner("Indexing sample_pitch.pdf..."):
                ingest_uploaded_pdf("sample_pitch.pdf", sample_path.read_bytes(), rag_store, store)
            st.rerun()

    if st.session_state["doc_name"]:
        st.caption(
            f"Active PDF: `{st.session_state['doc_name']}` · "
            f"{st.session_state['doc_page_count']} pages · {st.session_state['doc_chunk_count']} chunks"
        )

    st.divider()

    # 2. Critic Roster (15 Offline Legends + AI Add Favourite Person + Manual Custom)
    st.markdown("#### 2. Select 3 Board Critics")
    st.caption(f"{len(st.session_state['characters'])} critics available · Starred favourites load first.")

    characters: List[dict] = st.session_state["characters"]
    slug_to_char: Dict[str, dict] = {c["slug"]: c for c in characters}

    # ✨ AI-Powered Favourite Person Generator (Unlocked when API key is connected)
    with st.expander("✨ Add Your Favourite Person (AI)", expanded=api_connected):
        if api_connected:
            st.caption("API connected! Enter any thinker, founder, scientist, or fictional strategist to auto-build their rubric.")
            with st.form("ai_fav_person_form", clear_on_submit=True):
                fav_person_name = st.text_input(
                    "Person Name",
                    placeholder="e.g., Elon Musk, Batman, Marie Curie, Warren Buffett",
                )
                fav_person_focus = st.text_input(
                    "Optional Critique Focus",
                    placeholder="e.g., Unit economics, engineering realism, strategy",
                )
                ai_gen_submit = st.form_submit_button("Generate & Add to Favourites", type="primary", use_container_width=True)
                if ai_gen_submit:
                    if not fav_person_name.strip():
                        st.error("Please enter a person's name.")
                    else:
                        with st.spinner(f"Building Devil's Advocate rubric for {fav_person_name.strip()}..."):
                            generated = llm_client.generate_custom_persona(fav_person_name, fav_person_focus)
                            created = store.save_custom_character(
                                name=generated["name"],
                                lens=generated["lens"],
                                debate_style=generated["debate_style"],
                                rubric_notes=generated["rubric_notes"],
                                is_favourite=True,
                                user_id=current_user.get("id"),
                            )
                            refresh_characters(store)
                            rag_store.index_personas(st.session_state["characters"])
                        st.success(f"Added **{created['name']}** ({created['lens']}) to your Favourites!")
                        st.rerun()
        else:
            st.info(
                "Connect a free-tier **Gemini, Groq, or OpenRouter API key** above to auto-generate any favourite person in 1 click! "
                "Offline mode already includes **15 built-in critics** (Socrates, Feynman, Sherlock, Machiavelli, Taleb, Munger, Sun Tzu, Aristotle, Tony Stark, L, and 5 more)."
            )

    with st.expander("Manage Favourites & Custom Critics", expanded=False):
        for char in characters:
            is_custom = bool(char.get("is_custom", False))
            cols = st.columns([0.18, 0.64, 0.18]) if is_custom else st.columns([0.20, 0.80])
            is_fav = bool(char.get("is_favourite", False))
            star_icon = "★" if is_fav else "☆"
            if cols[0].button(star_icon, key=f"fav_btn_{char['slug']}", help="Toggle favourite"):
                store.toggle_favourite(char, not is_fav)
                refresh_characters(store)
                st.rerun()
            tag = " (Custom)" if is_custom else ""
            cols[1].markdown(
                f"**{char['name']}**{tag}  \n<span style='font-size:0.74rem;color:#94A3B8;'>{char['lens']}</span>",
                unsafe_allow_html=True,
            )
            if is_custom:
                if cols[2].button("🗑", key=f"del_char_{char['slug']}", help="Delete custom critic"):
                    store.delete_character(char["slug"])
                    st.session_state["selected_slugs"] = [
                        s for s in st.session_state["selected_slugs"] if s != char["slug"]
                    ]
                    refresh_characters(store)
                    st.rerun()

    valid_defaults = [s for s in st.session_state["selected_slugs"] if s in slug_to_char][:3]
    selected_slugs = st.multiselect(
        "Panel Members (select exactly 3)",
        options=[c["slug"] for c in characters],
        default=valid_defaults,
        format_func=lambda s: f"{'★ ' if slug_to_char[s].get('is_favourite') else ''}{slug_to_char[s]['name']} — {slug_to_char[s]['lens'].split('—')[0].strip()}",
        max_selections=3,
    )
    st.session_state["selected_slugs"] = selected_slugs

    with st.expander("Manual Custom Character Creator", expanded=False):
        with st.form("custom_character_form", clear_on_submit=True):
            c_name = st.text_input("Character Name", placeholder="e.g., Clara Lindholm")
            c_lens = st.text_input("Role / Lens", placeholder="e.g., Enterprise Procurement CFO")
            c_style = st.text_input("Debate Style", placeholder="e.g., Blunt, contract-focused, ROI-obsessed")
            c_rubric = st.text_area(
                "Rubric Notes",
                placeholder="List key criteria, red flags, and questions this critic should enforce...",
                height=95,
            )
            c_fav = st.checkbox("Mark as Favourite", value=True)
            submitted_char = st.form_submit_button("Save Character", use_container_width=True)
            if submitted_char:
                if not c_name.strip() or not c_lens.strip() or not c_rubric.strip():
                    st.error("Please fill in Name, Role/Lens, and Rubric Notes.")
                else:
                    created = store.save_custom_character(
                        name=c_name,
                        lens=c_lens,
                        debate_style=c_style or "Analytical and direct",
                        rubric_notes=c_rubric,
                        is_favourite=c_fav,
                        user_id=current_user.get("id"),
                    )
                    refresh_characters(store)
                    rag_store.index_personas(st.session_state["characters"])
                    st.success(f"Saved custom critic: {created['name']}")
                    st.rerun()

    st.divider()

    # 3. Audit & Debate Controls
    st.markdown("#### 3. Audit & Debate Settings")
    enable_web_fact_check = st.checkbox("Enable DDGS Web Fact-Checking", value=False)
    max_claims = st.slider("Claims to Audit", min_value=3, max_value=8, value=5)

    can_run = bool(st.session_state["doc_text"]) and len(selected_slugs) == 3
    if not st.session_state["doc_text"]:
        st.info("Upload a PDF or load the sample pitch to begin.")
    elif len(selected_slugs) != 3:
        st.warning(f"Select exactly 3 critics ({len(selected_slugs)}/3 selected).")

    run_clicked = st.button(
        "Convene Boardroom Debate",
        type="primary",
        disabled=not can_run,
        use_container_width=True,
    )


# ---------------------------------------------------------------------------
# Run Fact-Checking + 3-Round Debate Pipeline
# ---------------------------------------------------------------------------
if run_clicked and can_run:
    selected_personas = [slug_to_char[s] for s in selected_slugs]
    progress_bar = st.progress(0.02, text="Starting automated claim extraction & fact-checking...")

    def _on_progress(label: str, pct: float) -> None:
        progress_bar.progress(min(1.0, max(0.0, pct)), text=label)

    fc_report = run_fact_check(
        doc_name=st.session_state["doc_name"],
        doc_text=st.session_state["doc_text"],
        llm_client=llm_client,
        max_claims=max_claims,
        enable_web=enable_web_fact_check,
    )
    st.session_state["fact_check_report"] = fc_report
    _on_progress("Fact-check audit complete. Convening Round 1...", 0.14)

    engine = DebateEngine(llm_client=llm_client, rag_store=rag_store)
    result = engine.run_full_debate(
        doc_name=st.session_state["doc_name"],
        doc_text=st.session_state["doc_text"],
        selected_personas=selected_personas,
        fact_check_report=fc_report,
        progress_callback=_on_progress,
    )

    flat_messages = [m.model_dump() for m in (result.round_1_messages + result.round_2_messages)]
    session_id = store.save_debate_session(
        doc_name=result.doc_name,
        pdf_storage_path=st.session_state["pdf_storage_path"],
        selected_personas=[p["name"] for p in selected_personas],
        scorecard=result.scorecard.model_dump(),
        fact_checks=fc_report.model_dump(),
        verdict=result.scorecard.overall_verdict,
        rewritten_section=result.scorecard.rewritten_section,
        messages=flat_messages,
        user_id=current_user.get("id"),
        user_email=str(current_user.get("email") or ""),
    )

    st.session_state["debate_result"] = result
    st.session_state["active_session_id"] = session_id
    st.session_state["markdown_report"] = build_markdown_report(result)
    progress_bar.empty()
    st.rerun()


# ---------------------------------------------------------------------------
# Main Nordic Mist Workspace
# ---------------------------------------------------------------------------
col_head, col_dl = st.columns([0.76, 0.24])
with col_head:
    st.markdown(
        """
        <div class="masthead">
            <div class="masthead-kicker">Nordic Mist Boardroom · Dual-RAG + Fact-Check Audit</div>
            <h1 class="masthead-title">Boardroom of Devil's Advocates</h1>
            <div class="masthead-sub">Adversarial document stress-testing across 15+ legendary critics, AI-generated favourite thinkers, automated claim verification, and a presiding judge rewrite.</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
with col_dl:
    st.markdown("<div style='height:26px;'></div>", unsafe_allow_html=True)
    if st.session_state["markdown_report"]:
        safe_stem = Path(st.session_state["doc_name"] or "boardroom_brief").stem
        st.download_button(
            label="Download Markdown Report",
            data=st.session_state["markdown_report"],
            file_name=f"{safe_stem}_boardroom_dossier.md",
            mime="text/markdown",
            use_container_width=True,
        )

result: DebateResult | None = st.session_state.get("debate_result")

if result is not None:
    sc = result.scorecard
    st.markdown(
        f"""
        <div class="stone-card" style="border-left: 3px solid #34D399;">
            <div class="mono" style="font-size:0.74rem;color:#34D399;text-transform:uppercase;letter-spacing:0.08em;">
                Presiding Verdict · {html.escape(result.doc_name)}
            </div>
            <div style="font-family:'Newsreader',Georgia,serif;font-size:1.18rem;margin-top:4px;color:#F8FAFC;">
                {html.escape(sc.overall_verdict)}
            </div>
        </div>
        <div class="kpi-strip">
            <div class="kpi-box"><div class="kpi-label">Feasibility</div><div class="kpi-value">{sc.feasibility}/10</div></div>
            <div class="kpi-box"><div class="kpi-label">Market Logic</div><div class="kpi-value">{sc.market_logic}/10</div></div>
            <div class="kpi-box"><div class="kpi-label">Execution Resilience</div><div class="kpi-value">{sc.execution_risk}/10</div></div>
            <div class="kpi-box"><div class="kpi-label">Ethics & Clarity</div><div class="kpi-value">{sc.ethics_clarity}/10</div></div>
        </div>
        """,
        unsafe_allow_html=True,
    )

tab_labels = ["Debate Rounds", "Fact-Check Audit", "Judge & Rewrite", "Citations", "Saved Debates"]
if is_admin:
    tab_labels.append("Admin Panel")

tabs = st.tabs(tab_labels)
tab_debate, tab_facts, tab_judge, tab_cites, tab_saved = tabs[:5]

# -------------------- TAB 1: DEBATE ROUNDS --------------------
with tab_debate:
    if result is None:
        st.markdown(
            """
            <div class="editorial-card">
                <h3 style="margin-top:0;">Ready to Convene the Boardroom</h3>
                <p style="color:#CBD5E1;">Choose any 3 critics from our <strong>15 built-in offline legends</strong> (including Socrates, Richard Feynman, Sherlock Holmes, Machiavelli, Taleb, Charlie Munger, Sun Tzu, Aristotle, Tony Stark, and L) — or paste your free-tier API key in the sidebar to <strong>auto-generate any favourite person</strong> in 1 click.</p>
                <p class="mono" style="font-size:0.80rem;color:#34D399;">Upload a PDF or click Load Sample Pitch PDF (AetherGrid), then click Convene Boardroom Debate.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        st.markdown("### Round 1 — Independent Critiques")
        for msg in result.round_1_messages:
            cites_html = "".join(
                f'<span class="citation-pill">{html.escape(c.source)} p.{c.page}</span>'
                for c in msg.citations[:4]
            )
            st.markdown(
                f"""
                <div class="editorial-card">
                    <div class="speaker-header">
                        <span class="speaker-name">{html.escape(msg.speaker)}</span>
                        <span class="speaker-lens">{html.escape(msg.speaker_lens)}</span>
                    </div>
                """,
                unsafe_allow_html=True,
            )
            st.markdown(msg.content)
            st.markdown(
                f"<div style='margin-top:10px;'>{cites_html} "
                f"<span class='mono' style='font-size:0.70rem;color:#94A3B8;float:right;'>{html.escape(msg.provider)}</span>"
                f"</div></div>",
                unsafe_allow_html=True,
            )

        st.markdown("### Round 2 — Cross-Examination")
        for msg in result.round_2_messages:
            cites_html = "".join(
                f'<span class="citation-pill">{html.escape(c.source)} p.{c.page}</span>'
                for c in msg.citations[:3]
            )
            st.markdown(
                f"""
                <div class="editorial-card">
                    <div class="speaker-header">
                        <span class="speaker-name">{html.escape(msg.speaker)} → {html.escape(msg.target)}</span>
                        <span class="speaker-lens">Cross-Examination</span>
                    </div>
                """,
                unsafe_allow_html=True,
            )
            st.markdown(msg.content)
            st.markdown(f"<div style='margin-top:10px;'>{cites_html}</div></div>", unsafe_allow_html=True)

# -------------------- TAB 2: FACT-CHECK AUDIT --------------------
with tab_facts:
    fc_report: FactCheckReport | None = result.fact_check_report if result else st.session_state.get("fact_check_report")
    if fc_report is None:
        st.info("Run a boardroom debate to generate the automated Claim Fact-Check Audit.")
    else:
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Supported", fc_report.supported_count)
        c2.metric("Disputed", fc_report.disputed_count)
        c3.metric("Unverified", fc_report.unverified_count)
        c4.metric("Audit Mode", fc_report.mode)

        st.markdown("---")
        for idx, claim in enumerate(fc_report.claims, start=1):
            url_html = (
                f'<a class="mono" href="{html.escape(claim.source_url)}" target="_blank" '
                f'style="font-size:0.78rem;color:#34D399;">{html.escape(claim.source_title or claim.source_url)} ↗</a>'
                if claim.source_url
                else f'<span class="mono" style="font-size:0.78rem;color:#94A3B8;">{html.escape(claim.source_title or "No external URL retrieved")}</span>'
            )
            st.markdown(
                f"""
                <div class="editorial-card">
                    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;flex-wrap:wrap;gap:6px;">
                        <span class="mono" style="font-size:0.76rem;color:#94A3B8;">CLAIM #{idx} · {html.escape(claim.category)} · {html.escape(claim.page_hint)}</span>
                        {badge_html(claim.status)}
                    </div>
                    <div style="font-family:'Newsreader',Georgia,serif;font-size:1.08rem;color:#F8FAFC;margin-bottom:8px;">
                        "{html.escape(claim.claim)}"
                    </div>
                    <div style="font-size:0.92rem;color:#CBD5E1;margin-bottom:8px;">
                        {html.escape(claim.explanation)}
                    </div>
                    <div>{url_html}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

# -------------------- TAB 3: JUDGE & REWRITE --------------------
with tab_judge:
    if result is None:
        st.info("Convene a debate to view the Presiding Judge's scorecard, Plotly charts, and editorial rewrite.")
    else:
        sc_dict = result.scorecard.model_dump()
        ch_left, ch_right = st.columns(2)
        with ch_left:
            st.plotly_chart(build_radar_chart(sc_dict), use_container_width=True)
        with ch_right:
            st.plotly_chart(build_score_breakdown_chart(sc_dict), use_container_width=True)

        st.markdown("### Top Action Items")
        for idx, item in enumerate(result.scorecard.top_action_items, start=1):
            st.markdown(f"**{idx}.** {item}")

        st.markdown("### Weakest Section Identified")
        st.markdown(
            f'<div class="quote-block">"{html.escape(result.scorecard.weakest_section_quote)}"</div>',
            unsafe_allow_html=True,
        )

        st.markdown("### Judge's Editorial Rewrite")
        st.markdown(
            f'<div class="rewrite-block">{html.escape(result.scorecard.rewritten_section)}</div>',
            unsafe_allow_html=True,
        )

# -------------------- TAB 4: CITATIONS --------------------
with tab_cites:
    if result is None or not result.all_citations:
        st.info("Retrieved document chunks and persona rubric citations will appear here after a debate.")
    else:
        kind_filter = st.radio(
            "Filter Evidence Ledger",
            options=["All", "Document Chunks", "Persona Rubrics"],
            horizontal=True,
        )
        filtered = [
            c
            for c in result.all_citations
            if kind_filter == "All"
            or (kind_filter == "Document Chunks" and c.kind == "document")
            or (kind_filter == "Persona Rubrics" and c.kind == "persona")
        ]
        for idx, cite in enumerate(filtered, start=1):
            st.markdown(
                f"""
                <div class="editorial-card" style="padding:12px 16px;">
                    <div class="mono" style="font-size:0.76rem;color:#34D399;margin-bottom:4px;">
                        [{idx}] {html.escape(cite.source)} · Page {cite.page} · {html.escape(cite.kind.upper())}
                    </div>
                    <div style="font-size:0.90rem;color:#CBD5E1;">{html.escape(cite.snippet)}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

# -------------------- TAB 5: SAVED DEBATES (Full CRUD) --------------------
with tab_saved:
    st.markdown("### Saved Boardroom Sessions")
    sessions = store.list_debate_sessions(limit=25, user_id=current_user.get("id"), is_admin=is_admin)
    if not sessions:
        st.info("No saved sessions yet. Run a boardroom debate and it will automatically persist here.")
    else:
        for sess in sessions:
            sess_id = str(sess.get("id", ""))
            doc_n = str(sess.get("doc_name", "Untitled.pdf"))
            created = str(sess.get("created_at", ""))[:19].replace("T", " ")
            personas = ", ".join(sess.get("selected_personas") or [])
            verdict_text = str(sess.get("verdict") or "")[:160]
            owner_note = f" · {sess.get('user_email')}" if (is_admin and sess.get("user_email")) else ""

            c_info, c_actions = st.columns([0.76, 0.24])
            with c_info:
                st.markdown(
                    f"""
                    <div class="editorial-card" style="padding:12px 16px;margin-bottom:8px;">
                        <div class="mono" style="font-size:0.74rem;color:#94A3B8;">{html.escape(created)} · ID {html.escape(sess_id[:8])}{html.escape(owner_note)}</div>
                        <div style="font-family:'Newsreader',Georgia,serif;font-size:1.12rem;font-weight:600;color:#F8FAFC;margin:2px 0;">{html.escape(doc_n)}</div>
                        <div class="mono" style="font-size:0.76rem;color:#34D399;margin-bottom:4px;">Panel: {html.escape(personas)}</div>
                        <div style="font-size:0.88rem;color:#CBD5E1;">{html.escape(verdict_text)}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            with c_actions:
                st.markdown("<div style='height:12px;'></div>", unsafe_allow_html=True)
                if st.button("Load Session", key=f"load_sess_{sess_id}", use_container_width=True):
                    loaded = store.load_debate_session(sess_id)
                    if loaded:
                        hydrate_saved_session(loaded)
                        st.success(f"Loaded `{doc_n}`.")
                        st.rerun()
                if st.button("Delete", key=f"del_sess_{sess_id}", use_container_width=True):
                    store.delete_debate_session(sess_id)
                    if st.session_state.get("active_session_id") == sess_id:
                        st.session_state["debate_result"] = None
                        st.session_state["active_session_id"] = ""
                    st.rerun()

# -------------------- TAB 6: ADMIN PANEL (RBAC) --------------------
if is_admin:
    with tabs[5]:
        st.markdown("### Admin Oversight Panel (RBAC)")
        st.caption("Visible only to users with the `admin` role.")
        profiles = store.list_profiles()
        all_sessions = store.list_debate_sessions(limit=100, is_admin=True)
        m1, m2, m3 = st.columns(3)
        m1.metric("Registered Users", len(profiles))
        m2.metric("Total Debate Sessions", len(all_sessions))
        m3.metric("Total Boardroom Critics", len(st.session_state["characters"]))
        st.markdown("#### Registered Profiles")
        if profiles:
            st.dataframe(
                [
                    {
                        "Full Name": p.get("full_name", ""),
                        "Email": p.get("email", ""),
                        "Role": p.get("role", "analyst"),
                        "Created": str(p.get("created_at", ""))[:19],
                    }
                    for p in profiles
                ],
                use_container_width=True,
            )
        else:
            st.info("No registered profiles found yet.")
