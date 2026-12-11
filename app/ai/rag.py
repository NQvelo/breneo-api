"""Retrieval-Augmented Generation (RAG) layer for Breneo Knowledge Base."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.models import KnowledgeDocument

_GREETING_ONLY_RE = re.compile(
    r"^\s*(hi|hello|hey|thanks|thank you|ok|okay|გამარჯობა|სალამი|მადლობა|კარგი|გასაგებია)[!.,?\s]*$",
    re.I,
)

_TOKEN_RE = re.compile(r"[\w\u10A0-\u10FF]{2,}", re.U)

_STOPWORDS = {
    "the", "and", "for", "with", "what", "how", "why", "who", "where", "when",
    "which", "can", "could", "would", "should", "about", "from", "into", "this",
    "that", "are", "you", "your", "have", "has", "will", "not",
    "და", "არის", "რომ", "თუ", "რა", "როგორ", "რომელი", "სად", "როდის",
    "შესახებ", "ჩემი", "შენი", "მე", "ეს", "ის", "ან", "ვერ", "არ", "კი",
}

_CATEGORY_HINTS: dict[str, tuple[str, ...]] = {
    KnowledgeDocument.CATEGORY_SALARIES: ("salary", "salaries", "pay", "compensation", "income", "ხელფას", "ანაზღაურ", "შემოსავ"),
    KnowledgeDocument.CATEGORY_EMPLOYMENT_STATS: ("statistic", "statistics", "rate", "unemployment", "employment", "percent", "სტატისტიკ", "დასაქმებ", "უმუშევრ", "პროცენტ"),
    KnowledgeDocument.CATEGORY_LABOR_MARKET: ("market", "demand", "trend", "growth", "emerging", "ბაზარ", "მოთხოვნ", "ტენდენცი", "ზრდა"),
    KnowledgeDocument.CATEGORY_EDUCATION: ("university", "degree", "bachelor", "master", "academic", "admission", "უნივერსიტეტ", "ბაკალავრ", "მაგისტრ", "განათლებ", "სასწავლებ"),
    KnowledgeDocument.CATEGORY_COURSES: ("course", "courses", "certification", "certificate", "bootcamp", "training", "კურს", "სერტიფიკატ", "ტრენინგ"),
    KnowledgeDocument.CATEGORY_SKILLS: ("skill", "skills", "competency", "competencies", "soft skill", "უნარ", "კომპეტენც"),
    KnowledgeDocument.CATEGORY_OCCUPATIONS: ("occupation", "role", "responsibilities", "job description", "პროფესი", "პოზიცი", "მოვალეობ"),
    KnowledgeDocument.CATEGORY_CAREER_PATHWAYS: ("pathway", "roadmap", "transition", "career change", "კარიერული", "გზა", "გადასვლ", "შეცვლ"),
    KnowledgeDocument.CATEGORY_INDUSTRIES: ("industry", "sector", "tech", "fintech", "healthcare", "ინდუსტრი", "სექტორ"),
    KnowledgeDocument.CATEGORY_CAREER_RESOURCES: ("cv", "resume", "interview", "portfolio", "application", "რეზიუმე", "სივი", "გასაუბრებ"),
}


@dataclass
class RetrievalResult:
    """Retrieved knowledge context and structured source citations."""

    context_text: str = ""
    sources: list[dict] = field(default_factory=list)
    used_rag: bool = False


def should_retrieve(query: str) -> bool:
    """Skip RAG for trivial greetings/acknowledgments."""
    cleaned = (query or "").strip()
    if len(cleaned) < 4:
        return False
    if _GREETING_ONLY_RE.match(cleaned):
        return False
    return True


def _tokenize(text: str) -> list[str]:
    tokens = [t.lower() for t in _TOKEN_RE.findall(text or "")]
    return [t for t in tokens if t not in _STOPWORDS]


def _detect_hint_categories(query_lower: str) -> set[str]:
    matched = set()
    for category, stems in _CATEGORY_HINTS.items():
        if any(stem in query_lower for stem in stems):
            matched.add(category)
    return matched


class KnowledgeRetriever:
    """Retrieves relevant verified KnowledgeDocument entries for RAG."""

    MIN_SCORE = 1.5

    def retrieve(
        self,
        query: str,
        *,
        language: str = "ka",
        top_k: int = 4,
    ) -> RetrievalResult:
        if not should_retrieve(query):
            return RetrievalResult()

        tokens = _tokenize(query)
        if not tokens:
            return RetrievalResult()

        query_lower = query.lower()
        hint_categories = _detect_hint_categories(query_lower)

        docs = KnowledgeDocument.objects.filter(is_active=True)
        if not docs.exists():
            return RetrievalResult()

        scored: list[tuple[float, KnowledgeDocument]] = []
        for doc in docs.iterator():
            score = self._score_document(doc, tokens, hint_categories, language)
            if score >= self.MIN_SCORE:
                scored.append((score, doc))

        if not scored:
            return RetrievalResult()

        scored.sort(key=lambda item: (item[0], item[1].is_verified), reverse=True)
        top_docs = [doc for _, doc in scored[:top_k]]

        blocks = []
        sources = []
        for idx, doc in enumerate(top_docs, start=1):
            source_label = doc.source_name or "Breneo Knowledge Base"
            period_label = doc.reference_period or "Date not specified"
            verified_label = "Verified" if doc.is_verified else "General Reference"
            blocks.append(
                f"[KB-{idx}] Title: {doc.title}\n"
                f"Category: {doc.get_category_display()} | Region: {doc.region or 'Global'} | "
                f"Period: {period_label} | Source: {source_label} ({verified_label})\n"
                f"Content: {doc.content.strip()}"
            )
            sources.append(
                {
                    "type": "knowledge_base",
                    "id": str(doc.id),
                    "title": doc.title,
                    "category": doc.category,
                    "source_name": source_label,
                    "source_url": doc.source_url,
                    "region": doc.region,
                    "reference_period": doc.reference_period,
                    "is_verified": doc.is_verified,
                }
            )

        return RetrievalResult(
            context_text="\n\n".join(blocks),
            sources=sources,
            used_rag=True,
        )

    @staticmethod
    def _score_document(
        doc: KnowledgeDocument,
        tokens: list[str],
        hint_categories: set[str],
        language: str,
    ) -> float:
        title_lower = (doc.title or "").lower()
        content_lower = (doc.content or "").lower()
        tags_lower = [str(t).lower() for t in (doc.tags or [])]

        score = 0.0
        for tok in tokens:
            if any(tok in tag or tag in tok for tag in tags_lower):
                score += 3.0
            if tok in title_lower:
                score += 2.5
            if tok in content_lower:
                score += 1.0

        if score == 0.0:
            return 0.0

        if doc.category in hint_categories:
            score += 2.0
        if doc.is_verified:
            score += 1.0
        if doc.language in (language, KnowledgeDocument.LANG_BOTH):
            score += 0.5
        return score
