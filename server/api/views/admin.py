"""Paginated admin analytics view (staff-only, real LangChain callback telemetry)."""

from datetime import datetime, timedelta

from django.db.models import Count, Max, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from api.models import ActivityLog, Enrollment, TokenUsage, User
from api.permissions import IsStaffOnly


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
                'output_tokens', 'latency_ms', 'status', 'is_estimated', 'created_at',
            )
        ):
            recent_usage.append({
                **row,
                'total_tokens': (row['input_tokens'] or 0) + (row['output_tokens'] or 0),
                'created_at': row['created_at'].isoformat() if row['created_at'] else None,
            })

        return Response({
            'summary': {
                'total_tokens': total_input + total_output,
                'total_input': total_input,
                'total_output': total_output,
                'total_api_calls': totals['total_records'] or 0,
                'total_users': User.objects.count(),
                'total_enrollments': Enrollment.objects.count(),
                'active_today': ActivityLog.objects.filter(
                    created_at__date=timezone.now().date()
                ).values('user').distinct().count(),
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
