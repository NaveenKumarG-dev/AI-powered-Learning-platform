"""Paginated admin analytics view (staff-only, real LangChain callback telemetry)."""

from datetime import datetime, timedelta

from django.db.models import Count, Max, Q, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from api.models import (
    ActivityLog,
    ChatHistory,
    CodingProblem,
    Enrollment,
    MultimediaJob,
    PersonalizedSyllabus,
    TokenUsage,
    User,
)
from api.permissions import IsStaffOnly

# Published list-price reference table (USD per 1M tokens) solely for clearly-labeled estimates.
# NOT billed costs; free-tier requests may incur $0.
_EST_PRICING_PER_1M_USD: dict[str, tuple[float, float]] = {
    'gemini-3.5-flash-lite': (0.10, 0.40),
    'gemini-2.5-flash-lite': (0.10, 0.40),
    'gemini-2.5-flash': (0.30, 2.50),
    'gemini-3.8-flash-tts': (0.50, 10.00),
    'gemini-3.8-flash-lite-tts': (0.25, 5.00),
    'gemini-3.1-flash-tts-preview': (0.50, 10.00),
    'gemini-2.5-flash-preview-tts': (0.50, 10.00),
    'gemini-embedding-001': (0.15, 0.00),
}


def _percentile(sorted_vals: list[int], pct: float) -> int | None:
    if not sorted_vals:
        return None
    idx = min(len(sorted_vals) - 1, max(0, int(round((pct / 100.0) * (len(sorted_vals) - 1)))))
    return int(sorted_vals[idx])


def _estimate_usd(model_name: str, inp: int, out: int) -> float | None:
    rates = _EST_PRICING_PER_1M_USD.get((model_name or '').strip())
    if not rates:
        return None
    return round((inp / 1_000_000.0) * rates[0] + (out / 1_000_000.0) * rates[1], 6)


class AdminStatsView(APIView):
    permission_classes = [IsStaffOnly]

    def get(self, request):
        activity_type = request.query_params.get('activity_type', '').strip()
        user_id_raw = request.query_params.get('user_id', '').strip()
        date_from = request.query_params.get('date_from', '').strip()
        date_to = request.query_params.get('date_to', '').strip()
        try:
            page = max(1, int(request.query_params.get('page', '1') or 1))
            page_size = min(100, max(1, int(request.query_params.get('page_size', '25') or 25)))
        except ValueError:
            return Response({'error': 'page and page_size must be integers.'}, status=400)

        token_qs = TokenUsage.objects.all()
        activity_qs = ActivityLog.objects.all()
        users_qs = User.objects.all().order_by('email')

        if activity_type:
            token_qs = token_qs.filter(activity_type=activity_type)
            activity_qs = activity_qs.filter(activity_type=activity_type)

        if user_id_raw:
            try:
                uid = int(user_id_raw)
                token_qs = token_qs.filter(user_id=uid)
                activity_qs = activity_qs.filter(user_id=uid)
                users_qs = users_qs.filter(id=uid)
            except ValueError:
                return Response({'error': 'Invalid user_id filter.'}, status=400)

        if date_from:
            try:
                dt = datetime.strptime(date_from, '%Y-%m-%d').date()
                token_qs = token_qs.filter(created_at__date__gte=dt)
                activity_qs = activity_qs.filter(created_at__date__gte=dt)
            except ValueError:
                return Response({'error': 'date_from must be YYYY-MM-DD.'}, status=400)

        if date_to:
            try:
                dt = datetime.strptime(date_to, '%Y-%m-%d').date()
                token_qs = token_qs.filter(created_at__date__lte=dt)
                activity_qs = activity_qs.filter(created_at__date__lte=dt)
            except ValueError:
                return Response({'error': 'date_to must be YYYY-MM-DD.'}, status=400)

        totals = token_qs.aggregate(
            total_input=Sum('input_tokens'),
            total_output=Sum('output_tokens'),
            total_records=Count('id'),
        )
        total_input = totals['total_input'] or 0
        total_output = totals['total_output'] or 0

        activity_breakdown = []
        for row in (
            token_qs.values('activity_type')
            .annotate(input_tokens=Sum('input_tokens'), output_tokens=Sum('output_tokens'), count=Count('id'))
            .order_by('-input_tokens')
        ):
            inp = row['input_tokens'] or 0
            out = row['output_tokens'] or 0
            activity_breakdown.append({
                'activity_type': row['activity_type'],
                'input_tokens': inp,
                'output_tokens': out,
                'total_tokens': inp + out,
                'count': row['count'],
            })

        activity_log_breakdown = list(
            activity_qs.values('activity_type').annotate(count=Count('id')).order_by('-count')
        )

        thirty_days_ago = timezone.now() - timedelta(days=30)
        daily_usage = []
        for row in (
            token_qs.filter(created_at__gte=thirty_days_ago)
            .annotate(date=TruncDate('created_at'))
            .values('date')
            .annotate(input_tokens=Sum('input_tokens'), output_tokens=Sum('output_tokens'))
            .order_by('date')
        ):
            inp = row['input_tokens'] or 0
            out = row['output_tokens'] or 0
            daily_usage.append({
                'date': row['date'].isoformat() if row['date'] else None,
                'input_tokens': inp,
                'output_tokens': out,
                'total': inp + out,
            })

        # Paginate users cleanly instead of loading every user ID into RAM
        total_filtered_users = users_qs.count()
        offset = (page - 1) * page_size
        page_users = list(users_qs[offset:offset + page_size])
        page_user_ids = [u.id for u in page_users]

        per_user_map = {
            r['user_id']: r
            for r in token_qs.filter(user_id__in=page_user_ids)
            .values('user_id')
            .annotate(input_tokens=Sum('input_tokens'), output_tokens=Sum('output_tokens'), api_calls=Count('id'))
        }
        enrollment_counts = {
            e['user_id']: e['count']
            for e in Enrollment.objects.filter(user_id__in=page_user_ids)
            .values('user_id')
            .annotate(count=Count('id'))
        }
        last_active_map = {
            a['user_id']: a['last_active']
            for a in ActivityLog.objects.filter(user_id__in=page_user_ids)
            .values('user_id')
            .annotate(last_active=Max('created_at'))
        }

        users_payload = []
        for u in page_users:
            stats = per_user_map.get(u.id, {})
            inp = stats.get('input_tokens') or 0
            out = stats.get('output_tokens') or 0
            last = last_active_map.get(u.id) or u.last_login
            users_payload.append({
                'user_id': u.id,
                'email': u.email,
                'full_name': u.full_name,
                'is_staff': u.is_staff,
                'date_joined': u.date_joined.isoformat() if u.date_joined else None,
                'input_tokens': inp,
                'output_tokens': out,
                'total_tokens': inp + out,
                'api_calls': stats.get('api_calls') or 0,
                'enrollment_count': enrollment_counts.get(u.id, 0),
                'last_active': last.isoformat() if isinstance(last, datetime) else None,
            })

        recent_usage = []
        for row in (
            token_qs.select_related('user')
            .order_by('-created_at')[:50]
            .values(
                'id', 'user_id', 'user__email', 'user__full_name',
                'activity_type', 'provider', 'model_name', 'input_tokens',
                'output_tokens', 'latency_ms', 'retry_count', 'status', 'is_estimated', 'created_at',
            )
        ):
            recent_usage.append({
                **row,
                'total_tokens': (row['input_tokens'] or 0) + (row['output_tokens'] or 0),
                'created_at': row['created_at'].isoformat() if row['created_at'] else None,
            })

        # ── Real Engineering Observability Telemetry (Phase D: PQA-20) ──
        total_calls = totals['total_records'] or 0
        error_calls = token_qs.filter(status=TokenUsage.Status.ERROR).count()
        retried_calls = token_qs.filter(retry_count__gt=0).count()
        estimated_token_calls = token_qs.filter(is_estimated=True).count()
        latencies = sorted(
            int(v) for v in token_qs.exclude(latency_ms__isnull=True).filter(latency_ms__gt=0).values_list('latency_ms', flat=True)[:5000]
        )

        model_breakdown = []
        total_est_usd = 0.0
        has_any_priced = False
        for row in (
            token_qs.values('provider', 'model_name')
            .annotate(
                calls=Count('id'),
                error_calls=Count('id', filter=Q(status=TokenUsage.Status.ERROR)),
                input_tokens=Sum('input_tokens'),
                output_tokens=Sum('output_tokens'),
                estimated_calls=Count('id', filter=Q(is_estimated=True)),
            )
            .order_by('-calls')
        ):
            inp = row['input_tokens'] or 0
            out = row['output_tokens'] or 0
            est_usd = _estimate_usd(row['model_name'], inp, out)
            if est_usd is not None:
                total_est_usd += est_usd
                has_any_priced = True
            model_breakdown.append({
                'provider': row['provider'],
                'model_name': row['model_name'] or '(unset)',
                'calls': row['calls'],
                'error_calls': row['error_calls'],
                'input_tokens': inp,
                'output_tokens': out,
                'estimated_calls': row['estimated_calls'],
                'estimated_cost_usd': est_usd,
            })

        syl_qs = PersonalizedSyllabus.objects.all()
        job_qs = MultimediaJob.objects.all()
        code_qs = CodingProblem.objects.all()
        chat_qs = ChatHistory.objects.filter(role=ChatHistory.Role.ASSISTANT)
        enr_qs = Enrollment.objects.all()
        if user_id_raw:
            uid = int(user_id_raw)
            syl_qs = syl_qs.filter(enrollment__user_id=uid)
            job_qs = job_qs.filter(owner_id=uid)
            code_qs = code_qs.filter(enrollment__user_id=uid)
            chat_qs = chat_qs.filter(enrollment__user_id=uid)
            enr_qs = enr_qs.filter(user_id=uid)
        if date_from:
            dt_from = datetime.strptime(date_from, '%Y-%m-%d').date()
            syl_qs = syl_qs.filter(created_at__date__gte=dt_from)
            job_qs = job_qs.filter(created_at__date__gte=dt_from)
            code_qs = code_qs.filter(created_at__date__gte=dt_from)
            chat_qs = chat_qs.filter(created_at__date__gte=dt_from)
            enr_qs = enr_qs.filter(enrolled_at__date__gte=dt_from)
        if date_to:
            dt_to = datetime.strptime(date_to, '%Y-%m-%d').date()
            syl_qs = syl_qs.filter(created_at__date__lte=dt_to)
            job_qs = job_qs.filter(created_at__date__lte=dt_to)
            code_qs = code_qs.filter(created_at__date__lte=dt_to)
            chat_qs = chat_qs.filter(created_at__date__lte=dt_to)
            enr_qs = enr_qs.filter(enrolled_at__date__lte=dt_to)

        syllabus_reviews = list(
            syl_qs.values('review_status').annotate(count=Count('id')).order_by('-count')
        )
        syllabus_total = sum(r['count'] for r in syllabus_reviews)
        syllabus_rejected = sum(r['count'] for r in syllabus_reviews if r['review_status'] in ('needs_review', 'rejected', 'failed'))

        jobs_breakdown = list(
            job_qs.values('job_type', 'execution_backend', 'status')
            .annotate(count=Count('id'))
            .order_by('job_type', 'execution_backend', 'status')
        )
        jobs_total = sum(j['count'] for j in jobs_breakdown)
        jobs_completed = sum(j['count'] for j in jobs_breakdown if j['status'] == MultimediaJob.Status.COMPLETED)

        coding_breakdown = list(
            code_qs.values('verification_status').annotate(count=Count('id')).order_by('-count')
        )

        assistant_msgs = list(
            chat_qs.values('tutor_mode', 'citations')[:2000]
        )
        rag_total = len(assistant_msgs)
        rag_abstained = sum(1 for m in assistant_msgs if not m.get('citations'))
        rag_avg_citations = round(
            sum(len(m.get('citations') or []) for m in assistant_msgs) / rag_total, 2,
        ) if rag_total else None

        return Response({
            'summary': {
                'total_tokens': total_input + total_output,
                'total_input': total_input,
                'total_output': total_output,
                'total_api_calls': total_calls,
                'total_users': users_qs.count() if user_id_raw else User.objects.count(),
                'total_enrollments': enr_qs.count(),
                'active_today': activity_qs.filter(
                    created_at__date=timezone.now().date()
                ).values('user').distinct().count(),
            },
            'telemetry': {
                'latency_p50_ms': _percentile(latencies, 50),
                'latency_p95_ms': _percentile(latencies, 95),
                'latency_sample_count': len(latencies),
                'error_rate': round(error_calls / total_calls, 4) if total_calls else 0.0,
                'retry_rate': round(retried_calls / total_calls, 4) if total_calls else 0.0,
                'estimated_token_share': round(estimated_token_calls / total_calls, 4) if total_calls else 0.0,
                'estimated_cost_usd': round(total_est_usd, 6) if has_any_priced else None,
                'cost_disclaimer': 'Estimated from reference list rates only; NOT actual billed cloud spend (free-tier calls may bill $0).',
                'model_breakdown': model_breakdown,
                'syllabus_review': {
                    'total': syllabus_total,
                    'needs_review_or_rejected': syllabus_rejected,
                    'rejection_rate': round(syllabus_rejected / syllabus_total, 4) if syllabus_total else 0.0,
                    'breakdown': syllabus_reviews,
                },
                'multimedia_jobs': {
                    'total': jobs_total,
                    'completed': jobs_completed,
                    'success_rate': round(jobs_completed / jobs_total, 4) if jobs_total else None,
                    'breakdown': jobs_breakdown,
                },
                'coding_verification': coding_breakdown,
                'rag': {
                    'assistant_turns_sampled': rag_total,
                    'zero_citation_turns': rag_abstained,
                    'zero_citation_rate': round(rag_abstained / rag_total, 4) if rag_total else None,
                    'avg_citations_per_turn': rag_avg_citations,
                },
            },
            'pagination': {
                'page': page,
                'page_size': page_size,
                'total': total_filtered_users,
            },
            'activity_breakdown': activity_breakdown,
            'activity_log_breakdown': activity_log_breakdown,
            'daily_usage': daily_usage,
            'users': users_payload,
            'recent_usage': recent_usage,
        })
