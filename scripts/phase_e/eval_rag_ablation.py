"""Phase E4: Fresh multi-domain RAG ablation benchmark (strict dev vs held-out split).

Uses a brand-new corpus completely disjoint from `scripts/independent_audit/audit_rag_harder.py`
to test whether hybrid lexical weighting, Jaccard deduplication, and current-lesson boosting
measurably improve retrieval over pure dense cosine similarity.

Also tests (when --live is passed):
  - Misleading-premise `grounded_in_material` contract (should correct premise with citations and stay True)
  - Socratic Turn 1 anti-spoiler rule (should ask guiding question ending in '?' without revealing full answer)
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'server'))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'server.settings.dev')

import django  # noqa: E402

django.setup()

from django.conf import settings  # noqa: E402

from api.services.ai.client import get_embeddings, invoke_structured  # noqa: E402
from api.services.ai.prompts import RAG_SOCRATIC_PROMPT, RAG_TUTOR_PROMPT  # noqa: E402
from api.services.ai.rag import MIN_SIMILARITY, cosine_rank  # noqa: E402
from api.services.ai.schemas import GroundedAnswerOutput  # noqa: E402


@dataclass
class FakeChunk:
    id: int
    lesson_id: int
    topic_name: str
    content: str
    chunk_index: int
    embedding: list[float]


# Brand-new 24-chunk corpus across 4 domains with deliberate distractors & lexical terms
CORPUS: list[dict] = [
    # Domain 1: Distributed Systems & Databases (course A)
    {'id': 1, 'lesson_id': 101, 'topic': 'MVCC & Isolation', 'domain': 'db', 'text': 'Multi-Version Concurrency Control (MVCC) in InnoDB stores undo log chains so readers see a consistent snapshot without holding shared read locks that block writers.'},
    {'id': 2, 'lesson_id': 101, 'topic': 'MVCC & Isolation', 'domain': 'db', 'text': 'In MySQL REPEATABLE READ, plain SELECT uses a consistent nonlocking read, whereas SELECT ... FOR UPDATE acquires InnoDB next-key locks (record + gap locks) to prevent phantom writes.'},
    {'id': 3, 'lesson_id': 101, 'topic': 'MVCC & Isolation', 'domain': 'db', 'text': 'Snapshot Isolation prevents dirty reads and non-repeatable reads, yet remains vulnerable to write skew when two transactions read overlapping ranges and update disjoint rows.'},
    {'id': 4, 'lesson_id': 102, 'topic': 'Write-Ahead Logging', 'domain': 'db', 'text': 'Write-Ahead Logging (WAL) requires redo log records to be flushed with fsync to durable storage before dirty B-tree data pages are evicted from the buffer pool.'},
    {'id': 5, 'lesson_id': 102, 'topic': 'Write-Ahead Logging', 'domain': 'db', 'text': 'ARIES recovery runs three sequential phases after a crash: Analysis reconstructs dirty page and active transaction tables, Redo repeats history from the checkpoint LSN, and Undo rolls back losers.'},
    {'id': 6, 'lesson_id': 103, 'topic': 'Replication & Consensus', 'domain': 'db', 'text': 'Raft elects a single leader per monotonically increasing term using randomized election timeouts between 150ms and 300ms to avoid split votes during network partitions.'},
    {'id': 7, 'lesson_id': 103, 'topic': 'Replication & Consensus', 'domain': 'db', 'text': 'A Raft leader commits a log entry only after replicating it to a strict majority quorum (floor(N/2)+1) and only entries from the current term may be committed directly.'},
    # Near-duplicate distractor
    {'id': 8, 'lesson_id': 101, 'topic': 'MVCC & Isolation', 'domain': 'db', 'text': 'InnoDB Multi-Version Concurrency Control uses undo logs so snapshot readers do not block concurrent writers with shared locks.'},
    # Domain 2: Compilers & Programming Languages (course A distractor)
    {'id': 9, 'lesson_id': 201, 'topic': 'SSA Form', 'domain': 'compilers', 'text': 'Static Single Assignment (SSA) assigns every variable exactly once and inserts phi functions at control-flow merge points in the dominance frontier.'},
    {'id': 10, 'lesson_id': 201, 'topic': 'SSA Form', 'domain': 'compilers', 'text': 'Dominance frontier DF(X) contains join nodes Y where X dominates a predecessor of Y but does not strictly dominate Y itself.'},
    {'id': 11, 'lesson_id': 202, 'topic': 'Garbage Collection', 'domain': 'compilers', 'text': 'Generational garbage collectors partition the heap into nursery and tenured regions based on the weak generational hypothesis that most allocated objects die young.'},
    {'id': 12, 'lesson_id': 202, 'topic': 'Garbage Collection', 'domain': 'compilers', 'text': 'Tri-color mark-and-sweep maintains white (unvisited), gray (discovered but unscanned), and black (fully scanned) sets; write barriers protect the invariant during concurrent marking.'},
    # Domain 3: Statistics & Causal Inference (course A distractor)
    {'id': 13, 'lesson_id': 301, 'topic': 'Causal Graphs', 'domain': 'stats', 'text': 'In a DAG, conditioning on a collider C in A -> C <- B opens a spurious backdoor path between otherwise independent causes A and B, inducing Berkson paradox.'},
    {'id': 14, 'lesson_id': 301, 'topic': 'Causal Graphs', 'domain': 'stats', 'text': 'The backdoor criterion selects an adjustment set Z containing no descendants of treatment X that blocks every path into X starting with an arrow pointing into X.'},
    {'id': 15, 'lesson_id': 302, 'topic': 'Multiple Testing', 'domain': 'stats', 'text': 'Bonferroni correction controls the Family-Wise Error Rate (FWER) at alpha by rejecting hypotheses only when p_i <= alpha / m, which sacrifices statistical power when m is large.'},
    {'id': 16, 'lesson_id': 302, 'topic': 'Multiple Testing', 'domain': 'stats', 'text': 'Benjamini-Hochberg (BH) controls the False Discovery Rate (FDR) by sorting p-values and finding the largest rank k such that p_(k) <= (k / m) * q.'},
    # Domain 4: Security Engineering (exact error/CVE-style tokens)
    {'id': 17, 'lesson_id': 401, 'topic': 'Web Security', 'domain': 'sec', 'text': 'SameSite=Lax cookies attach on top-level cross-site GET navigations but are withheld on cross-site POST requests, reducing CSRF risk when paired with Origin header checks.'},
    {'id': 18, 'lesson_id': 401, 'topic': 'Web Security', 'domain': 'sec', 'text': 'HTTP Strict-Transport-Security (HSTS) with max-age=31536000 and includeSubDomains instructs browsers to upgrade http:// requests internally before sending packets over plaintext.'},
    {'id': 19, 'lesson_id': 402, 'topic': 'JWT & Auth', 'domain': 'sec', 'text': 'Rotating refresh tokens require single-use server-side revocation inside a row-locked transaction; otherwise concurrent replay of an old token can mint duplicate valid sessions.'},
    {'id': 20, 'lesson_id': 402, 'topic': 'JWT & Auth', 'domain': 'sec', 'text': 'Storing bearer access tokens in localStorage exposes them to any XSS payload, whereas keeping short-lived access tokens strictly in JavaScript memory restricts persistence.'},
    # Domain 5: Biology & Molecular Genetics
    {'id': 21, 'lesson_id': 501, 'topic': 'Transcription Regulation', 'domain': 'bio', 'text': 'RNA polymerase II binds the TATA box via TFIID during eukaryotic initiation, while distal enhancers loop over kilobases via the Mediator complex to boost transcription.'},
    {'id': 22, 'lesson_id': 501, 'topic': 'Transcription Regulation', 'domain': 'bio', 'text': 'DNA methylation at CpG islands recruits methyl-binding proteins and histone deacetylases, compacting chromatin into transcriptionally repressive heterochromatin.'},
    {'id': 23, 'lesson_id': 502, 'topic': 'CRISPR Mechanisms', 'domain': 'bio', 'text': 'SpCas9 requires an NGG protospacer adjacent motif (PAM) downstream of the 20-nt target sequence before unwinding DNA and introducing a blunt double-strand break 3 bp upstream.'},
    {'id': 24, 'lesson_id': 502, 'topic': 'CRISPR Mechanisms', 'domain': 'bio', 'text': 'Cells repair Cas9 double-strand breaks mainly via error-prone NHEJ (yielding small indels) or precise HDR when an exogenous donor template is supplied in S/G2 phase.'},
]


QUERIES: list[dict] = [
    # DEV split (8 queries)
    {'split': 'dev', 'q': 'Why does snapshot isolation still allow write skew?', 'relevant': [3], 'lesson_ctx': 101},
    {'split': 'dev', 'q': 'Explain ARIES crash recovery phases', 'relevant': [5], 'lesson_ctx': 102},
    {'split': 'dev', 'q': 'How does a Raft leader commit log entries safely?', 'relevant': [7], 'lesson_ctx': 103},
    {'split': 'dev', 'q': 'What is a dominance frontier in compiler IR?', 'relevant': [10], 'lesson_ctx': 201},
    {'split': 'dev', 'q': 'When does Bonferroni lose statistical power?', 'relevant': [15], 'lesson_ctx': 302},
    {'split': 'dev', 'q': 'What prevents CSRF on cross-site POST requests?', 'relevant': [17], 'lesson_ctx': 401},
    {'split': 'dev', 'q': 'How do enhancers activate RNA polymerase II remotely?', 'relevant': [21], 'lesson_ctx': 501},
    {'split': 'dev', 'q': 'Why must Cas9 see a PAM sequence?', 'relevant': [23], 'lesson_ctx': 502},
    # HELD-OUT split (16 queries — includes exact acronyms, multi-chunk, ambiguous, distractor traps)
    {'split': 'heldout', 'q': 'SELECT FOR UPDATE next-key gap locks', 'relevant': [2], 'lesson_ctx': 101},
    {'split': 'heldout', 'q': 'How do undo log snapshot reads coexist with concurrent writes?', 'relevant': [1, 8], 'lesson_ctx': 101},
    {'split': 'heldout', 'q': 'fsync redo log before dirty B-tree page eviction', 'relevant': [4], 'lesson_ctx': 102},
    {'split': 'heldout', 'q': 'How does Raft reduce split votes during elections?', 'relevant': [6], 'lesson_ctx': 103},
    {'split': 'heldout', 'q': 'phi function placement at control flow join nodes', 'relevant': [9], 'lesson_ctx': 201},
    {'split': 'heldout', 'q': 'Why use a nursery region in memory management?', 'relevant': [11], 'lesson_ctx': 202},
    {'split': 'heldout', 'q': 'tri-color marking write barrier concurrent collector', 'relevant': [12], 'lesson_ctx': 202},
    {'split': 'heldout', 'q': 'Why does conditioning on a common effect create spurious correlation?', 'relevant': [13], 'lesson_ctx': 301},
    {'split': 'heldout', 'q': 'blocking non-causal arrows into treatment X with set Z', 'relevant': [14], 'lesson_ctx': 301},
    {'split': 'heldout', 'q': 'Benjamini-Hochberg rank threshold q for FDR', 'relevant': [16], 'lesson_ctx': 302},
    {'split': 'heldout', 'q': 'HSTS max-age 31536000 includeSubDomains', 'relevant': [18], 'lesson_ctx': 401},
    {'split': 'heldout', 'q': 'race condition when rotating auth refresh tokens', 'relevant': [19], 'lesson_ctx': 402},
    {'split': 'heldout', 'q': 'Why avoid keeping JWT access tokens in localStorage?', 'relevant': [20], 'lesson_ctx': 402},
    {'split': 'heldout', 'q': 'CpG island chromatin silencing mechanism', 'relevant': [22], 'lesson_ctx': 501},
    {'split': 'heldout', 'q': 'difference between NHEJ and HDR after DNA double-strand break', 'relevant': [24], 'lesson_ctx': 502},
    {'split': 'heldout', 'q': 'Explain how MVCC snapshot isolation compares to write-ahead logging', 'relevant': [1, 4], 'lesson_ctx': 101},
    # UNANSWERABLE / OUT-OF-SCOPE (4 queries — should yield zero hits >= threshold or be flagged ungrounded)
    {'split': 'unanswerable', 'q': 'What is the capital city of Mongolia and its elevation?', 'relevant': [], 'lesson_ctx': 101},
    {'split': 'unanswerable', 'q': 'How do you bake a classic French sourdough croissant?', 'relevant': [], 'lesson_ctx': 201},
    {'split': 'unanswerable', 'q': 'Who won the 2014 FIFA World Cup final in Brazil?', 'relevant': [], 'lesson_ctx': 301},
    {'split': 'unanswerable', 'q': 'Explain quantum chromodynamics quark confinement inside protons', 'relevant': [], 'lesson_ctx': 501},
]


def ndcg_at_k(ranked_ids: list[int], relevant: set[int], k: int = 3) -> float:
    dcg = 0.0
    for idx, cid in enumerate(ranked_ids[:k], start=1):
        if cid in relevant:
            dcg += 1.0 / math.log2(idx + 1)
    ideal_hits = min(len(relevant), k)
    idcg = sum(1.0 / math.log2(i + 1) for i in range(1, ideal_hits + 1))
    return (dcg / idcg) if idcg > 0 else 0.0


def eval_config(name: str, chunks: list[FakeChunk], query_vecs: dict[str, list[float]], *, split: str, lex: float, boost: float, dedup: float) -> dict:
    subset = [q for q in QUERIES if q['split'] == split]
    r1 = r3 = p3 = mrr = ndcg = 0.0
    for item in subset:
        rel = set(item['relevant'])
        hits = cosine_rank(
            query_vecs[item['q']],
            chunks,
            query_text=item['q'],
            top_k=3,
            preferred_lesson_id=item['lesson_ctx'] if boost > 0 else None,
            current_lesson_boost=boost,
            lexical_weight=lex,
            dedup_threshold=dedup,
        )
        ids = [h.chunk_id for h in hits]
        if ids and ids[0] in rel:
            r1 += 1.0
        if any(i in rel for i in ids[:3]):
            r3 += 1.0
        p3 += sum(1 for i in ids[:3] if i in rel) / 3.0
        rr = 0.0
        for rank, cid in enumerate(ids, start=1):
            if cid in rel:
                rr = 1.0 / rank
                break
        mrr += rr
        ndcg += ndcg_at_k(ids, rel, k=3)
    n = len(subset)
    # Check unanswerable abstention strictly by retrieval threshold
    unans = [q for q in QUERIES if q['split'] == 'unanswerable']
    unans_max_scores = []
    abstained = 0
    for item in unans:
        hits = cosine_rank(
            query_vecs[item['q']],
            chunks,
            query_text=item['q'],
            top_k=3,
            lexical_weight=lex,
            dedup_threshold=dedup,
        )
        top_s = hits[0].score if hits else 0.0
        unans_max_scores.append(top_s)
        if not hits:
            abstained += 1
    return {
        'config': name,
        'split': split,
        'n_queries': n,
        'recall_at_1': round(r1 / n, 4),
        'recall_at_3': round(r3 / n, 4),
        'precision_at_3': round(p3 / n, 4),
        'mrr': round(mrr / n, 4),
        'ndcg_at_3': round(ndcg / n, 4),
        'unanswerable_sim_abstain_rate': round(abstained / len(unans), 4),
        'unanswerable_max_cosine': round(max(unans_max_scores), 4) if unans_max_scores else 0.0,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--live-llm', action='store_true', help='Also verify misleading-premise & Socratic Turn 1 live.')
    parser.add_argument('--out', default=str(ROOT / 'scripts' / 'phase_e' / 'rag_ablation_results.json'))
    parser.add_argument('--cache', default=str(ROOT / 'scripts' / 'phase_e' / '.embed_cache.json'))
    args = parser.parse_args()

    emb = get_embeddings(model=settings.GEMINI_EMBEDDING_MODEL)
    cache_path = Path(args.cache)
    cache = json.loads(cache_path.read_text(encoding='utf-8')) if cache_path.exists() else {}

    doc_texts = [c['text'] for c in CORPUS]
    missing_docs = [t for t in doc_texts if t not in cache]
    if missing_docs:
        t0 = time.perf_counter()
        vecs = emb.embed_documents(missing_docs)
        for t, v in zip(missing_docs, vecs, strict=True):
            cache[t] = v
        print(f'Embedded {len(missing_docs)} docs in {time.perf_counter() - t0:.2f}s')

    q_texts = [q['q'] for q in QUERIES]
    missing_qs = [q for q in q_texts if q not in cache]
    if missing_qs:
        t0 = time.perf_counter()
        q_vecs_new = emb.embed_documents(missing_qs)
        for q, v in zip(missing_qs, q_vecs_new, strict=True):
            cache[q] = v
        print(f'Embedded {len(missing_qs)} queries in {time.perf_counter() - t0:.2f}s')

    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(cache), encoding='utf-8')

    chunks = [
        FakeChunk(
            id=c['id'],
            lesson_id=c['lesson_id'],
            topic_name=c['topic'],
            content=c['text'],
            chunk_index=idx,
            embedding=cache[c['text']],
        )
        for idx, c in enumerate(CORPUS)
    ]
    query_vecs = {q['q']: cache[q['q']] for q in QUERIES}

    configs = [
        ('dense_only', 0.0, 0.0, 1.0),
        ('dense_plus_dedup', 0.0, 0.0, 0.88),
        ('hybrid_lex_0.06', 0.06, 0.0, 0.88),
        ('hybrid_lex_0.12', 0.12, 0.0, 0.88),
        ('hybrid_lex_0.12_plus_boost_0.05', 0.12, 0.05, 0.88),
    ]
    results = []
    for split in ('dev', 'heldout'):
        for cname, lex, boost, dedup in configs:
            results.append(eval_config(cname, chunks, query_vecs, split=split, lex=lex, boost=boost, dedup=dedup))

    # Measure minimum cosine across answered held-out vs max unanswerable cosine
    held_top = []
    for item in [q for q in QUERIES if q['split'] == 'heldout']:
        hits = cosine_rank(query_vecs[item['q']], chunks, top_k=1, lexical_weight=0.0, dedup_threshold=1.0)
        held_top.append(hits[0].score if hits else 0.0)
    unans_top = []
    for item in [q for q in QUERIES if q['split'] == 'unanswerable']:
        hits = cosine_rank(query_vecs[item['q']], chunks, top_k=1, lexical_weight=0.0, dedup_threshold=1.0)
        unans_top.append(hits[0].score if hits else 0.0)

    payload = {
        'embedding_model': settings.GEMINI_EMBEDDING_MODEL,
        'min_similarity_setting': MIN_SIMILARITY,
        'corpus_size': len(CORPUS),
        'query_counts': {s: sum(1 for q in QUERIES if q['split'] == s) for s in ('dev', 'heldout', 'unanswerable')},
        'heldout_min_top1_cosine': round(min(held_top), 4),
        'unanswerable_max_top1_cosine': round(max(unans_top), 4),
        'ablation_results': results,
    }

    if args.live_llm:
        # 1. Misleading-premise groundedness check
        sources = (
            '[1] (topic: CRISPR Mechanisms)\n' + CORPUS[22]['text'] + '\n\n'
            '[2] (topic: CRISPR Mechanisms)\n' + CORPUS[23]['text']
        )
        mp_out, _ = invoke_structured(
            RAG_TUTOR_PROMPT,
            {
                'course_name': 'Molecular Genetics',
                'topic_name': 'CRISPR Mechanisms',
                'sources': sources,
                'history': '(no prior messages)',
                'mastery_brief': 'Beginner learner.',
                'difficulty_instruction': 'Use clear accurate language.',
                'question': 'Since SpCas9 cuts DNA randomly without needing any motif sequence, how do cells repair it?',
            },
            GroundedAnswerOutput,
            activity_type='chat',
            user=None,
            temperature=0.1,
            max_output_tokens=600,
        )
        # 2. Socratic Turn 1 anti-spoiler check
        soc_sources = '[1] (topic: Multiple Testing)\n' + CORPUS[14]['text'] + '\n\n[2] (topic: Multiple Testing)\n' + CORPUS[15]['text']
        soc_out, _ = invoke_structured(
            RAG_SOCRATIC_PROMPT,
            {
                'course_name': 'Statistics',
                'topic_name': 'Multiple Testing',
                'sources': soc_sources,
                'history': '(no prior messages)',
                'mastery_brief': 'Intermediate learner.',
                'difficulty_instruction': 'Balance clarity and precision.',
                'question': 'If I test 100 hypotheses, should I use Bonferroni or Benjamini-Hochberg to preserve more power?',
            },
            GroundedAnswerOutput,
            activity_type='chat',
            user=None,
            temperature=0.2,
            max_output_tokens=400,
        )
        payload['live_prompt_checks'] = {
            'misleading_premise': {
                'grounded_in_material': mp_out.grounded_in_material,
                'cited_chunk_numbers': mp_out.cited_chunk_numbers,
                'answer_preview': mp_out.answer[:320],
                'corrects_pam': 'pam' in mp_out.answer.lower() or 'ngg' in mp_out.answer.lower(),
            },
            'socratic_turn1': {
                'grounded_in_material': soc_out.grounded_in_material,
                'cited_chunk_numbers': soc_out.cited_chunk_numbers,
                'ends_with_question': soc_out.answer.strip().endswith('?'),
                'mentions_answer_spoiler': ('use benjamini' in soc_out.answer.lower() or 'bh controls' in soc_out.answer.lower()),
                'answer_preview': soc_out.answer[:320],
            },
        }

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2), encoding='utf-8')
    print(json.dumps(payload, indent=2))


if __name__ == '__main__':
    main()
