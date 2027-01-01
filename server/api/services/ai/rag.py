"""MySQL-backed hybrid LangChain RAG pipeline with query rewriting, indexing status, and adaptive tutoring.

Phase B enhancements (PQA-08):
- Tracks visible indexing status (`pending | indexing | indexed | stale | failed`) on ``Lesson``
  with SHA-256 content-version invalidation and bounded retry.
- Conversation-aware query rewriting (LangChain Runnable) resolves pronouns/ellipsis in follow-ups
  WITHOUT ever widening SQL-level ``course_id`` authorization boundaries.
- Hybrid retrieval combines Gemini dense cosine similarity with a lightweight lexical overlap
  boost + near-duplicate chunk removal (Jaccard >= 0.85) + current-lesson boost.
- Adaptive dual-mode tutoring (`explain` vs `socratic`) injects authoritative read-only
  ``<learner_mastery>`` separately from untrusted prompt text.
"""

import hashlib
import logging
import re
from dataclasses import dataclass
from typing import Any

import numpy as np
from django.utils import timezone
from langchain_text_splitters import RecursiveCharacterTextSplitter

from .callbacks import persist_token_usage
from .client import enforce_daily_token_quota, get_embeddings, invoke_structured
from .config import get_gemini_config
from .prompts import QUERY_REWRITE_PROMPT, RAG_SOCRATIC_PROMPT, RAG_TUTOR_PROMPT
from .schemas import GroundedAnswerOutput, RewrittenQueryOutput

logger = logging.getLogger(__name__)

CHUNK_SIZE = 700
CHUNK_OVERLAP = 120
DEFAULT_TOP_K = 4
MIN_SIMILARITY = 0.15
# Phase E4 ablation (24-chunk, 5-domain corpus, dev + held-out): pure dense cosine
# outperformed lexical boost (dev R@1 1.0 vs 0.875; held-out R@1 1.0 vs 0.9375).
# Keep lexical_weight configurable for opt-in hybrid experiments.
LEXICAL_BOOST_WEIGHT = 0.0
DEDUP_JACCARD_THRESHOLD = 0.85

_TOKEN_RE = re.compile(r'[a-z0-9_²³]+')


_MATH_SPAN_RE = re.compile(r'(\$\$[\s\S]*?\$\$|\\\[[\s\S]*?\\\]|\\\([\s\S]*?\\\)|\$[^\$\n]+?\$)')


def _repair_math_span(span: str) -> str:
    """Repair JSON-corrupted LaTeX commands strictly INSIDE math delimiters (IND-09)."""
    fixed = span.replace('\x0crac', '\\frac').replace('\x0corall', '\\forall')
    fixed = re.sub(r'\x08(eta|egin|ar|f|old|inom|ig)\b', r'\\b\1', fixed)
    fixed = re.sub(r'\r(ight|ho|angle)\b', r'\\r\1', fixed)
    fixed = re.sub(r'\t(hinspace|imes|heta|ext|au|riangle|o)\b', r'\\t\1', fixed)
    fixed = re.sub(r'\n(mid|eq|ot|abla|eg|u|atural)\b', r'\\n\1', fixed)
    # In conditional probability notation P(A \nmid B), Gemini occasionally emits \nmid instead of \mid.
    fixed = re.sub(r'(P\([^)$\n]{1,40})\\nmid\b', r'\1\\mid', fixed)
    return fixed


def _repair_json_latex_escapes(text: str) -> str:
    """Restore corrupted LaTeX commands strictly inside math spans without corrupting prose."""
    if not text:
        return text
    # Also repair control characters (\x0c, \x08) that never belong in prose, only for known LaTeX cmds.
    fixed = text.replace('\x0crac', '\\frac').replace('\x0corall', '\\forall')
    fixed = re.sub(r'\x08(eta|egin|ar|f|old|inom|ig)\b', r'\\b\1', fixed)
    # Only touch literal \n/\t/\r command prefixes inside explicit math delimiters so prose
    # like "First line\nmidway through" or "\nequality holds" is NEVER corrupted.
    return _MATH_SPAN_RE.sub(lambda m: _repair_math_span(m.group(0)), fixed)
_FOLLOWUP_CUE_RE = re.compile(
    r'\b(it|its|they|them|their|that|this|those|these|both|compare|difference|why|how so|elaborate|another example|explain more)\b',
    re.IGNORECASE,
)


@dataclass
class RetrievedChunk:
    chunk_id: int
    lesson_id: int
    topic_name: str
    content: str
    score: float
    chunk_index: int


def _content_hash(text: str) -> str:
    return hashlib.sha256((text or '').encode('utf-8')).hexdigest()


def _tokenize(text: str) -> set[str]:
    return {t for t in _TOKEN_RE.findall((text or '').lower()) if len(t) >= 2}


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def split_lesson_text(text: str, *, chunk_size: int = CHUNK_SIZE, chunk_overlap: int = CHUNK_OVERLAP) -> list[str]:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=['\n## ', '\n### ', '\n\n', '\n', '. ', ' ', ''],
    )
    return [c.strip() for c in splitter.split_text(text or '') if c.strip()]


def mark_lesson_index_stale(lesson) -> None:
    """Invalidate stale index status whenever lesson content changes or is regenerated."""
    from api.models import DocumentChunk, Lesson

    new_hash = _content_hash((lesson.content or '').strip())
    if lesson.content_version_hash and lesson.content_version_hash != new_hash:
        DocumentChunk.objects.filter(lesson=lesson).exclude(content_hash=new_hash).delete()
    lesson.index_status = Lesson.IndexStatus.STALE
    lesson.content_version_hash = new_hash
    lesson.index_error = ''
    lesson.save(update_fields=['index_status', 'content_version_hash', 'index_error'])


def index_lesson_content(lesson, *, user=None, max_retries: int = 2) -> int:
    """Chunk, hash-deduplicate, embed, persist chunks in MySQL, and record explicit index status."""
    from api.models import DocumentChunk, Lesson

    raw_text = (lesson.content or '').strip()
    if not raw_text:
        return 0

    version_hash = _content_hash(raw_text)
    cfg = get_gemini_config()
    emb_model = cfg.embedding_model
    chunks = split_lesson_text(raw_text)
    if not chunks:
        return 0

    lesson.index_status = Lesson.IndexStatus.INDEXING
    lesson.index_error = ''
    lesson.save(update_fields=['index_status', 'index_error'])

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

    try:
        if to_embed_texts:
            last_exc: Exception | None = None
            vectors = None
            for attempt in range(max(1, max_retries)):
                try:
                    vectors = get_embeddings(model=emb_model).embed_documents(to_embed_texts)
                    break
                except Exception as exc:
                    last_exc = exc
                    logger.warning('Embedding attempt %s/%s failed for lesson=%s (%s)', attempt + 1, max_retries, lesson.id, exc.__class__.__name__)
            if vectors is None:
                raise last_exc or RuntimeError('Embedding call failed')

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
                        'enrollment_id': lesson.enrollment_id or lesson.module.enrollment_id,
                        'is_quarantined': bool(lesson.is_quarantined or lesson.module.is_quarantined),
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

        lesson.index_status = Lesson.IndexStatus.INDEXED
        lesson.indexed_chunk_count = len(chunks)
        lesson.content_version_hash = version_hash
        lesson.index_error = ''
        lesson.last_indexed_at = timezone.now()
        lesson.save(
            update_fields=['index_status', 'indexed_chunk_count', 'content_version_hash', 'index_error', 'last_indexed_at']
        )
        return len(to_embed_texts)
    except Exception as exc:
        lesson.index_status = Lesson.IndexStatus.FAILED
        lesson.index_error = f'{exc.__class__.__name__}: {str(exc)[:400]}'
        lesson.save(update_fields=['index_status', 'index_error'])
        raise


def should_rewrite_query(question: str, chat_history: list[dict[str, str]]) -> bool:
    """Fast deterministic gate so standalone questions skip an extra LLM roundtrip."""
    if not chat_history:
        return False
    q = (question or '').strip()
    if len(q.split()) <= 4:
        return True
    return bool(_FOLLOWUP_CUE_RE.search(q))


def rewrite_query_if_needed(
    *,
    question: str,
    chat_history: list[dict[str, str]],
    course_name: str,
    topic_name: str,
    user=None,
) -> tuple[str, bool]:
    """Conversation-aware query rewriter bounded safely to course context."""
    if not should_rewrite_query(question, chat_history):
        return question, False

    history_text = '\n'.join(
        f"{m.get('role', 'user').upper()}: {m.get('content', '')[:300]}"
        for m in chat_history[-6:]
    )
    try:
        rewritten, _ = invoke_structured(
            QUERY_REWRITE_PROMPT,
            {
                'course_name': course_name[:200],
                'topic_name': topic_name[:200],
                'history': history_text,
                'question': question[:1000],
            },
            RewrittenQueryOutput,
            activity_type='chat',
            user=user,
            temperature=0.0,
            max_output_tokens=200,
            metadata={'step': 'query_rewrite'},
        )
        q_out = rewritten.standalone_query.strip()
        if q_out and rewritten.needs_rewrite:
            return q_out, True
    except Exception as exc:
        logger.warning('Query rewrite skipped (%s); falling back to original query.', exc.__class__.__name__)
    return question, False


def cosine_rank(
    query_vector: list[float],
    candidates: list[Any],
    *,
    query_text: str = '',
    top_k: int = DEFAULT_TOP_K,
    preferred_lesson_id: int | None = None,
    current_lesson_boost: float = 0.0,
    lexical_weight: float = LEXICAL_BOOST_WEIGHT,
    dedup_threshold: float = DEDUP_JACCARD_THRESHOLD,
) -> list[RetrievedChunk]:
    """Hybrid dense cosine + lexical overlap ranking with duplicate suppression.

    Reported ``score`` ALWAYS remains the raw cosine similarity so UI citation badges stay truthful.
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
    q_tokens = _tokenize(query_text) if (query_text and lexical_weight > 0.0) else set()
    cand_tokens = [_tokenize(c.content) for c in valid]

    for i, c in enumerate(valid):
        if preferred_lesson_id is not None and current_lesson_boost > 0.0 and c.lesson_id == preferred_lesson_id:
            rank_scores[i] += current_lesson_boost
        if q_tokens:
            overlap = len(q_tokens & cand_tokens[i]) / len(q_tokens)
            rank_scores[i] += lexical_weight * overlap

    order = np.argsort(-rank_scores)
    ranked: list[RetrievedChunk] = []
    accepted_tokens: list[set[str]] = []

    for i in order:
        raw_score = float(raw_scores[i])
        if raw_score < MIN_SIMILARITY:
            continue
        toks = cand_tokens[int(i)]
        if dedup_threshold < 1.0 and any(_jaccard(toks, prev) >= dedup_threshold for prev in accepted_tokens):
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
        accepted_tokens.append(toks)
        if len(ranked) >= top_k:
            break
    return ranked


def retrieve_relevant_chunks(
    *,
    query: str,
    enrollment,
    lesson=None,
    top_k: int = DEFAULT_TOP_K,
    scope: str = 'course',
    current_lesson_boost: float | None = None,
    lexical_weight: float = LEXICAL_BOOST_WEIGHT,
    dedup_threshold: float = DEDUP_JACCARD_THRESHOLD,
) -> list[RetrievedChunk]:
    """Access-filtered hybrid vector retrieval strictly scoped to ``enrollment.course_id``."""
    from django.conf import settings
    from django.db.models import Q

    from api.models import DocumentChunk, Lesson

    cfg = get_gemini_config()
    if lesson is not None and (lesson.content or '').strip():
        needs_index = (
            lesson.index_status in (Lesson.IndexStatus.PENDING, Lesson.IndexStatus.STALE, Lesson.IndexStatus.FAILED)
            or not DocumentChunk.objects.filter(lesson_id=lesson.id, embedding_model=cfg.embedding_model).exists()
        )
        if needs_index:
            try:
                index_lesson_content(lesson, user=enrollment.user)
            except Exception as exc:
                logger.warning('On-demand RAG indexing failed for lesson=%s (%s)', lesson.id, exc.__class__.__name__)

    # IND-01: Strict SQL isolation — retrieve ONLY this enrollment's private chunks plus
    # explicitly public non-quarantined catalog template chunks (enrollment IS NULL).
    qs = DocumentChunk.objects.filter(
        course_id=enrollment.course_id,
        embedding_model=cfg.embedding_model,
        is_quarantined=False,
    ).filter(
        Q(enrollment_id=enrollment.id) | Q(enrollment__isnull=True),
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
    import time as _time
    _t0 = _time.perf_counter()
    query_vec = get_embeddings(model=cfg.embedding_model).embed_query(query)
    _lat_ms = int((_time.perf_counter() - _t0) * 1000)
    persist_token_usage(
        user=enrollment.user,
        activity_type='embedding',
        provider=cfg.provider,
        model_name=cfg.embedding_model,
        prompt_version=cfg.prompt_version,
        input_tokens=max(1, len(query or '') // 4),
        output_tokens=0,
        latency_ms=_lat_ms,
        is_estimated=True,
        metadata={'step': 'query_embed', 'enrollment_id': enrollment.id},
    )
    return cosine_rank(
        query_vec,
        candidates,
        query_text=query,
        top_k=top_k,
        preferred_lesson_id=lesson.id if (scope == 'course' and lesson is not None) else None,
        current_lesson_boost=boost,
        lexical_weight=lexical_weight,
        dedup_threshold=dedup_threshold,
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
    tutor_mode: str = 'explain',
    difficulty_override: str = 'auto',
    enable_query_rewrite: bool = True,
) -> dict[str, Any]:
    """Execute full adaptive RAG pipeline: quota -> rewrite -> hybrid retrieve -> explain/socratic answer."""
    from api.services.mastery_service import build_learner_mastery_brief

    enforce_daily_token_quota(user)
    course_name = enrollment.course.title
    effective_query = question
    was_rewritten = False
    if enable_query_rewrite:
        effective_query, was_rewritten = rewrite_query_if_needed(
            question=question,
            chat_history=chat_history,
            course_name=course_name,
            topic_name=topic_name or (lesson.title if lesson else ''),
            user=user,
        )

    chunks = retrieve_relevant_chunks(
        query=effective_query,
        enrollment=enrollment,
        lesson=lesson,
        top_k=top_k,
        scope=scope,
    )

    if not chunks:
        return {
            'response': (
                'I could not find indexed lesson material for this course yet. '
                'Please generate lesson notes first (or retry indexing) so I can answer grounded in your course content.'
            ),
            'citations': [],
            'grounded_in_material': False,
            'tutor_mode': tutor_mode,
            'rewritten_query': effective_query if was_rewritten else '',
        }

    mastery_brief = build_learner_mastery_brief(user or enrollment.user, enrollment.course)
    target_diff = difficulty_override if difficulty_override in ('beginner', 'intermediate', 'advanced') else (enrollment.diagnosed_level or 'beginner')
    difficulty_instruction = {
        'beginner': 'Use plain intuitive language, concrete analogies, and define jargon explicitly.',
        'intermediate': 'Balance intuition with clear technical precision and worked steps.',
        'advanced': 'Be concise, mathematically/technically rigorous, and focus on edge cases and tradeoffs.',
    }.get(target_diff, 'Balance clarity with precision.')

    formatted_sources = '\n\n'.join(
        f'[{idx}] (topic: {c.topic_name}, lesson_id: {c.lesson_id}, score: {c.score})\n{c.content}'
        for idx, c in enumerate(chunks, start=1)
    )
    history_text = '\n'.join(
        f"{msg.get('role', 'user').upper()}: {msg.get('content', '')[:800]}"
        for msg in chat_history[-10:]
    ) or '(no prior messages)'

    selected_mode = 'socratic' if tutor_mode == 'socratic' else 'explain'
    prompt_tmpl = RAG_SOCRATIC_PROMPT if selected_mode == 'socratic' else RAG_TUTOR_PROMPT

    result, meta = invoke_structured(
        prompt_tmpl,
        {
            'course_name': course_name,
            'topic_name': topic_name or (lesson.title if lesson else ''),
            'sources': formatted_sources,
            'history': history_text,
            'mastery_brief': mastery_brief['prompt_summary'],
            'difficulty_instruction': difficulty_instruction,
            'question': question[:2000],
        },
        GroundedAnswerOutput,
        activity_type='chat',
        user=user,
        temperature=0.25 if selected_mode == 'socratic' else 0.2,
        max_output_tokens=1500,
        metadata={
            'enrollment_id': enrollment.id,
            'lesson_id': lesson.id if lesson else None,
            'tutor_mode': selected_mode,
            'query_rewritten': was_rewritten,
        },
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
        'response': _repair_json_latex_escapes(result.answer),
        'citations': citations,
        'grounded_in_material': bool(result.grounded_in_material and citations),
        'tutor_mode': selected_mode,
        'difficulty_applied': target_diff,
        'rewritten_query': effective_query if was_rewritten else '',
        'model': meta['model'],
        'prompt_version': meta['prompt_version'],
    }
