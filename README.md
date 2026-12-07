# Boardroom of Devil's Advocates

An adversarial multi-agent AI document stress-testing platform built with **Streamlit**, **Dual-RAG (ChromaDB + pypdf)**, **Automated Web Fact-Checking (DDGS)**, **Supabase PostgreSQL + Auth + Storage**, and **Browser-Only Bring Your Own Key (BYOK)** LLM integration.

---

## 1. Project Description
**Boardroom of Devil's Advocates** transforms any uploaded business pitch deck, project proposal, technical brief, or policy memo (PDF) into a structured three-round adversarial boardroom debate. Users authenticate via Supabase Auth, upload a PDF, select three specialist critics (from 15 built-in legendary personas or AI-generated custom favourite thinkers), run automated external claim fact-checking, and receive a binding Presiding Judge scorecard, Plotly analytics, and a concrete editorial rewrite of the document's weakest section.

---

## 2. Problem Statement
Founders, students, researchers, and product teams routinely suffer from confirmation bias when reviewing their own proposals. Standard single-prompt AI assistants tend to be overly agreeable, hallucinate unverified numbers, and fail to cross-examine quantitative claims against real-world data or opposing strategic lenses.

---

## 3. Objectives
- Provide a structured, evidence-cited multi-persona adversarial review workflow grounded in the uploaded PDF via Dual-RAG.
- Automate extraction and external web verification of quantitative claims (`Supported`, `Disputed`, `Unverified`).
- Deliver secure user authentication, role-based access control (`analyst` vs `admin`), and full CRUD persistence backed by online **Supabase PostgreSQL** and **Supabase Storage**.
- Protect user API credentials using **Browser-Only Session Isolation (BYOK)** so no secret keys are ever committed to GitHub or shared across users.
- Provide a responsive desktop-and-mobile **Nordic Mist** editorial interface with exportable Markdown dossiers.

---

## 4. Project Features
- **Authentication & Role-Based Access Control (RBAC):** Registration, Login, Logout, session persistence, and role-gated Admin Oversight Panel (`analyst` / `admin`).
- **15 Built-In Offline Critics:** Includes *Socrates (Assumption Hunter)*, *Richard Feynman (Anti-Jargon Physicist)*, *Sherlock Holmes (Deductive Skeptic)*, *Niccolò Machiavelli (Power Realist)*, *Nassim Nicholas Taleb (Fragility & Risk Critic)*, *Charlie Munger (Inversion Strategist)*, *Sun Tzu (Asymmetric Strategist)*, *Aristotle (Logic Auditor)*, *Tony Stark (Brutal Engineer)*, *L (Probabilistic Profiler)*, plus 5 executive specialists (*Ruthless VC*, *First-Principles Builder*, *Ethics & Risk Critic*, *Steve Jobs Lens*, *Chanakya Strategist*).
- **AI-Powered "Add Your Favourite Person" (When API Connected):** Type any real or fictional thinker/leader and automatically generate, favourite, and index a full Devil's Advocate rubric into Supabase and ChromaDB.
- **Full CRUD Persistence:** Create, read, update (star/unstar favourites), and delete custom critics and saved debate sessions.
- **Automated Claim Fact-Checking:** Extracts numerical/timeline assertions into Pydantic models and verifies them via `ddgs` web search.
- **3-Round Dual-RAG Debate & Presiding Judge:** Independent Critiques → Cross-Examination → Pydantic Scorecard (`Feasibility`, `Market Logic`, `Execution Resilience`, `Ethics & Clarity`), Plotly Radar & Bar Charts, and Editorial Rewrite.
- **Exportable Markdown Dossier:** One-click download of the complete boardroom transcript, fact-check audit, and judge rewrite.

---

## 5. Technology Stack
| Layer | Technologies |
| :--- | :--- |
| **Frontend UI** | Streamlit 1.38+, Custom Responsive CSS3 (Nordic Mist Theme), Plotly 5.24+ |
| **Backend & Orchestration** | Python 3.10+, Pydantic v2, Requests, `pypdf`, `ddgs` |
| **Vector Search (Dual-RAG)** | ChromaDB (`PersistentClient`) |
| **Database, Auth & Storage** | Supabase PostgreSQL, Supabase Auth (GoTrue), Supabase Storage (`pitch-pdfs`) |
| **Online AI APIs** | Google Gemini API, Groq OpenAI-Compatible API, OpenRouter API (with Offline Demo Fallback) |
| **Deployment** | Streamlit Community Cloud + GitHub |

---

## 6. Frontend Architecture and Technologies
- Built with **Streamlit** (`app.py`) styled via custom **Nordic Mist** CSS (`assets/nordic_mist_bg.jpg` embedded via cached base64 CSS, frosted dark-slate cards, Newsreader serif display headers, JetBrains Mono citations/KPIs, and `@media (max-width: 768px)` responsive breakpoints for mobile devices).
- Multi-tab workspace architecture: **Debate Rounds**, **Fact-Check Audit**, **Judge & Rewrite**, **Citations**, **Saved Debates**, and role-gated **Admin Panel**.
- Interactive **Plotly** radar and horizontal score-breakdown charts (`src/charts.py`).

---

## 7. Backend Architecture and Technologies
- Modular Python service layer under `src/`:
  - `src/ingest.py` — Page-attributed PDF extraction (`pypdf`) and starter persona markdown parser.
  - `src/vector_store.py` — Dual-RAG indexing and semantic retrieval across document chunks and persona rubrics (`chromadb`).
  - `src/fact_checker.py` — Claim extraction (`Pydantic`) and web verification (`ddgs`).
  - `src/llm_client.py` — Multi-provider REST client with per-session BYOK key isolation, automatic provider/model fallback, AI persona generator, and deterministic offline demo fallback.
  - `src/debate_engine.py` — 3-round adversarial debate orchestrator, citation ledger builder, Pydantic judge scorecard parser, and Markdown dossier generator.
  - `src/supabase_store.py` — Online Supabase Auth, PostgreSQL CRUD, and Storage upload manager.

---

## 8. Supabase Database Integration
The application connects directly to an online **Supabase PostgreSQL** instance using `supabase-py` (`create_client(SUPABASE_URL, SUPABASE_KEY)`), cached via `@st.cache_resource` in `app.py`:
- **PostgreSQL Tables:** Stores user profiles (`profiles`), custom/favourite critics (`characters`), debate metadata/scorecards (`debate_sessions`), and round-by-round transcripts (`debate_messages`).
- **Supabase Storage:** Uploads original PDF briefing documents to the `pitch-pdfs` bucket.
- **Connection Verification:** Sidebar displays a live connection indicator (`● Supabase PostgreSQL`).

---

## 9. Database Schema / Tables
Full SQL DDL is provided in `supabase/schema.sql`:

| Table | Primary Key | Key Columns | Relationships |
| :--- | :--- | :--- | :--- |
| `public.profiles` | `id (uuid)` | `email`, `full_name`, `role ('analyst' \| 'admin')`, `created_at` | Linked to Supabase Auth user UUID |
| `public.characters` | `id (uuid)` | `user_id`, `slug (unique)`, `name`, `lens`, `system_instructions`, `is_favourite`, `is_custom` | `user_id -> profiles.id` |
| `public.debate_sessions` | `id (uuid)` | `user_id`, `user_email`, `doc_name`, `pdf_storage_path`, `selected_personas (jsonb)`, `scorecard_json (jsonb)`, `fact_checks_json (jsonb)`, `verdict`, `rewritten_section` | `user_id -> profiles.id` |
| `public.debate_messages` | `id (uuid)` | `session_id`, `round_number`, `speaker`, `target`, `content`, `citations_json (jsonb)` | `session_id -> debate_sessions.id (ON DELETE CASCADE)` |

---

## 10. Authentication and Authorization
- **User Registration (`store.register_user`):** Validates email format, password length (`>= 6` chars), and password confirmation; calls `supabase.auth.sign_up(...)` and upserts a row in `public.profiles` with the selected role (`analyst` or `admin`).
- **User Login (`store.login_user`):** Authenticates credentials via `supabase.auth.sign_in_with_password(...)` and loads the user's role profile into `st.session_state["auth_user"]`.
- **Session Management & Logout:** Authenticated state persists across Streamlit reruns; clicking **Sign Out** invokes `supabase.auth.sign_out()` and clears `st.session_state["auth_user"]`.
- **Role-Based Access Control (RBAC):**
  - `analyst`: Accesses all debate tools, manages personal custom critics, and views/deletes their own saved sessions.
  - `admin`: Unlocks the **Admin Panel** tab with global user profile metrics and cross-user session oversight.

---

## 11. API Endpoints and Documentation
| Service | Endpoint / Method | HTTP Method | Purpose |
| :--- | :--- | :--- | :--- |
| **Supabase Auth** | `/auth/v1/signup` (`auth.sign_up`) | `POST` | Register new user account |
| **Supabase Auth** | `/auth/v1/token?grant_type=password` (`auth.sign_in_with_password`) | `POST` | Authenticate user & issue session |
| **Supabase Auth** | `/auth/v1/logout` (`auth.sign_out`) | `POST` | Terminate active user session |
| **Supabase PostgREST** | `/rest/v1/characters` | `GET / POST / PATCH / DELETE` | Full CRUD for critics & favourites |
| **Supabase PostgREST** | `/rest/v1/debate_sessions` | `GET / POST / DELETE` | Full CRUD for saved debates |
| **Supabase PostgREST** | `/rest/v1/debate_messages` | `GET / POST` | Store & retrieve debate transcripts |
| **Supabase Storage** | `/storage/v1/object/pitch-pdfs/{path}` | `POST` | Upload briefing PDF files |
| **Google Gemini API** | `https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent` | `POST` | Live LLM critique, persona & judge generation |
| **Groq API** | `https://api.groq.com/openai/v1/chat/completions` | `POST` | OpenAI-compatible fast inference |
| **OpenRouter API** | `https://openrouter.ai/api/v1/chat/completions` | `POST` | Multi-model free-tier fallback inference |

---

## 12. AI Integration Details

### Models, Versions & Hosting Type
- **Hosting Type:** **Online AI REST APIs** (with Browser-Only BYOK session isolation and a built-in deterministic Offline Demo Mode fallback when no key is provided).
- **Configured Model Chain (`src/llm_client.py`):**
  1. **Google Gemini:** `gemini-2.5-flash` (routes to `gemini-3.5-flash-lite`), `gemini-3.5-flash-lite`, `gemini-2.0-flash`
  2. **Groq:** `llama-3.3-70b-versatile`, `llama-3.1-8b-instant`
  3. **OpenRouter:** `meta-llama/llama-3.3-70b-instruct:free`, `google/gemma-3-27b-it:free`, `mistralai/mistral-small-3.1-24b-instruct:free`

### Official API Documentation Links
- **Google Gemini API Docs:** https://aistudio.google.com/docs/models/gemini-2.5-flash
- **Groq OpenAI-Compatible API Docs:** https://console.groq.com/docs/openai
- **OpenRouter Quickstart & API Docs:** https://openrouter.ai/docs/quickstart
- **Supabase Python Auth Docs:** https://supabase.com/docs/reference/python/auth-signinwithpassword

### AI Integration Architecture
```text
[User Browser (Streamlit UI)]
   │  (1) Upload PDF + Paste BYOK API Key (st.session_state only)
   ▼
[Dual-RAG Layer: pypdf + ChromaDB] ──► Document Chunks + 15+ Persona Rubrics
   │
   ▼
[Fact-Check Pipeline: Pydantic + DDGS] ──► ClaimVerdict (Supported / Disputed / Unverified)
   │
   ▼
[3-Round Debate Engine (src/debate_engine.py)]
   ├── Round 1: Independent Critiques (3 Critics × Online LLM API)
   ├── Round 2: Cross-Examination (Critic-to-Critic Rebuttals)
   └── Round 3: Presiding Judge (Structured JSON -> Pydantic JudgeScorecard)
   │
   ▼
[Supabase PostgreSQL + Storage] + [Plotly Charts + Markdown Dossier]
```

### Sample Input & Output
- **Sample Input:** `tests/sample_pitch.pdf` (AetherGrid energy-storage startup pitch claiming "$42B TAM by 2028" and "68% gross margins in Year 1") evaluated by **Socrates**, **Richard Feynman**, and **Nassim Nicholas Taleb**.
- **Sample Output (Structured Judge Scorecard JSON):**
```json
{
  "feasibility": 6,
  "market_logic": 5,
  "execution_risk": 4,
  "ethics_clarity": 6,
  "overall_verdict": "Conditional Hold — Strong problem framing, but unverified market size and aggressive Year-1 margin assumptions require pilot telemetry.",
  "top_action_items": [
    "Replace top-down TAM with bottom-up beachhead unit economics.",
    "Attach primary-source citations for all quantitative claims."
  ]
}
```
- **Credential Security:** API keys entered in the browser are never cached with `@st.cache_resource`, never written to disk or Supabase, and never committed to GitHub (`.env` is gitignored).

---

## 13. Project Folder Structure
```text
boardroom-of-devils-advocates/
├── .streamlit/
│   └── config.toml                 # Nordic Mist dark theme & upload limits
├── assets/
│   └── nordic_mist_bg.jpg          # Atmospheric twilight fjord backdrop
├── data/
│   └── personas/                   # 15 built-in offline critic rubrics (.md)
│       ├── socrates_assumption_hunter.md
│       ├── richard_feynman.md
│       ├── sherlock_holmes.md
│       ├── niccolo_machiavelli.md
│       ├── nassim_taleb.md
│       ├── charlie_munger.md
│       ├── sun_tzu.md
│       ├── aristotle_logic_auditor.md
│       ├── tony_stark.md
│       ├── l_death_note.md
│       ├── ruthless_vc.md
│       ├── first_principles_builder.md
│       ├── ethics_risk_critic.md
│       ├── steve_jobs_lens.md
│       └── chanakya_strategist.md
├── src/                            # Backend services & AI orchestration
│   ├── charts.py                   # Plotly radar & dimension bar charts
│   ├── debate_engine.py            # 3-round debate & Pydantic judge engine
│   ├── fact_checker.py             # Automated claim extraction + DDGS audit
│   ├── ingest.py                   # PDF chunking (pypdf) & persona loader
│   ├── llm_client.py               # Multi-provider BYOK LLM client + AI persona creator
│   ├── supabase_store.py           # Supabase Auth, RBAC, Postgres CRUD & Storage
│   └── vector_store.py             # ChromaDB Dual-RAG store
├── supabase/
│   └── schema.sql                  # PostgreSQL tables & pitch-pdfs bucket DDL
├── tests/
│   ├── generate_sample_pdf.py      # Sample pitch generator
│   └── sample_pitch.pdf            # Built-in test briefing document
├── app.py                          # Main Streamlit frontend & auth router
├── requirements.txt                # Python dependencies
├── .env.example                    # Environment variable template
├── .gitignore                      # Protects .env, .venv/, chroma_data/, local_data/
└── README.md                       # Complete capstone documentation
```

---

## 14. Installation and Setup Instructions
```bash
# 1. Clone the repository
git clone https://github.com/<YOUR_USERNAME>/boardroom-of-devils-advocates.git
cd boardroom-of-devils-advocates

# 2. Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate          # Windows PowerShell: .venv\Scripts\Activate.ps1

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure environment variables
cp .env.example .env               # Windows: Copy-Item .env.example .env

# 5. Initialize Supabase PostgreSQL
#    Open Supabase Dashboard -> SQL Editor -> Run supabase/schema.sql

# 6. Launch the app
streamlit run app.py
```

---

## 15. Environment Variables Configuration
Create a `.env` file locally (or configure **App Secrets** in Streamlit Community Cloud). Never commit `.env` to GitHub:

```env
# Required for Online Supabase PostgreSQL, Auth & Storage
SUPABASE_URL=https://your-project-id.supabase.co
SUPABASE_KEY=your-supabase-anon-or-service-key
SUPABASE_BUCKET=pitch-pdfs

# Optional Server-Side LLM Keys (Users can also enter keys directly in the browser)
GEMINI_API_KEY=
GROQ_API_KEY=
OPENROUTER_API_KEY=
```

---

## 16. Application Screenshots
> Capture and add screenshots of your running application to `assets/screenshots/` and link them below before final submission:
- **Login & Registration Screen (Supabase Auth + RBAC):** `assets/screenshots/01_auth_login.png`
- **Nordic Mist Boardroom & 15+ Critics Roster:** `assets/screenshots/02_boardroom_debate.png`
- **Automated Fact-Check Audit Tab:** `assets/screenshots/03_fact_check_audit.png`
- **Presiding Judge Radar Charts & Rewrite:** `assets/screenshots/04_judge_scorecard.png`
- **Saved Debates CRUD & Admin Panel:** `assets/screenshots/05_saved_debates.png`

---

## 17. Deployment Details
1. Push this repository to GitHub (`main` branch).
2. Sign in to **Streamlit Community Cloud** ([share.streamlit.io](https://share.streamlit.io)) with GitHub and click **New app**.
3. Select your repository, branch `main`, and main file `app.py`.
4. Open **Advanced settings → Secrets** and paste `SUPABASE_URL`, `SUPABASE_KEY`, and `SUPABASE_BUCKET = "pitch-pdfs"`.
5. Click **Deploy**. Your live app URL (`https://<your-app>.streamlit.app`) will be ready in ~2 minutes.

---

## 18. Future Enhancements
- Real-time streaming token output for Round 1 & Round 2 debates.
- Multi-document comparison mode (e.g., comparing v1 vs v2 of a pitch deck).
- Export to styled PDF executive dossier alongside Markdown.
- Team workspaces with shared annotation threads and Row-Level Security (RLS) policies.

---

## 19. References and Documentation
- Streamlit Documentation: https://docs.streamlit.io/
- Supabase Python SDK & Auth Reference: https://supabase.com/docs/reference/python/introduction
- Google Gemini API Documentation: https://aistudio.google.com/docs/models/gemini-2.5-flash
- Groq API Documentation: https://console.groq.com/docs/openai
- OpenRouter API Documentation: https://openrouter.ai/docs/quickstart
- ChromaDB Documentation: https://docs.trychroma.com/
- Pydantic v2 Documentation: https://docs.pydantic.dev/
