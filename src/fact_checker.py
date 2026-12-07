from __future__ import annotations

import json
import re
from typing import List, Literal

from pydantic import BaseModel, Field

from src.llm_client import LLMClient


class ExtractedClaim(BaseModel):
    claim: str
    category: str = "Quantitative Claim"
    page_hint: str = "Page 1"
    search_query: str = ""


class ClaimExtractionResult(BaseModel):
    claims: List[ExtractedClaim] = Field(default_factory=list)


class ClaimVerdict(BaseModel):
    claim: str
    category: str = "Quantitative Claim"
    page_hint: str = "Page 1"
    status: Literal["Supported", "Disputed", "Unverified"] = "Unverified"
    explanation: str
    source_title: str = ""
    source_url: str = ""
    search_query: str = ""


class FactCheckReport(BaseModel):
    doc_name: str
    claims: List[ClaimVerdict] = Field(default_factory=list)
    supported_count: int = 0
    disputed_count: int = 0
    unverified_count: int = 0
    mode: str = "web"  # "web" | "offline-fallback"


def _extract_json_block(raw: str) -> dict:
    raw = raw.strip()
    try:
        return json.loads(raw)
    except Exception:
        pass
    match = re.search(r"\{[\s\S]*\}", raw)
    if match:
        try:
            return json.loads(match.group(0))
        except Exception:
            pass
    return {}


def _regex_fallback_claims(doc_text: str, max_claims: int = 5) -> List[ExtractedClaim]:
    pattern = re.compile(
        r"[^.\n]{18,220}(?:\$\d[\d.,]*\s*(?:B|M|K|billion|million|trillion)?|\d+(?:\.\d+)?%|20\d\d)[^.\n]{0,120}\."
    )
    claims: List[ExtractedClaim] = []
    seen = set()
    for m in pattern.finditer(doc_text):
        cleaned = re.sub(r"\s+", " ", m.group(0)).strip()
        key = cleaned.lower()
        if key in seen or len(cleaned) < 24:
            continue
        seen.add(key)
        prefix = doc_text[: m.start()]
        pages = re.findall(r"\[Page (\d+)\]", prefix)
        page_hint = f"Page {pages[-1]}" if pages else "Page 1"
        query = re.sub(r"[^a-zA-Z0-9$% ]+", "", cleaned)[:90].strip()
        claims.append(
            ExtractedClaim(
                claim=cleaned,
                category="Market & Financial Metric" if ("$" in cleaned or "%" in cleaned) else "Timeline / Assertion",
                page_hint=page_hint,
                search_query=query,
            )
        )
        if len(claims) >= max_claims:
            break
    return claims


def extract_claims(doc_text: str, llm_client: LLMClient, max_claims: int = 5) -> List[ExtractedClaim]:
    """Extract concrete verifiable factual claims from the document."""
    excerpt = doc_text[:10000]
    system_prompt = (
        "You are an investigative fact-checker for an institutional investment committee. "
        "Extract the most important concrete, verifiable factual claims from the document: "
        "market sizes, growth rates, pricing/cost benchmarks, dates, regulatory timelines, or quantitative assertions. "
        "Return ONLY valid JSON matching: "
        '{"claims": [{"claim": "...", "category": "...", "page_hint": "Page X", "search_query": "..."}]}'
    )
    user_prompt = (
        f"Extract up to {max_claims} concrete factual claims from the following document text.\n\n"
        f"{excerpt}"
    )
    resp = llm_client.generate(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        temperature=0.1,
        max_tokens=900,
        json_mode=True,
        task_hint="extract_claims",
        context_meta={"doc_text": excerpt},
    )
    parsed = _extract_json_block(resp.text)
    try:
        extracted = ClaimExtractionResult.model_validate(parsed)
        if extracted.claims:
            return extracted.claims[:max_claims]
    except Exception:
        pass
    return _regex_fallback_claims(doc_text, max_claims=max_claims)


def _search_ddgs(query: str, max_results: int = 3) -> List[dict]:
    if not query.strip():
        return []
    try:
        from ddgs import DDGS

        with DDGS() as ddgs:
            results = list(ddgs.text(query, max_results=max_results))
        normalized = []
        for r in results:
            normalized.append(
                {
                    "title": str(r.get("title", "")).strip(),
                    "href": str(r.get("href", "") or r.get("url", "")).strip(),
                    "body": str(r.get("body", "") or r.get("snippet", "")).strip(),
                }
            )
        return normalized
    except Exception:
        return []


def verify_claim(
    claim_obj: ExtractedClaim,
    llm_client: LLMClient,
    enable_web: bool = True,
) -> ClaimVerdict:
    """Verify a single claim via DDGS web search + LLM synthesis, with clean offline fallback."""
    query = claim_obj.search_query.strip() or claim_obj.claim[:90]
    search_results = _search_ddgs(query, max_results=3) if enable_web else []

    if not search_results:
        reason = (
            "Web verification was disabled in sidebar settings; claim requires primary-source audit."
            if not enable_web
            else "No external search results were returned (network unavailable or query yielded empty results); "
            "marked Unverified until backed by a primary source."
        )
        return ClaimVerdict(
            claim=claim_obj.claim,
            category=claim_obj.category,
            page_hint=claim_obj.page_hint,
            status="Unverified",
            explanation=reason,
            source_title="Offline / No Search Result",
            source_url="",
            search_query=query,
        )

    evidence_text = "\n".join(
        f"- Title: {r['title']}\n  URL: {r['href']}\n  Snippet: {r['body']}"
        for r in search_results
    )
    system_prompt = (
        "You are an objective fact-checking analyst. Compare the document's claim against the web search snippets. "
        "Classify status strictly as one of: 'Supported', 'Disputed', or 'Unverified'. "
        "Return ONLY valid JSON: "
        '{"status": "Supported|Disputed|Unverified", "explanation": "1-2 crisp sentences", '
        '"source_title": "...", "source_url": "..."}'
    )
    user_prompt = (
        f"Document Claim ({claim_obj.page_hint}): {claim_obj.claim}\n\n"
        f"Web Search Snippets:\n{evidence_text}"
    )
    resp = llm_client.generate(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        temperature=0.1,
        max_tokens=400,
        json_mode=True,
        task_hint="verify_claim",
        context_meta={"claim": claim_obj.claim, "search_results": search_results},
    )
    parsed = _extract_json_block(resp.text)
    raw_status = str(parsed.get("status", "Unverified")).strip().title()
    if raw_status not in {"Supported", "Disputed", "Unverified"}:
        raw_status = "Unverified"

    top = search_results[0]
    return ClaimVerdict(
        claim=claim_obj.claim,
        category=claim_obj.category,
        page_hint=claim_obj.page_hint,
        status=raw_status,  # type: ignore[arg-type]
        explanation=str(parsed.get("explanation", "External search evidence was inconclusive.")).strip(),
        source_title=str(parsed.get("source_title") or top.get("title") or "Web Source").strip(),
        source_url=str(parsed.get("source_url") or top.get("href") or "").strip(),
        search_query=query,
    )


def run_fact_check(
    doc_name: str,
    doc_text: str,
    llm_client: LLMClient,
    max_claims: int = 5,
    enable_web: bool = True,
) -> FactCheckReport:
    extracted = extract_claims(doc_text=doc_text, llm_client=llm_client, max_claims=max_claims)
    verdicts: List[ClaimVerdict] = []
    any_web_hit = False
    for c in extracted:
        verdict = verify_claim(c, llm_client=llm_client, enable_web=enable_web)
        if verdict.source_url:
            any_web_hit = True
        verdicts.append(verdict)

    supported = sum(1 for v in verdicts if v.status == "Supported")
    disputed = sum(1 for v in verdicts if v.status == "Disputed")
    unverified = sum(1 for v in verdicts if v.status == "Unverified")

    return FactCheckReport(
        doc_name=doc_name,
        claims=verdicts,
        supported_count=supported,
        disputed_count=disputed,
        unverified_count=unverified,
        mode="web" if (enable_web and any_web_hit) else "offline-fallback",
    )


def format_fact_checks_for_prompt(report: FactCheckReport) -> str:
    if not report.claims:
        return "No quantitative factual claims were extracted for automated verification."
    lines = [
        f"Fact-Check Audit Summary: {report.supported_count} Supported | "
        f"{report.disputed_count} Disputed | {report.unverified_count} Unverified (mode: {report.mode})"
    ]
    for idx, c in enumerate(report.claims, start=1):
        src = f" — Source: {c.source_title} ({c.source_url})" if c.source_url else ""
        lines.append(
            f'{idx}. [{c.status.upper()}] ({c.page_hint}) "{c.claim}" -> {c.explanation}{src}'
        )
    return "\n".join(lines)
