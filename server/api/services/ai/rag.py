"""Genuine MySQL-backed LangChain RAG pipeline with access-filtered retrieval & citations.

Design decision:
- Primary vector persistence lives in MySQL ``DocumentChunk`` rows (JSON float vectors
  produced by ``GoogleGenerativeAIEmbeddings`` / ``gemini-embedding-001``).
- Chunking uses ``RecursiveCharacterTextSplitter`` from ``langchain_text_splitters``.
- Retrieval enforces SQL-level access filtering (``course_id`` restricted to courses
  the user is actively enrolled in) BEFORE vectorized numpy cosine-similarity ranking.
- Incremental indexing hashes each chunk with SHA-256 so unchanged content is never
  re-embedded, keeping Gemini API cost low.
"""

import hashlib
import logging
from dataclasses import dataclass
from typing import Any

import numpy as np
from langchain_text_splitters import RecursiveCharacterTextSplitter

from .callbacks import persist_token_usage
from .client import enforce_daily_token_quota, get_embeddings, invoke_structured
from .config import get_gemini_config
from .prompts import RAG_TUTOR_PROMPT
from .schemas import GroundedAnswerOutput

logger = logging.getLogger(__name__)

CHUNK_SIZE = 700
CHUNK_OVERLAP = 120
DEFAULT_TOP_K = 4
MIN_SIMILARITY = 0.15


@dataclass
class RetrievedChunk:
    chunk_id: int
    lesson_id: int
    topic_name: str
    content: str
    score: float
    chunk_index: int


def _content_hash(text: str) -> str:
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def split_lesson_text(text: str, *, chunk_size: int = CHUNK_SIZE, chunk_overlap: int = CHUNK_OVERLAP) -> list[str]:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=['\n## ', '\n### ', '\n\n', '\n', '. ', ' ', ''],
    )
    return [c.strip() for c in splitter.split_text(text or '') if c.strip()]


def index_lesson_content(lesson, *, user=None) -> int:
    """Chunk, hash-deduplicate, embed, and persist authoritative lesson content in MySQL."""
    from api.models import DocumentChunk

    raw_text = (lesson.content or '').strip()
    if not raw_text:
        return 0

    cfg = get_gemini_config()
    emb_model = cfg.embedding_model
    chunks = split_lesson_text(raw_text)
    if not chunks:
        return 0

    existing = {
        c.chunk_index: c
        for c in DocumentChunk.objects.filter(lesson=lesson, embedding_model=emb_model)
    }

    to_embed_indices: list[int] = []
    to_embed_texts: list[str] = []
    hashes: list[str] = []

    for idx, text in enumerate(chunks):
        h = _content_hash(text)
        hashes.append(h)
        prev = existing.get(idx)
        if prev is None or prev.content_hash != h or not prev.embedding:
            to_embed_indices.append(idx)
            to_embed_texts.append(text)

    if to_embed_texts:
        embeddings_client = get_embeddings(model=emb_model)
        vectors = embeddings_client.embed_documents(to_embed_texts)
        est_tokens = max(1, sum(len(t) for t in to_embed_texts) // 4)
        persist_token_usage(
            user=user,
            activity_type='embedding',
            provider=cfg.provider,
            model_name=emb_model,
            prompt_version=cfg.prompt_version,
            input_tokens=est_tokens,
            output_tokens=0,
            latency_ms=0,
            is_estimated=True,
            metadata={'lesson_id': lesson.id, 'chunks_embedded': len(to_embed_texts)},
        )

        for idx, vector in zip(to_embed_indices, vectors, strict=True):
            DocumentChunk.objects.update_or_create(
                lesson=lesson,
                chunk_index=idx,
                embedding_model=emb_model,
                defaults={
                    'course_id': lesson.module.course_id,
                    'module_id': lesson.module_id,
                    'topic_name': lesson.title,
                    'content': chunks[idx],
                    'content_hash': hashes[idx],
                    'embedding': [float(x) for x in vector],
                    'metadata': {
                        'module_title': lesson.module.title,
                        'course_title': lesson.module.course.title,
                    },
                },
            )

    # Remove stale trailing chunks if lesson content shrank
    DocumentChunk.objects.filter(
        lesson=lesson,
        embedding_model=emb_model,
        chunk_index__gte=len(chunks),
    ).delete()

    return len(to_embed_texts)


def cosine_rank(
    query_vector: list[float],
    candidates: list[Any],
    *,
    top_k: int = DEFAULT_TOP_K,
    preferred_lesson_id: int | None = None,
    current_lesson_boost: float = 0.0,
) -> list[RetrievedChunk]:
    """Vectorized cosine similarity ranking with optional current-lesson relevance boost.

    The boost affects ranking order only; reported ``score`` remains the raw cosine similarity
    so UI citation badges remain truthful and comparable.
    """
    if not candidates or not query_vector:
        return []

    q = np.asarray(query_vector, dtype=np.float32)
    q_norm = np.linalg.norm(q)
    if q_norm == 0.0:
        return []

    valid = [c for c in candidates if isinstance(c.embedding, list) and len(c.embedding) == len(query_vector)]
    if not valid:
        return []

    mat = np.asarray([c.embedding for c in valid], dtype=np.float32)
    norms = np.linalg.norm(mat, axis=1)
    denom = np.where(norms == 0.0, 1e-12, norms * q_norm)
    raw_scores = (mat @ q) / denom

    rank_scores = raw_scores.copy()
    if preferred_lesson_id is not None and current_lesson_boost > 0.0:
        for i, c in enumerate(valid):
            if c.lesson_id == preferred_lesson_id:
                rank_scores[i] += current_lesson_boost

    order = np.argsort(-rank_scores)[:top_k]
    ranked: list[RetrievedChunk] = []
    for i in order:
        raw_score = float(raw_scores[i])
        if raw_score < MIN_SIMILARITY:
            continue
        c = valid[int(i)]
        ranked.append(
            RetrievedChunk(
                chunk_id=c.id,
                lesson_id=c.lesson_id,
                topic_name=c.topic_name,
                content=c.content,
                score=round(raw_score, 4),
                chunk_index=c.chunk_index,
            )
        )
    return ranked


def retrieve_relevant_chunks(
    *,
    query: str,
    enrollment,
    lesson=None,
    top_k: int = DEFAULT_TOP_K,
    scope: str = 'course',
    current_lesson_boost: float | None = None,
) -> list[RetrievedChunk]:
    """Access-filtered vector retrieval strictly scoped to the learner's enrolled course.

    Phase A (PQA-08): Defaults to ``scope='course'`` with a modest current-lesson relevance
    boost so cross-lesson synthesis queries succeed without leaking unrelated courses.
    """
    from django.conf import settings

    from api.models import DocumentChunk

    cfg = get_gemini_config()
    if lesson is not None and (lesson.content or '').strip():
        # Ensure current lesson is indexed even during course-wide retrieval.
        has_lesson_chunks = DocumentChunk.objects.filter(
            lesson_id=lesson.id, embedding_model=cfg.embedding_model,
        ).exists()
        if not has_lesson_chunks:
            index_lesson_content(lesson, user=enrollment.user)

    qs = DocumentChunk.objects.filter(
        course_id=enrollment.course_id,
        embedding_model=cfg.embedding_model,
    )
    if scope == 'lesson' and lesson is not None:
        qs = qs.filter(lesson_id=lesson.id)

    candidates = list(qs)
    if not candidates:
        return []

    boost = (
        float(getattr(settings, 'RAG_CURRENT_LESSON_BOOST', 0.05))
        if current_lesson_boost is None
        else float(current_lesson_boost)
    )
    query_vec = get_embeddings(model=cfg.embedding_model).embed_query(query)
    return cosine_rank(
        query_vec,
        candidates,
        top_k=top_k,
        preferred_lesson_id=lesson.id if (scope == 'course' and lesson is not None) else None,
        current_lesson_boost=boost,
    )


def answer_with_rag(
    *,
    question: str,
    enrollment,
    lesson,
    topic_name: str,
    chat_history: list[dict[str, str]],
    user=None,
    top_k: int = DEFAULT_TOP_K,
    scope: str = 'course',
) -> dict[str, Any]:
    """Execute full RAG pipeline: quota check -> course-wide boosted retrieve -> grounded answer."""
    enforce_daily_token_quota(user)
    chunks = retrieve_relevant_chunks(
        query=question,
        enrollment=enrollment,
        lesson=lesson,
        top_k=top_k,
        scope=scope,
    )

    if not chunks:
        return {
            'response': (
                'I could not find indexed lesson material for this topic yet. '
                'Please generate lesson notes first so I can answer grounded in your course content.'
            ),
            'citations': [],
            'grounded_in_material': False,
        }

    formatted_sources = '\n\n'.join(
        f'[{idx}] (topic: {c.topic_name}, lesson_id: {c.lesson_id}, score: {c.score})\n{c.content}'
        for idx, c in enumerate(chunks, start=1)
    )
    history_text = '\n'.join(
        f"{msg.get('role', 'user').upper()}: {msg.get('content', '')[:800]}"
        for msg in chat_history[-10:]
    ) or '(no prior messages)'

    result, meta = invoke_structured(
        RAG_TUTOR_PROMPT,
        {
            'course_name': enrollment.course.title,
            'topic_name': topic_name or (lesson.title if lesson else ''),
            'sources': formatted_sources,
            'history': history_text,
            'question': question[:2000],
        },
        GroundedAnswerOutput,
        activity_type='chat',
        user=user,
        temperature=0.2,
        max_output_tokens=1500,
        metadata={'enrollment_id': enrollment.id, 'lesson_id': lesson.id if lesson else None},
    )

    citations = []
    for num in result.cited_chunk_numbers:
        if 1 <= num <= len(chunks):
            c = chunks[num - 1]
            citations.append({
                'chunk_id': c.chunk_id,
                'lesson_id': c.lesson_id,
                'topic_name': c.topic_name,
                'chunk_index': c.chunk_index,
                'score': c.score,
                'snippet': c.content[:220],
            })

    return {
        'response': result.answer,
        'citations': citations,
        'grounded_in_material': bool(result.grounded_in_material and citations),
        'model': meta['model'],
        'prompt_version': meta['prompt_version'],
    }
