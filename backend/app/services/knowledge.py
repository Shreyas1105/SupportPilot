"""Knowledge retrieval + RAG pipeline factory (wraps the team's rag_pipeline package)."""
from __future__ import annotations

import csv
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, List, Optional

from rag_pipeline.grounding_guardrails import GroundingGuardrail
from rag_pipeline.llm_service import LLMService, get_llm_service
from rag_pipeline.rag_pipeline import SupportPilotRAGPipeline
from rag_pipeline.retriever import (
    BaseKnowledgeRetriever, ChromaKnowledgeRetriever,
)
from rag_pipeline.schemas import RetrievedDocument, TicketInput

from ..config import BACKEND_DIR, settings

KB_CSV = BACKEND_DIR / "data" / "knowledge_base_combined.csv"
CHROMA_THRESHOLD = 0.35   # cosine similarity (MiniLM) - the team's default
TFIDF_THRESHOLD = 0.24    # TF-IDF cosine scores are lower than embedding similarity


_TOKEN_RX = re.compile(r"[a-z0-9]{2,}")


def _stem(token: str) -> str:
    # Light suffix stripping so "drops" / "dropped" / "dropping" all match "drop".
    if len(token) > 4:
        for suffix in ("ing", "ed", "es", "s"):
            if token.endswith(suffix) and len(token) - len(suffix) >= 3:
                return token[: -len(suffix)]
    return token


_GENERIC = frozenset(
    "repeatedly often again keeps keep getting gets got since every sometimes suddenly "
    "recently today yesterday morning need needs want like seems just also still".split()
)


def _analyze(text: str) -> list[str]:
    from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

    return [_stem(t) for t in _TOKEN_RX.findall(text.lower()) if t not in ENGLISH_STOP_WORDS and t not in _GENERIC]


class TfidfKnowledgeRetriever(BaseKnowledgeRetriever):
    """Local cosine-similarity retriever (scikit-learn). Used when the ChromaDB index / embedding
    model is unavailable. Robust to long tickets, unlike the lexical-overlap fallback."""

    def __init__(self, csv_path: Path = KB_CSV, rows: Optional[list[dict[str, str]]] = None):
        from sklearn.feature_extraction.text import TfidfVectorizer

        self.rows: list[dict[str, str]] = list(rows) if rows is not None else []
        if rows is None and csv_path.is_file():
            with csv_path.open(encoding="utf-8-sig", newline="") as f:
                self.rows = [r for r in csv.DictReader(f) if (r.get("content") or "").strip()]
        self.vec = TfidfVectorizer(analyzer=_analyze, sublinear_tf=True)
        self.matrix = self.vec.fit_transform([f"{r['title']} {r['title']} {r['category']} {r['content']}" for r in self.rows]) if self.rows else None

    def search(self, query, top_k=3, category=None, similarity_threshold=0.2):
        if self.matrix is None or not (query or "").strip():
            return []
        sims = (self.matrix @ self.vec.transform([query]).T).toarray().ravel()
        order = sims.argsort()[::-1][:top_k]
        out = []
        for i in order:
            if sims[i] < similarity_threshold:
                continue
            r = self.rows[i]
            # Calibrate raw cosine onto the embedding-similarity scale the guardrail expects:
            # the retrieval threshold maps to the guardrail's 0.5 floor, 0.5 raw cosine maps to 1.0.
            calibrated = min(1.0, 0.5 + (float(sims[i]) - similarity_threshold) * (0.5 / max(0.05, 0.5 - similarity_threshold)))
            out.append(RetrievedDocument(
                doc_id=r["chunk_id"], title=r["title"], content=r["content"], category=r.get("category") or "General IT",
                source=r.get("source") or "Knowledge Base", relevance_score=round(calibrated, 4),
                metadata={"document_id": r.get("document_id", ""), "retrieval_method": "tfidf_cosine", "raw_cosine": round(float(sims[i]), 4)}))
        return out


class StaticRetriever(BaseKnowledgeRetriever):
    """Returns documents an upstream agent already retrieved (avoids a second search)."""

    def __init__(self, docs: List[RetrievedDocument]):
        self.docs = docs

    def search(self, query, top_k=3, category=None, similarity_threshold=0.35):
        return list(self.docs)


class KnowledgeService:
    def __init__(self):
        chroma = ChromaKnowledgeRetriever(persist_directory=settings.chroma_path)
        self.uses_chroma = chroma.collection is not None
        self.retriever: BaseKnowledgeRetriever = chroma if self.uses_chroma else TfidfKnowledgeRetriever()
        self.threshold = CHROMA_THRESHOLD if self.uses_chroma else TFIDF_THRESHOLD
        self.llm: LLMService = get_llm_service()
        self.guardrail = GroundingGuardrail(min_similarity_threshold=self.threshold)
        self._approved: Optional[TfidfKnowledgeRetriever] = None
        self._approved_at = 0.0

    def approved_rows(self) -> list[dict[str, str]]:
        """Articles an admin approved from solved tickets. They live in the database, so they survive restarts and redeploys."""
        from ..db.repo import get_repo

        try:
            rows = get_repo().list("kb_articles", {"status": "published"}, "created_at", True, limit=1000)
        except Exception:
            return []
        return [{"chunk_id": r["article_id"], "document_id": r["article_id"], "title": r["title"], "category": r.get("category") or "General IT",
                 "content": r["content"], "source": f"Approved article{' (from ticket ' + r['source_ticket_id'] + ')' if r.get('source_ticket_id') else ''}"} for r in rows]

    def refresh_approved(self) -> None:
        self._approved_at = 0.0

    def _approved_retriever(self) -> Optional[TfidfKnowledgeRetriever]:
        import time

        if time.time() - self._approved_at > 30:  # re-read at most every 30 s, or at once after a publish
            rows = self.approved_rows()
            self._approved = TfidfKnowledgeRetriever(rows=rows) if rows else None
            self._approved_at = time.time()
        return self._approved

    @property
    def mode(self) -> str:
        return "chromadb" if self.uses_chroma else "tfidf_fallback"

    def search(self, query: str, top_k: Optional[int] = None, category: Optional[str] = None) -> List[RetrievedDocument]:
        k = top_k or settings.top_k
        docs = self.retriever.search(query=query, top_k=k, category=None, similarity_threshold=self.threshold)
        extra = self._approved_retriever()
        if extra:
            docs = sorted(docs + extra.search(query=query, top_k=k, category=None, similarity_threshold=TFIDF_THRESHOLD), key=lambda d: -d.relevance_score)[:k]
        return docs

    def resolve(self, ticket: TicketInput, docs: Optional[List[RetrievedDocument]] = None):
        """Run the team's RAG pipeline. If `docs` is given they are used as the context."""
        retriever = StaticRetriever(docs) if docs is not None else self.retriever
        pipe = SupportPilotRAGPipeline(retriever=retriever, llm_service=self.llm, guardrail=self.guardrail,
                                       top_k=settings.top_k, min_similarity_threshold=self.threshold)
        return pipe.resolve_ticket(ticket)

    def list_articles(self) -> list[dict[str, Any]]:
        path = KB_CSV
        base: list[dict[str, Any]] = []
        if path.is_file():
            with path.open(encoding="utf-8-sig", newline="") as f:
                base = list(csv.DictReader(f))
        return base + self.approved_rows()


@lru_cache(maxsize=1)
def get_knowledge() -> KnowledgeService:
    return KnowledgeService()
