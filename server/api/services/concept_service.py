"""Normalized Concept Knowledge Graph service (MySQL DAG, alias resolution, duplicate detection)."""

import re
from collections import deque
from difflib import SequenceMatcher
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction

from api.models import (
    Concept,
    ConceptAlias,
    ConceptPrerequisite,
    Course,
    CourseConcept,
    Lesson,
    LessonConcept,
)

_NON_ALNUM = re.compile(r'[^a-z0-9]+')
_STOPWORDS = frozenset({'the', 'a', 'an', 'of', 'for', 'and', 'or', 'in', 'to', 'with', 'basics', 'fundamentals', 'intro', 'introduction'})


def normalize_concept_text(text: str) -> str:
    """Lowercase alphanumeric normalization used for alias lookup and deduplication."""
    return _NON_ALNUM.sub(' ', (text or '').strip().lower()).strip()


def make_concept_slug(title: str, domain: str = '') -> str:
    """Produce a deterministic, stable URL-safe concept slug."""
    base = _NON_ALNUM.sub('-', (title or '').strip().lower()).strip('-')
    if not base:
        base = 'general-concept'
    if domain:
        dom = _NON_ALNUM.sub('-', domain.strip().lower()).strip('-')
        if dom and not base.startswith(dom + '-') and len(dom) + len(base) + 1 <= 115:
            return f'{dom}-{base}'
    return base[:115]


def resolve_or_create_concept(
    title: str,
    *,
    domain: str = 'other',
    description: str = '',
    difficulty: str = 'beginner',
    learning_objective: str = '',
) -> Concept:
    """Resolve existing Concept via canonical slug or ConceptAlias before creating a new row."""
    clean_title = (title or '').strip()[:200]
    if not clean_title:
        raise ValidationError('Concept title cannot be empty.')

    norm = normalize_concept_text(clean_title)
    alias = ConceptAlias.objects.select_related('concept').filter(alias_normalized=norm).first()
    if alias:
        return alias.concept

    # Also match exact normalized slug inside same domain or globally
    dom_slug = make_concept_slug(clean_title, domain)
    bare_slug = make_concept_slug(clean_title, '')
    existing = (
        Concept.objects.filter(slug__in=[dom_slug, bare_slug]).first()
        or Concept.objects.filter(title__iexact=clean_title, domain=domain).first()
    )
    if existing:
        ConceptAlias.objects.get_or_create(alias_normalized=norm, defaults={'concept': existing})
        return existing

    # Mild token-overlap dedup within the SAME domain prevents LLM drift like
    # "OLS Loss Function" vs "Ordinary Least Squares Loss Function" only when very close
    tokens = {t for t in norm.split() if t and t not in _STOPWORDS}
    if tokens:
        for cand in Concept.objects.filter(domain=domain):
            cnorm = normalize_concept_text(cand.title)
            ctokens = {t for t in cnorm.split() if t and t not in _STOPWORDS}
            if ctokens and (
                len(tokens & ctokens) / len(tokens | ctokens) >= 0.85
                or SequenceMatcher(None, norm, cnorm).ratio() >= 0.90
            ):
                ConceptAlias.objects.get_or_create(alias_normalized=norm, defaults={'concept': cand})
                return cand

    diff = difficulty.lower() if difficulty and difficulty.lower() in ('beginner', 'intermediate', 'advanced') else 'beginner'
    with transaction.atomic():
        concept, _ = Concept.objects.get_or_create(
            slug=dom_slug,
            defaults={
                'title': clean_title,
                'description': (description or '').strip()[:1000],
                'domain': (domain or 'other')[:50],
                'difficulty': diff,
                'learning_objective': (learning_objective or '').strip()[:600],
            },
        )
        ConceptAlias.objects.get_or_create(alias_normalized=norm, defaults={'concept': concept})
    return concept


def would_create_cycle(concept_id: int, prerequisite_id: int) -> bool:
    """Return True if adding edge (prerequisite_id -> concept_id) creates a cycle in the DAG.

    Equivalently: check whether ``concept_id`` is already reachable as an ancestor (prerequisite)
    of ``prerequisite_id``.
    """
    if concept_id == prerequisite_id:
        return True
    visited: set[int] = set()
    queue: deque[int] = deque([prerequisite_id])
    while queue:
        curr = queue.popleft()
        if curr == concept_id:
            return True
        if curr in visited:
            continue
        visited.add(curr)
        parents = ConceptPrerequisite.objects.filter(concept_id=curr).values_list('prerequisite_id', flat=True)
        for pid in parents:
            if pid not in visited:
                queue.append(pid)
    return False


def add_prerequisite(concept: Concept, prerequisite: Concept) -> ConceptPrerequisite:
    """Safely add prerequisite edge while enforcing DAG acyclicity."""
    if would_create_cycle(concept.id, prerequisite.id):
        raise ValidationError(
            f'Circular prerequisite rejected: "{prerequisite.slug}" cannot be required by "{concept.slug}".'
        )
    edge, _ = ConceptPrerequisite.objects.get_or_create(concept=concept, prerequisite=prerequisite)
    return edge


def link_course_concepts(course: Course, concept_titles: list[str], *, domain: str | None = None) -> list[Concept]:
    """Attach canonical concepts to a course in order (idempotent)."""
    dom = domain or course.category or 'other'
    linked: list[Concept] = []
    for idx, raw_title in enumerate(concept_titles, start=1):
        title = (raw_title or '').strip()
        if not title:
            continue
        c = resolve_or_create_concept(title, domain=dom, difficulty=course.difficulty_level)
        CourseConcept.objects.update_or_create(
            course=course, concept=c, defaults={'order': idx, 'is_core': True},
        )
        linked.append(c)
    return linked


def link_lesson_concept(lesson: Lesson, topic_title: str | None = None, *, difficulty: str | None = None) -> Concept:
    """Ensure a lesson maps to at least one canonical Concept (also attached to its course)."""
    course = lesson.module.course
    concept = resolve_or_create_concept(
        topic_title or lesson.title,
        domain=course.category or 'other',
        difficulty=difficulty or lesson.module.difficulty_level or course.difficulty_level,
    )
    LessonConcept.objects.get_or_create(lesson=lesson, concept=concept, defaults={'coverage_weight': 1.00})
    if not CourseConcept.objects.filter(course=course, concept=concept).exists():
        next_ord = CourseConcept.objects.filter(course=course).count() + 1
        CourseConcept.objects.create(course=course, concept=concept, order=next_ord, is_core=True)
    return concept


def topological_sort_concepts(concepts: list[Concept]) -> list[Concept]:
    """Order concepts respecting internal ConceptPrerequisite DAG edges (Kahn's algorithm)."""
    if not concepts:
        return []
    by_id = {c.id: c for c in concepts}
    edges = list(
        ConceptPrerequisite.objects.filter(concept_id__in=by_id.keys(), prerequisite_id__in=by_id.keys())
        .values_list('prerequisite_id', 'concept_id')
    )
    indeg: dict[int, int] = {cid: 0 for cid in by_id}
    adj: dict[int, list[int]] = {cid: [] for cid in by_id}
    for pre_id, con_id in edges:
        adj[pre_id].append(con_id)
        indeg[con_id] += 1

    ready = deque([cid for cid, d in indeg.items() if d == 0])
    ordered: list[Concept] = []
    while ready:
        curr = ready.popleft()
        ordered.append(by_id[curr])
        for nxt in adj[curr]:
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                ready.append(nxt)
    # Append any remainder gracefully (should not occur because writes forbid cycles)
    seen = {c.id for c in ordered}
    ordered.extend([c for c in concepts if c.id not in seen])
    return ordered


def get_course_concept_graph(course: Course, user=None) -> dict[str, Any]:
    """Return normalized concept DAG + optional authoritative learner mastery overlay."""
    from api.models import LearnerConceptMastery

    ccs = list(
        CourseConcept.objects.filter(course=course).select_related('concept').order_by('order', 'id')
    )
    concepts = [cc.concept for cc in ccs]
    cids = [c.id for c in concepts]
    prereq_edges = list(
        ConceptPrerequisite.objects.filter(concept_id__in=cids, prerequisite_id__in=cids)
        .values_list('prerequisite_id', 'concept_id')
    )
    prereqs_by_concept: dict[int, list[int]] = {}
    for pre_id, con_id in prereq_edges:
        prereqs_by_concept.setdefault(con_id, []).append(pre_id)

    lesson_map: dict[int, int] = {}
    for lc in LessonConcept.objects.filter(concept_id__in=cids, lesson__module__course=course).select_related('lesson'):
        lesson_map.setdefault(lc.concept_id, lc.lesson_id)

    mastery_map: dict[int, LearnerConceptMastery] = {}
    if user is not None and user.is_authenticated:
        mastery_map = {
            m.concept_id: m
            for m in LearnerConceptMastery.objects.filter(user=user, concept_id__in=cids)
        }

    nodes = []
    for c in topological_sort_concepts(concepts):
        m = mastery_map.get(c.id)
        nodes.append({
            'id': c.id,
            'slug': c.slug,
            'title': c.title,
            'description': c.description,
            'domain': c.domain,
            'difficulty': c.difficulty,
            'learning_objective': c.learning_objective,
            'lesson_id': lesson_map.get(c.id),
            'prerequisite_ids': prereqs_by_concept.get(c.id, []),
            'mastery': {
                'state': m.state if m else 'not_assessed',
                'mastery_score': float(m.mastery_score) if m else 0.0,
                'confidence': float(m.confidence) if m else 0.0,
                'evidence_count': m.evidence_count if m else 0,
                'contradiction_flag': m.contradiction_flag if m else False,
                'next_review_at': m.next_review_at.isoformat() if (m and m.next_review_at) else None,
                'explanation_summary': m.explanation_summary if m else 'Not assessed yet.',
            },
        })

    return {
        'course_id': course.id,
        'course_title': course.title,
        'nodes': nodes,
        'edges': [{'from_id': pre_id, 'to_id': con_id} for pre_id, con_id in prereq_edges],
    }


def detect_duplicate_courses(title: str, *, category: str = '', threshold: float = 0.78) -> list[Course]:
    """Lightweight deterministic duplicate-course check (normalized Jaccard + SequenceMatcher)."""
    norm = normalize_concept_text(title)
    tokens = {t for t in norm.split() if t and t not in _STOPWORDS}
    if not norm:
        return []
    qs = Course.objects.all()
    if category:
        # Check same category first (plus all titles if short catalog)
        qs = qs.filter(category=category) | qs.filter(title__iexact=title.strip())
    matches: list[Course] = []
    for c in qs.distinct()[:200]:
        cnorm = normalize_concept_text(c.title or c.name)
        ctokens = {t for t in cnorm.split() if t and t not in _STOPWORDS}
        ratio = SequenceMatcher(None, norm, cnorm).ratio()
        jacc = (len(tokens & ctokens) / len(tokens | ctokens)) if (tokens and ctokens) else 0.0
        if ratio >= threshold or jacc >= threshold:
            matches.append(c)
    return matches[:5]
