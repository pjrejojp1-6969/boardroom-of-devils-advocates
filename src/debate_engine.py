from __future__ import annotations

import json
import re
from typing import Callable, List, Optional

from pydantic import BaseModel, Field

from src.fact_checker import FactCheckReport, format_fact_checks_for_prompt
from src.llm_client import LLMClient
from src.vector_store import DualRAGStore


class CitationItem(BaseModel):
    source: str
    page: int = 1
    snippet: str
    kind: str = "document"  # "document" | "persona"


class DebateMessage(BaseModel):
    round_number: int
    speaker: str
    speaker_slug: str
    speaker_lens: str
    target: str = "Document"
    content: str
    citations: List[CitationItem] = Field(default_factory=list)
    provider: str = ""
    model: str = ""


class JudgeScorecard(BaseModel):
    feasibility: int = Field(ge=1, le=10)
    market_logic: int = Field(ge=1, le=10)
    execution_risk: int = Field(ge=1, le=10)
    ethics_clarity: int = Field(ge=1, le=10)
    overall_verdict: str
    top_action_items: List[str] = Field(default_factory=list)
    weakest_section_quote: str
    rewritten_section: str


class DebateResult(BaseModel):
    doc_name: str
    selected_personas: List[dict]
    fact_check_report: FactCheckReport
    round_1_messages: List[DebateMessage]
    round_2_messages: List[DebateMessage]
    scorecard: JudgeScorecard
    all_citations: List[CitationItem]
    providers_used: List[str] = Field(default_factory=list)


def _format_chunks_for_prompt(chunks: List[dict], label: str) -> str:
    if not chunks:
        return f"No {label} excerpts retrieved."
    lines = []
    for idx, ch in enumerate(chunks, start=1):
        lines.append(f"[{label} #{idx} | {ch['source']} p.{ch['page']}]\n{ch['text']}")
    return "\n\n".join(lines)


def _parse_scorecard_json(raw: str) -> JudgeScorecard:
    cleaned = raw.strip()
    data = None
    try:
        data = json.loads(cleaned)
    except Exception:
        match = re.search(r"\{[\s\S]*\}", cleaned)
        if match:
            try:
                data = json.loads(match.group(0))
            except Exception:
                data = None

    if isinstance(data, dict):
        # Clamp scores safely to 1..10
        for field in ("feasibility", "market_logic", "execution_risk", "ethics_clarity"):
            try:
                val = int(round(float(data.get(field, 5))))
            except Exception:
                val = 5
            data[field] = max(1, min(10, val))
        if not isinstance(data.get("top_action_items"), list):
            data["top_action_items"] = [str(data.get("top_action_items", "Strengthen evidence and unit economics."))]
        data.setdefault("overall_verdict", "Conditional Hold — Additional validation required.")
        data.setdefault("weakest_section_quote", "Key commercial assumptions lack primary-source substantiation.")
        data.setdefault("rewritten_section", "Anchor projections to audited pilot benchmarks and staged capital gates.")
        return JudgeScorecard.model_validate(data)

    return JudgeScorecard(
        feasibility=5,
        market_logic=5,
        execution_risk=5,
        ethics_clarity=5,
        overall_verdict="Conditional Hold — Structured judge synthesis fell back to baseline scoring.",
        top_action_items=[
            "Substantiate headline market and financial figures with primary sources.",
            "Stress-test technical and regulatory timelines against historical baselines.",
            "Define explicit 90-day pilot conversion criteria.",
        ],
        weakest_section_quote="The proposal makes broad scaling assertions without audited evidence.",
        rewritten_section=(
            "Narrow initial deployment to a single verifiable beachhead segment and publish "
            "third-party benchmarks for all cost, margin, and timeline projections."
        ),
    )


class DebateEngine:
    """Orchestrates the 3-round Dual-RAG Devil's Advocates Boardroom debate."""

    def __init__(self, llm_client: LLMClient, rag_store: DualRAGStore) -> None:
        self.llm = llm_client
        self.rag = rag_store

    def run_full_debate(
        self,
        doc_name: str,
        doc_text: str,
        selected_personas: List[dict],
        fact_check_report: FactCheckReport,
        progress_callback: Optional[Callable[[str, float], None]] = None,
    ) -> DebateResult:
        def _progress(msg: str, pct: float) -> None:
            if progress_callback:
                progress_callback(msg, pct)

        fact_check_notes = format_fact_checks_for_prompt(fact_check_report)
        providers_used: List[str] = []
        all_citations: List[CitationItem] = []

        # -------------------- ROUND 1: Independent Critiques --------------------
        round_1_messages: List[DebateMessage] = []
        for idx, persona in enumerate(selected_personas):
            _progress(f"Round 1 — {persona['name']} examining evidence & fact-checks...", 0.15 + idx * 0.12)
            query = f"{persona['lens']} {persona.get('style', '')} key risks metrics claims flaws"
            retrieved = self.rag.dual_retrieve(
                doc_name=doc_name,
                persona_slug=persona["slug"],
                query_text=query,
                doc_k=4,
                rubric_k=2,
            )
            doc_chunks = retrieved["document_chunks"]
            rubric_chunks = retrieved["rubric_chunks"]

            citations = [
                CitationItem(
                    source=c["source"],
                    page=int(c["page"]),
                    snippet=c["text"][:320],
                    kind=c["kind"],
                )
                for c in (doc_chunks + rubric_chunks)
            ]
            all_citations.extend(citations)

            system_prompt = (
                f"You are {persona['name']} ({persona['lens']}).\n"
                f"Follow your evaluation rubric rigorously:\n{persona['system_instructions']}\n\n"
                "Write a sharp, editorial Round 1 Independent Critique (220-320 words). "
                "Cite specific document passages inline using [filename p.X] format, and explicitly call out "
                "any Disputed or Unverified claims from the Fact-Check Audit. Avoid fluff or generic praise."
            )
            user_prompt = (
                f"Document Under Review: {doc_name}\n\n"
                f"### Retrieved Document Evidence\n{_format_chunks_for_prompt(doc_chunks, 'DOC')}\n\n"
                f"### Retrieved Persona Rubric\n{_format_chunks_for_prompt(rubric_chunks, 'RUBRIC')}\n\n"
                f"### Automated Fact-Check Audit\n{fact_check_notes}\n\n"
                "Deliver your Round 1 Independent Critique."
            )
            resp = self.llm.generate(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=0.4,
                max_tokens=900,
                task_hint="round_1",
                context_meta={
                    "doc_name": doc_name,
                    "speaker": persona["name"],
                    "lens": persona["lens"],
                    "doc_chunks": doc_chunks,
                    "fact_check_summary": (
                        f"{fact_check_report.supported_count} Supported, "
                        f"{fact_check_report.disputed_count} Disputed, "
                        f"{fact_check_report.unverified_count} Unverified claims."
                    ),
                },
            )
            providers_used.append(f"{resp.provider}:{resp.model}")
            round_1_messages.append(
                DebateMessage(
                    round_number=1,
                    speaker=persona["name"],
                    speaker_slug=persona["slug"],
                    speaker_lens=persona["lens"],
                    target=doc_name,
                    content=resp.text,
                    citations=citations,
                    provider=resp.provider,
                    model=resp.model,
                )
            )

        # -------------------- ROUND 2: Cross-Examination --------------------
        round_2_messages: List[DebateMessage] = []
        r1_digest = "\n\n".join(
            f"**{m.speaker} ({m.speaker_lens}):**\n{m.content}" for m in round_1_messages
        )
        for idx, persona in enumerate(selected_personas):
            other_names = [p["name"] for p in selected_personas if p["slug"] != persona["slug"]]
            target_label = " & ".join(other_names) if other_names else "Board Panel"
            _progress(f"Round 2 — {persona['name']} cross-examining {target_label}...", 0.52 + idx * 0.11)

            retrieved = self.rag.dual_retrieve(
                doc_name=doc_name,
                persona_slug=persona["slug"],
                query_text=f"cross examination counterargument {target_label} {persona['lens']}",
                doc_k=3,
                rubric_k=1,
            )
            doc_chunks = retrieved["document_chunks"]
            citations = [
                CitationItem(
                    source=c["source"],
                    page=int(c["page"]),
                    snippet=c["text"][:320],
                    kind=c["kind"],
                )
                for c in doc_chunks
            ]
            all_citations.extend(citations)

            system_prompt = (
                f"You are {persona['name']} ({persona['lens']}).\n"
                "You are now in Round 2 (Cross-Examination) of the boardroom debate. "
                f"Directly challenge blind spots or overreaches in {target_label}'s Round 1 arguments, "
                "and press the single hardest unresolved flaw in the document. "
                "Keep it crisp (180-260 words) with inline [filename p.X] citations."
            )
            user_prompt = (
                f"Document: {doc_name}\n\n"
                f"### Round 1 Transcript\n{r1_digest}\n\n"
                f"### Supporting Document Excerpts\n{_format_chunks_for_prompt(doc_chunks, 'DOC')}\n\n"
                f"### Fact-Check Audit\n{fact_check_notes}\n\n"
                f"Deliver your Round 2 Cross-Examination targeting {target_label}."
            )
            resp = self.llm.generate(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=0.45,
                max_tokens=750,
                task_hint="round_2",
                context_meta={
                    "doc_name": doc_name,
                    "speaker": persona["name"],
                    "lens": persona["lens"],
                    "target": target_label,
                    "doc_chunks": doc_chunks,
                },
            )
            providers_used.append(f"{resp.provider}:{resp.model}")
            round_2_messages.append(
                DebateMessage(
                    round_number=2,
                    speaker=persona["name"],
                    speaker_slug=persona["slug"],
                    speaker_lens=persona["lens"],
                    target=target_label,
                    content=resp.text,
                    citations=citations,
                    provider=resp.provider,
                    model=resp.model,
                )
            )

        # -------------------- ROUND 3: Presiding Judge & Rewrite --------------------
        _progress("Round 3 — Presiding Judge synthesizing scorecard & editorial rewrite...", 0.88)
        r2_digest = "\n\n".join(
            f"**{m.speaker} -> {m.target}:**\n{m.content}" for m in round_2_messages
        )
        judge_system = (
            "You are the Presiding Editorial Judge of an investment & strategy boardroom. "
            "Synthesize the Round 1 critiques, Round 2 cross-examination, and Fact-Check Audit into a rigorous "
            "Pydantic JSON scorecard. Be fair, exacting, and concrete. Return ONLY valid JSON with exact keys: "
            "feasibility (int 1-10), market_logic (int 1-10), execution_risk (int 1-10, where 10 = lowest risk / "
            "highest execution resilience), ethics_clarity (int 1-10), overall_verdict (string), "
            "top_action_items (list of 4 concrete strings), weakest_section_quote (verbatim weak quote from document), "
            "rewritten_section (tight, evidence-grounded executive rewrite of that weakest section)."
        )
        judge_user = (
            f"Document: {doc_name}\n\n"
            f"### Document Excerpt\n{doc_text[:5500]}\n\n"
            f"### Fact-Check Audit\n{fact_check_notes}\n\n"
            f"### Round 1 Critiques\n{r1_digest}\n\n"
            f"### Round 2 Cross-Examination\n{r2_digest}\n\n"
            "Return the JudgeScorecard JSON object now."
        )
        judge_resp = self.llm.generate(
            system_prompt=judge_system,
            user_prompt=judge_user,
            temperature=0.2,
            max_tokens=1200,
            json_mode=True,
            task_hint="round_3_judge",
            context_meta={
                "doc_name": doc_name,
                "doc_chunks": [
                    {"source": c.source, "page": c.page, "text": c.snippet}
                    for c in all_citations[:3]
                ],
            },
        )
        providers_used.append(f"{judge_resp.provider}:{judge_resp.model}")
        scorecard = _parse_scorecard_json(judge_resp.text)

        # Deduplicate citations by (source, page, snippet[:60])
        unique_citations: List[CitationItem] = []
        seen_cites = set()
        for c in all_citations:
            key = (c.source, c.page, c.snippet[:60])
            if key not in seen_cites:
                seen_cites.add(key)
                unique_citations.append(c)

        _progress("Boardroom dossier complete.", 1.0)
        return DebateResult(
            doc_name=doc_name,
            selected_personas=selected_personas,
            fact_check_report=fact_check_report,
            round_1_messages=round_1_messages,
            round_2_messages=round_2_messages,
            scorecard=scorecard,
            all_citations=unique_citations,
            providers_used=sorted(set(providers_used)),
        )


def build_markdown_report(result: DebateResult) -> str:
    """Export a publication-ready Markdown research brief of the full boardroom debate."""
    sc = result.scorecard
    fc = result.fact_check_report
    panel_names = ", ".join(p["name"] for p in result.selected_personas)

    lines = [
        f"# Boardroom of Devil's Advocates — Editorial Dossier",
        f"",
        f"- **Document:** `{result.doc_name}`",
        f"- **Panel:** {panel_names}",
        f"- **Models Used:** `{', '.join(result.providers_used)}`",
        f"- **Overall Verdict:** {sc.overall_verdict}",
        f"",
        f"## Executive Scorecard",
        f"",
        f"| Dimension | Score (1–10) |",
        f"| :--- | :---: |",
        f"| Feasibility | **{sc.feasibility}/10** |",
        f"| Market Logic | **{sc.market_logic}/10** |",
        f"| Execution Resilience | **{sc.execution_risk}/10** |",
        f"| Ethics & Clarity | **{sc.ethics_clarity}/10** |",
        f"",
        f"## Fact-Check Audit ({fc.supported_count} Supported · {fc.disputed_count} Disputed · {fc.unverified_count} Unverified)",
        f"",
    ]
    for idx, c in enumerate(fc.claims, start=1):
        url_part = f" ([{c.source_title}]({c.source_url}))" if c.source_url else ""
        lines.append(f"{idx}. **[{c.status}]** `{c.page_hint}` — {c.claim}")
        lines.append(f"   - {c.explanation}{url_part}")

    lines.extend(["", "## Round 1 — Independent Critiques", ""])
    for m in result.round_1_messages:
        lines.append(f"### {m.speaker} — {m.speaker_lens}")
        lines.append(m.content)
        lines.append("")

    lines.extend(["## Round 2 — Cross-Examination", ""])
    for m in result.round_2_messages:
        lines.append(f"### {m.speaker} → {m.target}")
        lines.append(m.content)
        lines.append("")

    lines.extend(
        [
            "## Round 3 — Judge's Top Action Items & Rewrite",
            "",
            "### Top Action Items",
        ]
    )
    for item in sc.top_action_items:
        lines.append(f"- {item}")

    lines.extend(
        [
            "",
            "### Weakest Section (Quoted)",
            f"> {sc.weakest_section_quote}",
            "",
            "### Editorial Rewrite",
            sc.rewritten_section,
            "",
        ]
    )
    return "\n".join(lines)
