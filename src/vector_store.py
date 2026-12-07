from __future__ import annotations

import hashlib
import math
import re
from typing import Dict, List

import chromadb
from chromadb.api.types import Documents, EmbeddingFunction, Embeddings

from src.ingest import DocumentChunk, chunk_persona_rubric


class LocalHashEmbeddingFunction(EmbeddingFunction):
    """Deterministic, offline-safe feature-hashing embedding function for ChromaDB."""

    def __init__(self, dim: int = 256) -> None:
        self.dim = dim

    def _embed_one(self, text: str) -> List[float]:
        vec = [0.0] * self.dim
        tokens = re.findall(r"[a-zA-Z0-9_%$]+", text.lower())
        if not tokens:
            return vec
        # Unigrams + bigrams for stronger topical recall
        features = list(tokens) + [f"{tokens[i]}_{tokens[i+1]}" for i in range(len(tokens) - 1)]
        for feat in features:
            digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
            val = int.from_bytes(digest, "little")
            idx = val % self.dim
            sign = 1.0 if (val & 1) == 0 else -1.0
            vec[idx] += sign
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def __call__(self, input: Documents) -> Embeddings:
        return [self._embed_one(doc) for doc in input]


class DualRAGStore:
    """Dual-RAG persistent ChromaDB store indexing uploaded PDFs and persona rubrics."""

    def __init__(self, persist_path: str = "./chroma_data") -> None:
        self.persist_path = persist_path
        self._embedder = LocalHashEmbeddingFunction(dim=256)
        self._client = chromadb.PersistentClient(path=persist_path)
        self._doc_collection = self._client.get_or_create_collection(
            name="pitch_documents",
            embedding_function=self._embedder,
            metadata={"hnsw:space": "cosine"},
        )
        self._persona_collection = self._client.get_or_create_collection(
            name="persona_rubrics",
            embedding_function=self._embedder,
            metadata={"hnsw:space": "cosine"},
        )

    def index_document(self, doc_name: str, chunks: List[DocumentChunk]) -> int:
        if not chunks:
            return 0
        # Remove previous chunks for the same document name so re-uploads stay clean
        existing = self._doc_collection.get(where={"source": doc_name})
        if existing and existing.get("ids"):
            self._doc_collection.delete(ids=existing["ids"])

        ids = [c.chunk_id for c in chunks]
        documents = [c.text for c in chunks]
        metadatas = [
            {
                "source": c.source,
                "page": int(c.page),
                "doc_type": c.doc_type,
                "chunk_id": c.chunk_id,
            }
            for c in chunks
        ]
        self._doc_collection.upsert(ids=ids, documents=documents, metadatas=metadatas)
        return len(chunks)

    def index_personas(self, personas: List[dict]) -> int:
        total = 0
        for persona in personas:
            slug = persona["slug"]
            existing = self._persona_collection.get(where={"slug": slug})
            if existing and existing.get("ids"):
                self._persona_collection.delete(ids=existing["ids"])
            chunks = chunk_persona_rubric(persona)
            if not chunks:
                continue
            self._persona_collection.upsert(
                ids=[c.chunk_id for c in chunks],
                documents=[c.text for c in chunks],
                metadatas=[
                    {
                        "slug": slug,
                        "source": c.source,
                        "page": int(c.page),
                        "doc_type": "persona",
                        "chunk_id": c.chunk_id,
                    }
                    for c in chunks
                ],
            )
            total += len(chunks)
        return total

    def query_document(self, doc_name: str, query_text: str, top_k: int = 4) -> List[dict]:
        existing = self._doc_collection.get(where={"source": doc_name})
        count = len(existing.get("ids", [])) if existing else 0
        if count == 0:
            return []
        n_results = min(top_k, count)
        res = self._doc_collection.query(
            query_texts=[query_text],
            n_results=n_results,
            where={"source": doc_name},
        )
        return self._unpack_query_results(res, kind="document")

    def query_persona_rubric(self, slug: str, query_text: str, top_k: int = 2) -> List[dict]:
        existing = self._persona_collection.get(where={"slug": slug})
        count = len(existing.get("ids", [])) if existing else 0
        if count == 0:
            return []
        n_results = min(top_k, count)
        res = self._persona_collection.query(
            query_texts=[query_text],
            n_results=n_results,
            where={"slug": slug},
        )
        return self._unpack_query_results(res, kind="persona")

    def dual_retrieve(
        self,
        doc_name: str,
        persona_slug: str,
        query_text: str,
        doc_k: int = 4,
        rubric_k: int = 2,
    ) -> Dict[str, List[dict]]:
        return {
            "document_chunks": self.query_document(doc_name=doc_name, query_text=query_text, top_k=doc_k),
            "rubric_chunks": self.query_persona_rubric(slug=persona_slug, query_text=query_text, top_k=rubric_k),
        }

    @staticmethod
    def _unpack_query_results(res: dict, kind: str) -> List[dict]:
        docs = (res.get("documents") or [[]])[0]
        metas = (res.get("metadatas") or [[]])[0]
        dists = (res.get("distances") or [[]])[0]
        items: List[dict] = []
        for text, meta, dist in zip(docs, metas, dists):
            items.append(
                {
                    "text": text,
                    "source": meta.get("source", "unknown"),
                    "page": int(meta.get("page", 1)),
                    "chunk_id": meta.get("chunk_id", ""),
                    "kind": kind,
                    "distance": float(dist) if dist is not None else 0.0,
                }
            )
        return items
