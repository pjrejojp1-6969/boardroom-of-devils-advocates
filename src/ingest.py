from __future__ import annotations

import io
import re
from pathlib import Path
from typing import List, Tuple

from pydantic import BaseModel, Field
from pypdf import PdfReader


class DocumentChunk(BaseModel):
    chunk_id: str
    text: str
    source: str
    page: int = Field(ge=1)
    doc_type: str = "document"  # "document" | "persona"


def _clean_whitespace(text: str) -> str:
    text = text.replace("\x00", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _split_text(text: str, chunk_size: int = 900, chunk_overlap: int = 150) -> List[str]:
    if not text:
        return []
    if len(text) <= chunk_size:
        return [text]

    chunks: List[str] = []
    start = 0
    step = max(1, chunk_size - chunk_overlap)
    while start < len(text):
        end = min(len(text), start + chunk_size)
        slice_text = text[start:end]
        if end < len(text):
            last_break = max(slice_text.rfind("\n"), slice_text.rfind(". "), slice_text.rfind(" "))
            if last_break > int(chunk_size * 0.55):
                end = start + last_break + 1
                slice_text = text[start:end]
        cleaned = slice_text.strip()
        if cleaned:
            chunks.append(cleaned)
        if end >= len(text):
            break
        start = max(start + 1, end - chunk_overlap)
    return chunks


def extract_pdf_chunks(
    pdf_bytes: bytes,
    filename: str,
    chunk_size: int = 900,
    chunk_overlap: int = 150,
) -> Tuple[List[DocumentChunk], str, int]:
    """Extract text from PDF bytes using pypdf and split into page-attributed chunks."""
    reader = PdfReader(io.BytesIO(pdf_bytes))
    chunks: List[DocumentChunk] = []
    full_pages: List[str] = []

    for idx, page in enumerate(reader.pages, start=1):
        raw_text = page.extract_text() or ""
        cleaned = _clean_whitespace(raw_text)
        if not cleaned:
            continue
        full_pages.append(f"[Page {idx}]\n{cleaned}")
        page_chunks = _split_text(cleaned, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
        for c_idx, chunk_text in enumerate(page_chunks):
            chunks.append(
                DocumentChunk(
                    chunk_id=f"{filename}::p{idx}::c{c_idx}",
                    text=chunk_text,
                    source=filename,
                    page=idx,
                    doc_type="document",
                )
            )

    full_text = "\n\n".join(full_pages)
    return chunks, full_text, len(reader.pages)


def parse_persona_markdown(path: Path) -> dict:
    """Parse a starter persona markdown file into the canonical character schema."""
    raw = path.read_text(encoding="utf-8").strip()
    lines = raw.splitlines()
    meta = {
        "name": path.stem.replace("_", " ").title(),
        "slug": path.stem,
        "lens": "Critical Reviewer",
        "style": "Direct and evidence-driven",
    }
    body_start = 0
    for i, line in enumerate(lines):
        stripped = line.strip()
        if not stripped:
            body_start = i + 1
            break
        if ":" in stripped and not stripped.startswith("#"):
            key, val = stripped.split(":", 1)
            key_l = key.strip().lower()
            if key_l in meta:
                meta[key_l] = val.strip()
                body_start = i + 1
            else:
                break
        else:
            break

    body = "\n".join(lines[body_start:]).strip() or raw
    system_instructions = (
        f"Persona: {meta['name']}\n"
        f"Lens: {meta['lens']}\n"
        f"Debate Style: {meta['style']}\n\n"
        f"{body}"
    )
    return {
        "slug": meta["slug"],
        "name": meta["name"],
        "lens": meta["lens"],
        "style": meta["style"],
        "system_instructions": system_instructions,
        "is_favourite": meta["slug"] in {"ruthless_vc", "first_principles_builder", "ethics_risk_critic"},
        "is_custom": False,
    }


def load_starter_personas(personas_dir: str | Path = "data/personas") -> List[dict]:
    """Load all starter persona markdown rubrics from data/personas/."""
    directory = Path(personas_dir)
    if not directory.exists():
        return []
    personas: List[dict] = []
    for md_file in sorted(directory.glob("*.md")):
        personas.append(parse_persona_markdown(md_file))
    return personas


def chunk_persona_rubric(
    persona: dict,
    chunk_size: int = 600,
    chunk_overlap: int = 80,
) -> List[DocumentChunk]:
    """Split a persona's rubric/instructions into retrievable chunks for Dual-RAG."""
    slug = persona["slug"]
    text = _clean_whitespace(persona.get("system_instructions", ""))
    parts = _split_text(text, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    return [
        DocumentChunk(
            chunk_id=f"persona::{slug}::c{idx}",
            text=part,
            source=f"persona:{slug}",
            page=1,
            doc_type="persona",
        )
        for idx, part in enumerate(parts)
    ]
