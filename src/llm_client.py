from __future__ import annotations

import json
import os
import re
from typing import Any, Dict, List, Optional

import requests
from pydantic import BaseModel


def _get_secret(key: str) -> str:
    val = os.getenv(key, "").strip()
    if val:
        return val
    try:
        import streamlit as st

        if key in st.secrets:
            return str(st.secrets[key]).strip()
    except Exception:
        pass
    return ""


class LLMResponse(BaseModel):
    text: str
    provider: str
    model: str
    is_mock: bool = False


class LLMClient:
    """Multi-provider free-tier LLM client supporting per-session Browser BYOK keys,
    optional environment fallback, and deterministic Offline Demo Mode.
    """

    def __init__(
        self,
        timeout: int = 45,
        gemini_key: str = "",
        groq_key: str = "",
        openrouter_key: str = "",
        preferred_provider: str = "",
        allow_env_fallback: bool = True,
    ) -> None:
        self.timeout = timeout
        self.using_browser_key = bool(
            (gemini_key or "").strip()
            or (groq_key or "").strip()
            or (openrouter_key or "").strip()
        )

        # Browser-session keys take strict priority and are never written to disk
        self.gemini_key = (gemini_key or "").strip() or (_get_secret("GEMINI_API_KEY") if allow_env_fallback else "")
        self.groq_key = (groq_key or "").strip() or (_get_secret("GROQ_API_KEY") if allow_env_fallback else "")
        self.openrouter_key = (openrouter_key or "").strip() or (
            _get_secret("OPENROUTER_API_KEY") if allow_env_fallback else ""
        )

        provider_models: Dict[str, List[Dict[str, str]]] = {
            "gemini": [
                {"provider": "gemini", "model": "gemini-2.5-flash"},
                {"provider": "gemini", "model": "gemini-3.5-flash-lite"},
                {"provider": "gemini", "model": "gemini-2.0-flash"},
            ],
            "groq": [
                {"provider": "groq", "model": "llama-3.3-70b-versatile"},
                {"provider": "groq", "model": "llama-3.1-8b-instant"},
            ],
            "openrouter": [
                {"provider": "openrouter", "model": "meta-llama/llama-3.3-70b-instruct:free"},
                {"provider": "openrouter", "model": "google/gemma-3-27b-it:free"},
                {"provider": "openrouter", "model": "mistralai/mistral-small-3.1-24b-instruct:free"},
            ],
        }

        order = ["gemini", "groq", "openrouter"]
        pref = (preferred_provider or "").strip().lower()
        if pref in order:
            order.remove(pref)
            order.insert(0, pref)

        key_map = {
            "gemini": self.gemini_key,
            "groq": self.groq_key,
            "openrouter": self.openrouter_key,
        }

        self.provider_chain: List[Dict[str, str]] = []
        for p in order:
            if key_map[p]:
                self.provider_chain.extend(provider_models[p])

    def get_active_providers(self) -> List[str]:
        seen: List[str] = []
        for entry in self.provider_chain:
            p = entry["provider"]
            if p not in seen:
                seen.append(p)
        return seen

    def is_offline_demo(self) -> bool:
        return len(self.provider_chain) == 0

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.35,
        max_tokens: int = 1200,
        json_mode: bool = False,
        task_hint: str = "general",
        context_meta: Optional[Dict[str, Any]] = None,
    ) -> LLMResponse:
        errors: List[str] = []
        for entry in self.provider_chain:
            provider = entry["provider"]
            model = entry["model"]
            try:
                if provider == "gemini":
                    text = self._call_gemini(model, system_prompt, user_prompt, temperature, max_tokens, json_mode)
                elif provider == "groq":
                    text = self._call_openai_compat(
                        url="https://api.groq.com/openai/v1/chat/completions",
                        api_key=self.groq_key,
                        model=model,
                        system_prompt=system_prompt,
                        user_prompt=user_prompt,
                        temperature=temperature,
                        max_tokens=max_tokens,
                        json_mode=json_mode,
                    )
                else:
                    text = self._call_openai_compat(
                        url="https://openrouter.ai/api/v1/chat/completions",
                        api_key=self.openrouter_key,
                        model=model,
                        system_prompt=system_prompt,
                        user_prompt=user_prompt,
                        temperature=temperature,
                        max_tokens=max_tokens,
                        json_mode=json_mode,
                        extra_headers={
                            "HTTP-Referer": "https://boardroom-of-devils-advocates.streamlit.app",
                            "X-Title": "Boardroom of Devils Advocates",
                        },
                    )
                if text and text.strip():
                    return LLMResponse(text=text.strip(), provider=provider, model=model, is_mock=False)
            except Exception as exc:
                errors.append(f"{provider}/{model}: {exc}")
                continue

        mock_text = self._generate_offline_mock(
            task_hint=task_hint,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            context_meta=context_meta or {},
        )
        return LLMResponse(
            text=mock_text,
            provider="offline-demo",
            model="deterministic-editorial-mock",
            is_mock=True,
        )


    def generate_custom_persona(self, person_name: str, extra_notes: str = "") -> Dict[str, str]:
        """Use the connected live LLM API to generate a rich Devil's Advocate rubric
        for any favourite real or fictional thinker/leader requested by the user.
        """
        clean_name = person_name.strip()
        system_prompt = (
            "You are a senior persona architect for an adversarial executive boardroom app. "
            "Return ONLY valid JSON with keys: name, lens, debate_style, rubric_notes."
        )
        user_prompt = (
            f"Create a sharp, realistic Devil's Advocate critic profile inspired by: {clean_name}.\n"
            f"Optional user focus: {extra_notes.strip() or 'General strategic, logical, and execution critique'}\n"
            "Requirements:\n"
            "- name: crisp display name\n"
            "- lens: 4-8 word role/archetype title (e.g., 'First-Principles Rocket Engineer')\n"
            "- debate_style: 1 sentence describing tone and questioning style\n"
            "- rubric_notes: 4 numbered evaluation criteria + 2 signature red flags (plain text/markdown)"
        )
        resp = self.generate(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=0.45,
            max_tokens=700,
            json_mode=True,
            task_hint="generate_persona",
        )
        raw = resp.text.strip()
        # Extract JSON block safely
        start = raw.find("{")
        end = raw.rfind("}")
        if start != -1 and end != -1:
            try:
                parsed = json.loads(raw[start : end + 1])
                return {
                    "name": str(parsed.get("name") or clean_name).strip(),
                    "lens": str(parsed.get("lens") or "Custom Specialist Critic").strip(),
                    "debate_style": str(parsed.get("debate_style") or "Direct, analytical, and evidence-driven").strip(),
                    "rubric_notes": str(parsed.get("rubric_notes") or f"Evaluate claims through the lens of {clean_name}.").strip(),
                    "provider": resp.provider,
                    "model": resp.model,
                }
            except Exception:
                pass
        return {
            "name": clean_name,
            "lens": f"{clean_name} — Custom Adversarial Critic",
            "debate_style": "Direct, incisive, and evidence-focused",
            "rubric_notes": (
                f"1. Stress-test headline assumptions using {clean_name}'s signature mental models.\n"
                f"2. Challenge unverified metrics and missing operational proof.\n"
                f"3. Expose hidden incentives, bottlenecks, and downside risks.\n"
                f"4. Demand a falsifiable 90-day validation milestone."
            ),
            "provider": resp.provider,
            "model": resp.model,
        }

    def _call_gemini(
        self,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        max_tokens: int,
        json_mode: bool,
    ) -> str:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={self.gemini_key}"
        payload: Dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": temperature,
                "maxOutputTokens": max_tokens,
            },
        }
        if json_mode:
            payload["generationConfig"]["responseMimeType"] = "application/json"

        resp = requests.post(url, json=payload, timeout=self.timeout)
        if resp.status_code >= 400:
            raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:220]}")
        data = resp.json()
        candidates = data.get("candidates") or []
        if not candidates:
            raise RuntimeError("Empty Gemini candidates")
        parts = candidates[0].get("content", {}).get("parts", [])
        return "".join(p.get("text", "") for p in parts)

    def _call_openai_compat(
        self,
        url: str,
        api_key: str,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        max_tokens: int,
        json_mode: bool,
        extra_headers: Optional[Dict[str, str]] = None,
    ) -> str:
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        if extra_headers:
            headers.update(extra_headers)
        payload: Dict[str, Any] = {
            "model": model,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        resp = requests.post(url, headers=headers, json=payload, timeout=self.timeout)
        if resp.status_code >= 400:
            raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:220]}")
        data = resp.json()
        return data["choices"][0]["message"]["content"]

    @staticmethod
    def _generate_offline_mock(
        task_hint: str,
        system_prompt: str,
        user_prompt: str,
        context_meta: Dict[str, Any],
    ) -> str:
        doc_name = context_meta.get("doc_name", "uploaded_document.pdf")
        speaker = context_meta.get("speaker", "Board Critic")
        lens = context_meta.get("lens", "Analytical Review")
        snippets: List[dict] = context_meta.get("doc_chunks", [])
        first_cite = (
            f"[{snippets[0]['source']} p.{snippets[0]['page']}]"
            if snippets
            else f"[{doc_name} p.1]"
        )
        second_cite = (
            f"[{snippets[1]['source']} p.{snippets[1]['page']}]"
            if len(snippets) > 1
            else first_cite
        )
        sample_quote = (
            snippets[0]["text"][:220].replace("\n", " ").strip()
            if snippets
            else "The proposal asserts rapid market adoption and high gross margins without third-party validation."
        )

        if task_hint == "extract_claims":
            doc_text = context_meta.get("doc_text", user_prompt)
            candidates = re.findall(
                r"[^.\n]{20,220}(?:\$\d[\d.,]*\s*(?:B|M|K|billion|million)?|\d+(?:\.\d+)?%|20\d\d)[^.\n]{0,120}\.",
                doc_text,
            )
            claims = []
            seen = set()
            for raw_c in candidates:
                cleaned = re.sub(r"\s+", " ", raw_c).strip()
                if cleaned.lower() in seen or len(cleaned) < 25:
                    continue
                seen.add(cleaned.lower())
                page_m = re.search(r"\[Page (\d+)\]", doc_text[: max(1, doc_text.find(raw_c))])
                page_hint = f"Page {page_m.group(1)}" if page_m else "Page 1"
                claims.append(
                    {
                        "claim": cleaned,
                        "category": "Market & Financial Metric" if ("$" in cleaned or "%" in cleaned) else "Timeline / Fact",
                        "page_hint": page_hint,
                        "search_query": re.sub(r"[^a-zA-Z0-9$% ]+", "", cleaned)[:90],
                    }
                )
                if len(claims) >= 5:
                    break
            if not claims:
                claims = [
                    {
                        "claim": "The proposal projects aggressive commercial scaling within 18 months.",
                        "category": "Timeline / Fact",
                        "page_hint": "Page 1",
                        "search_query": f"{doc_name} market growth benchmark",
                    }
                ]
            return json.dumps({"claims": claims})

        if task_hint == "verify_claim":
            claim_text = context_meta.get("claim", "")
            results = context_meta.get("search_results", [])
            if not results:
                return json.dumps(
                    {
                        "status": "Unverified",
                        "explanation": "Offline Demo Mode or empty web search results prevented external verification of this claim.",
                        "source_title": "No external source retrieved",
                        "source_url": "",
                    }
                )
            top = results[0]
            nums = re.findall(r"\d+(?:\.\d+)?%?", claim_text)
            body = (top.get("body") or "") + " " + (top.get("title") or "")
            overlap = sum(1 for n in nums if n in body)
            status = "Supported" if (nums and overlap >= max(1, len(nums) // 2)) else "Disputed"
            explanation = (
                f"Retrieved external coverage partially aligns with key figures in the claim ({top.get('title', 'Web Source')})."
                if status == "Supported"
                else "External search snippets do not corroborate the exact figures or timeline stated in the document; primary source audit required."
            )
            return json.dumps(
                {
                    "status": status,
                    "explanation": explanation,
                    "source_title": top.get("title", "Web Search Result"),
                    "source_url": top.get("href", ""),
                }
            )

        if task_hint == "round_1":
            fc_summary = context_meta.get("fact_check_summary", "Several quantitative claims remain unverified.")
            return (
                f"### Core Thesis Challenge ({lens})\n"
                f"Reviewing **{doc_name}** through the {speaker} rubric exposes a sharp gap between headline ambition and verifiable evidence {first_cite}. "
                f'Specifically, the passage stating *"{sample_quote}..."* compresses multiple execution assumptions into a single unvalidated projection {second_cite}.\n\n'
                f"### Evidence & Fact-Check Gaps\n"
                f"- **Unproven Core Assumption:** The document treats customer adoption and margin expansion as linear, omitting sensitivity to procurement delays, pricing pressure, or integration overhead {first_cite}.\n"
                f"- **Fact-Check Audit Signal:** {fc_summary}\n"
                f"- **Stress-Test Question:** What happens to cash runway and delivery commitments if the primary quantitative assumption slips by 40% over the next four quarters? {second_cite}"
            )

        if task_hint == "round_2":
            target = context_meta.get("target", "fellow critics")
            return (
                f"### Cross-Examination of {target}\n"
                f"While {target} rightly flags surface-level risks, the critique does not go far enough on structural causality {first_cite}. "
                f"The real vulnerability in **{doc_name}** is not merely optimistic forecasting—it is that the operating model lacks a defensible fallback when external conditions tighten {second_cite}.\n\n"
                f"- **Counter-Point:** Even if the team fixes the headline numbers cited in Round 1, the document still fails to prove repeatable buyer urgency or resilient unit economics {first_cite}.\n"
                f"- **Required Proof Before Approval:** Demand a narrow, falsifiable 90-day pilot with signed customer economics and third-party benchmark citations before committing full capital {second_cite}."
            )

        if task_hint == "round_3_judge":
            weak_quote = sample_quote if len(sample_quote) > 40 else (
                "We will capture rapid market share across multiple enterprise verticals within 12 months with minimal customer acquisition cost."
            )
            scorecard = {
                "feasibility": 6,
                "market_logic": 5,
                "execution_risk": 4,
                "ethics_clarity": 6,
                "overall_verdict": (
                    "Conditional Hold — Promising core problem framing, but unverified market metrics, "
                    "compressed rollout assumptions, and thin operational safeguards require revision before greenlighting."
                ),
                "top_action_items": [
                    "Replace top-down market projections with bottom-up beachhead unit economics backed by signed pilot LOIs.",
                    "Attach primary-source citations and methodology dates to every quantitative claim flagged in the Fact-Check Audit.",
                    "Define a 90-day staged milestone gate with explicit technical, regulatory, and margin exit criteria.",
                    "Narrow initial go-to-market scope to one high-urgency customer segment before multi-vertical expansion.",
                ],
                "weakest_section_quote": weak_quote,
                "rewritten_section": (
                    "Over the next 12 months, we will focus exclusively on a single beachhead segment—mid-sized commercial "
                    "operators facing verifiable peak-cost exposure—targeting 8 paid pilot deployments rather than broad multi-vertical "
                    "expansion. Every ROI claim will be audited against metered 90-day baseline telemetry, with gross-margin floors, "
                    "regulatory interconnection lead times, and customer payback periods modeled conservatively against third-party "
                    "industry benchmarks."
                ),
            }
            return json.dumps(scorecard)

        return f"Editorial analysis completed in Offline Demo Mode for {doc_name} {first_cite}."
