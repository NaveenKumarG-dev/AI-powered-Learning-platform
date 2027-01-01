"""Offline deterministic evaluation harness for RAG retrieval & AI schemas."""

from dataclasses import dataclass
from typing import Any

from .rag import cosine_rank, split_lesson_text


@dataclass
class RetrievalEvalCase:
    query: str
    relevant_chunk_indices: set[int]
    query_vector: list[float]


def evaluate_retrieval(cases: list[RetrievalEvalCase], candidates: list[Any], *, k: int = 3) -> dict[str, float]:
    """Compute Recall@K and Mean Reciprocal Rank (MRR) deterministically."""
    if not cases:
        return {'recall_at_k': 0.0, 'mrr': 0.0, 'num_cases': 0.0}

    recall_sum = 0.0
    mrr_sum = 0.0

    for case in cases:
        ranked = cosine_rank(case.query_vector, candidates, top_k=k)
        retrieved_indices = [r.chunk_index for r in ranked]

        hits = len(set(retrieved_indices) & case.relevant_chunk_indices)
        recall_sum += hits / max(1, len(case.relevant_chunk_indices))

        rr = 0.0
        for rank, idx in enumerate(retrieved_indices, start=1):
            if idx in case.relevant_chunk_indices:
                rr = 1.0 / rank
                break
        mrr_sum += rr

    n = len(cases)
    return {
        'recall_at_k': round(recall_sum / n, 4),
        'mrr': round(mrr_sum / n, 4),
        'num_cases': float(n),
    }


def lexical_grounding_overlap(answer: str, source_texts: list[str]) -> float:
    """Measure fraction of non-trivial answer tokens supported by retrieved sources."""
    import re

    stop = {
        'the', 'and', 'for', 'that', 'with', 'this', 'from', 'are', 'was', 'were',
        'have', 'has', 'had', 'not', 'but', 'you', 'your', 'can', 'will', 'into',
        'about', 'they', 'them', 'their', 'what', 'when', 'where', 'which', 'would',
    }
    def tokens(txt: str) -> set[str]:
        return {t for t in re.findall(r'[a-z0-9_]+', (txt or '').lower()) if len(t) > 2 and t not in stop}

    ans_tokens = tokens(answer)
    if not ans_tokens:
        return 0.0
    src_tokens = set().union(*(tokens(s) for s in source_texts)) if source_texts else set()
    return round(len(ans_tokens & src_tokens) / len(ans_tokens), 4)


def run_builtin_offline_eval() -> dict[str, Any]:
    """Run a self-contained deterministic evaluation using orthogonal synthetic vectors."""
    from types import SimpleNamespace

    sample_doc = (
        '## Linear Regression\n\n'
        'Linear regression models the linear relationship between features X and a continuous target y '
        'by minimizing mean squared error (MSE).\n\n'
        '## Logistic Regression\n\n'
        'Logistic regression applies the sigmoid function to model class probabilities for binary '
        'classification, optimized with cross-entropy loss.\n\n'
        '## Decision Trees\n\n'
        'Decision trees split data recursively using entropy or Gini impurity to maximize information gain.'
    )
    chunks = split_lesson_text(sample_doc, chunk_size=180, chunk_overlap=20)
    # Assign deterministic 3D basis vectors corresponding to topic keywords
    def synth_vec(text: str) -> list[float]:
        low = text.lower()
        return [
            1.0 if ('linear' in low or 'mse' in low) else 0.0,
            1.0 if ('logistic' in low or 'sigmoid' in low) else 0.0,
            1.0 if ('tree' in low or 'gini' in low or 'entropy' in low) else 0.0,
        ]

    candidates = [
        SimpleNamespace(id=i + 1, lesson_id=1, topic_name='ML Basics', chunk_index=i, content=c, embedding=synth_vec(c))
        for i, c in enumerate(chunks)
    ]

    cases = [
        RetrievalEvalCase('How does linear regression minimize MSE?', {0}, [1.0, 0.0, 0.0]),
        RetrievalEvalCase('What function does logistic regression use?', {1}, [0.0, 1.0, 0.0]),
        RetrievalEvalCase('How do decision trees split nodes?', {2}, [0.0, 0.0, 1.0]),
    ]
    metrics = evaluate_retrieval(cases, candidates, k=2)
    grounding = lexical_grounding_overlap(
        'Linear regression models continuous target values by minimizing mean squared error.',
        [chunks[0]],
    )
    return {
        'chunk_count': len(chunks),
        'retrieval': metrics,
        'sample_grounding_overlap': grounding,
    }
