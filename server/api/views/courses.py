"""Catalog ViewSets (RBAC + N+1 annotations) and Celery-backed Course Planning views."""

from django.conf import settings
from django.db.models import Count, Q
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from api.models import Course, CoursePlanningTask, Enrollment, Lesson, Module, Resource
from api.permissions import IsAdminOrCourseOwner, IsAdminOrPublicReadCatalog
from api.serializers import (
    CourseDetailSerializer,
    CourseListSerializer,
    CoursePlanningTaskCreateSerializer,
    CoursePlanningTaskSerializer,
    LessonSerializer,
    ModuleSerializer,
    ResourceSerializer,
)
from api.services.ai.rag import index_lesson_content
from api.services.concept_service import detect_duplicate_courses, get_course_concept_graph
from api.services.media_jobs import is_redis_broker_reachable
from api.tasks import plan_course_task
from api.throttles import AIGenerationRateThrottle

from .helpers import user_has_lesson_access


def _is_staff(user) -> bool:
    return bool(user and user.is_authenticated and (user.is_staff or user.is_superuser))


def _visible_modules_q(user) -> Q:
    if _is_staff(user):
        return Q()
    return Q(is_quarantined=False) & (
        Q(enrollment__user=user)
        | (Q(enrollment__isnull=True, is_generated=False))
        | (Q(enrollment__isnull=True, course__created_by=user))
    )


def _visible_lessons_q(user) -> Q:
    if _is_staff(user):
        return Q()
    return Q(is_quarantined=False, module__is_quarantined=False) & (
        Q(enrollment__user=user)
        | Q(module__enrollment__user=user)
        | Q(enrollment__isnull=True, module__enrollment__isnull=True, module__is_generated=False)
        | Q(enrollment__isnull=True, module__enrollment__isnull=True, module__course__created_by=user)
    )


def _visible_resources_q(user) -> Q:
    if _is_staff(user):
        return Q()
    return Q(is_quarantined=False) & (
        Q(owner=user)
        | Q(enrollment__user=user)
        | Q(lesson__enrollment__user=user)
        | Q(lesson__module__enrollment__user=user)
        | Q(
            owner__isnull=True,
            enrollment__isnull=True,
            is_generated=False,
            lesson__is_quarantined=False,
            lesson__enrollment__isnull=True,
            lesson__module__enrollment__isnull=True,
            lesson__module__is_generated=False,
        )
    )


class CourseViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAdminOrPublicReadCatalog]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['title', 'name', 'description', 'category']
    filterset_fields = ['category', 'difficulty_level', 'is_popular', 'is_sub_topic', 'created_by']
    ordering_fields = ['created_at', 'title', 'category']

    def get_queryset(self):
        return (
            Course.objects.select_related('created_by')
            .annotate(
                modules_count=Count(
                    'modules',
                    filter=Q(modules__enrollment__isnull=True, modules__is_quarantined=False),
                    distinct=True,
                ),
                enrolled_count=Count('enrollments', distinct=True),
            )
            .order_by('-created_at')
        )

    def get_serializer_class(self):
        if self.action == 'list':
            return CourseListSerializer
        return CourseDetailSerializer

    def create(self, request, *args, **kwargs):
        title = str(request.data.get('title') or request.data.get('name') or '').strip()
        category = str(request.data.get('category') or '').strip()
        allow_dup = bool(request.data.get('allow_duplicate', False))
        if title and not allow_dup:
            dups = detect_duplicate_courses(title, category=category)
            if dups:
                return Response(
                    {
                        'error': 'A similar course already exists in the catalog.',
                        'duplicates': CourseListSerializer(dups, many=True).data,
                    },
                    status=status.HTTP_409_CONFLICT,
                )
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user, is_popular=False)

    @action(detail=True, methods=['get'], permission_classes=[permissions.IsAuthenticated])
    def concept_graph(self, request, pk=None):
        """Return normalized concept DAG + authoritative learner mastery overlay (PQA-16, PQA-18)."""
        course = self.get_object()
        return Response(get_course_concept_graph(course, user=request.user))

    @action(detail=False, methods=['get'])
    def popular(self, request):
        qs = self.get_queryset().filter(is_popular=True)
        return Response(CourseListSerializer(qs, many=True).data)

    @action(detail=False, methods=['get'], permission_classes=[permissions.IsAuthenticated])
    def my_created(self, request):
        qs = self.get_queryset().filter(created_by=request.user)
        return Response(CourseListSerializer(qs, many=True).data)

    @action(detail=False, methods=['get'])
    def learnable_topics(self, request):
        qs = self.get_queryset().filter(is_sub_topic=True)
        return Response(CourseListSerializer(qs, many=True).data)

    @action(detail=True, methods=['get'])
    def check_learnable(self, request, pk=None):
        course = self.get_object()
        if not course.is_sub_topic:
            sub_topics = self.get_queryset().filter(is_sub_topic=True, parent_topic_name=course.title)
            return Response({
                'learnable': False,
                'message': f"Choose an individual sub-topic under '{course.title}'.",
                'course': CourseListSerializer(course).data,
                'suggested_sub_topics': CourseListSerializer(sub_topics, many=True).data,
                'total_sub_topics': sub_topics.count(),
            })
        return Response({
            'learnable': True,
            'message': f"You can learn '{course.title}' as an individual topic.",
            'course': CourseListSerializer(course).data,
            'prerequisites': course.prerequisites,
            'learning_objectives': course.learning_objectives,
        })

    @action(detail=True, methods=['get'])
    def sub_topics(self, request, pk=None):
        course = self.get_object()
        if course.is_sub_topic:
            return Response(
                {'message': f"'{course.title}' is already a sub-topic."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        subs = self.get_queryset().filter(is_sub_topic=True, parent_topic_name=course.title)
        return Response({
            'broad_topic': CourseListSerializer(course).data,
            'sub_topics': CourseListSerializer(subs, many=True).data,
            'total': subs.count(),
        })

    @action(detail=True, methods=['get'])
    def modules(self, request, pk=None):
        course = self.get_object()
        # Only return public catalog template modules (or requesting user's own personalized modules).
        if request.user and request.user.is_authenticated:
            qs = course.modules.filter(_visible_modules_q(request.user))
        else:
            qs = course.modules.filter(enrollment__isnull=True, is_generated=False, is_quarantined=False)
        qs = qs.annotate(lessons_count=Count('lessons', distinct=True)).order_by('order')
        return Response(ModuleSerializer(qs, many=True).data)

    @action(detail=True, methods=['get'], permission_classes=[permissions.IsAuthenticated])
    def enrollments_with_curricula(self, request, pk=None):
        """Return ONLY explicitly opted-in anonymized curricula (never private learners' data)."""
        course = self.get_object()
        enrollments = (
            Enrollment.objects.filter(
                course=course,
                syllabus__isnull=False,
                share_curriculum_anonymously=True,
            )
            .select_related('syllabus')
            .order_by('-enrolled_at')[:20]
        )
        curricula = []
        for idx, enrollment in enumerate(enrollments, start=1):
            raw_syl = dict(enrollment.syllabus.syllabus_data or {})
            raw_syl.pop('custom_study_method', None)
            curricula.append({
                'user_identifier': f'Shared Template #{idx}',
                'knowledge_level': enrollment.diagnosed_level,
                'study_method': (
                    'custom' if enrollment.study_method_preference == 'custom' else enrollment.study_method_preference
                ),
                'syllabus': raw_syl,
            })
        return Response({
            'course_id': course.id,
            'course_title': course.title,
            'total_enrollments': len(curricula),
            'curricula': curricula,
        })


class ModuleViewSet(viewsets.ModelViewSet):
    serializer_class = ModuleSerializer
    permission_classes = [IsAdminOrCourseOwner]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['course', 'enrollment', 'difficulty_level']
    ordering_fields = ['order', 'title']

    def get_queryset(self):
        return (
            Module.objects.select_related('course', 'enrollment')
            .filter(_visible_modules_q(self.request.user))
            .annotate(lessons_count=Count('lessons', distinct=True))
            .order_by('order')
        )

    @action(detail=True, methods=['get'])
    def lessons(self, request, pk=None):
        module = self.get_object()
        qs = module.lessons.filter(_visible_lessons_q(request.user)).order_by('order')
        return Response(LessonSerializer(qs, many=True).data)


class LessonViewSet(viewsets.ModelViewSet):
    serializer_class = LessonSerializer
    permission_classes = [IsAdminOrCourseOwner]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['module', 'enrollment']
    ordering_fields = ['order', 'title']

    def get_queryset(self):
        return (
            Lesson.objects.select_related('module__course', 'module__enrollment', 'enrollment')
            .filter(_visible_lessons_q(self.request.user))
            .prefetch_related('resources')
            .order_by('order')
        )

    @action(detail=True, methods=['get'])
    def resources(self, request, pk=None):
        lesson = self.get_object()
        qs = lesson.resources.filter(_visible_resources_q(request.user))
        return Response(
            ResourceSerializer(qs, many=True, context={'request': request}).data
        )

    @action(detail=True, methods=['get'], permission_classes=[permissions.IsAuthenticated], url_path='index-status')
    def index_status(self, request, pk=None):
        lesson = self.get_object()
        if not user_has_lesson_access(request.user, lesson):
            return Response({'error': 'Lesson not found.'}, status=status.HTTP_404_NOT_FOUND)
        return Response({
            'lesson_id': lesson.id,
            'index_status': lesson.index_status,
            'indexed_chunk_count': lesson.indexed_chunk_count,
            'index_error': lesson.index_error,
            'last_indexed_at': lesson.last_indexed_at,
        })

    @action(detail=True, methods=['post'], permission_classes=[permissions.IsAuthenticated], throttle_classes=[AIGenerationRateThrottle])
    def reindex(self, request, pk=None):
        lesson = self.get_object()
        if not user_has_lesson_access(request.user, lesson):
            return Response({'error': 'Lesson not found.'}, status=status.HTTP_404_NOT_FOUND)
        if not (lesson.content or '').strip():
            return Response({'error': 'Lesson has no content to index.'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            embedded = index_lesson_content(lesson, user=request.user)
        except Exception as exc:
            lesson.refresh_from_db(fields=['index_status', 'index_error'])
            return Response(
                {
                    'error': f'Indexing failed ({exc.__class__.__name__}).',
                    'index_status': lesson.index_status,
                    'index_error': lesson.index_error,
                },
                status=status.HTTP_502_BAD_GATEWAY,
            )
        lesson.refresh_from_db()
        return Response({
            'lesson_id': lesson.id,
            'chunks_embedded': embedded,
            'index_status': lesson.index_status,
            'indexed_chunk_count': lesson.indexed_chunk_count,
            'last_indexed_at': lesson.last_indexed_at,
        })


class ResourceViewSet(viewsets.ModelViewSet):
    serializer_class = ResourceSerializer
    permission_classes = [IsAdminOrCourseOwner]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['lesson', 'enrollment', 'resource_type']

    def get_queryset(self):
        return (
            Resource.objects.select_related(
                'lesson__module__course', 'lesson__module__enrollment', 'lesson__enrollment', 'enrollment', 'owner',
            )
            .filter(_visible_resources_q(self.request.user))
            .order_by('-created_at')
        )

    def perform_create(self, serializer):
        lesson = serializer.validated_data.get('lesson')
        enr = lesson.enrollment if (lesson and lesson.enrollment_id) else None
        serializer.save(owner=self.request.user, enrollment=enr, is_quarantined=False)


class CoursePlanningView(APIView):
    """Queue a durable Celery course planning task owned by the requesting user."""

    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [AIGenerationRateThrottle]

    def post(self, request):
        serializer = CoursePlanningTaskCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        allow_dup = bool(request.data.get('allow_duplicate', False))
        if not allow_dup:
            dups = detect_duplicate_courses(
                serializer.validated_data['course_title'],
                category=serializer.validated_data.get('category', ''),
            )
            if dups:
                return Response(
                    {
                        'error': 'A similar course already exists in the catalog.',
                        'duplicates': CourseListSerializer(dups, many=True).data,
                    },
                    status=status.HTTP_409_CONFLICT,
                )
        task_obj = CoursePlanningTask.objects.create(owner=request.user, **serializer.validated_data)

        if getattr(settings, 'CELERY_TASK_ALWAYS_EAGER', False):
            async_res = plan_course_task.delay(str(task_obj.id))
            task_obj.celery_task_id = str(getattr(async_res, 'id', '') or '')
            task_obj.save(update_fields=['celery_task_id'])
        elif getattr(settings, 'USE_CELERY', True) and is_redis_broker_reachable():
            async_res = plan_course_task.delay(str(task_obj.id))
            task_obj.celery_task_id = str(getattr(async_res, 'id', '') or '')
            task_obj.save(update_fields=['celery_task_id'])
        else:
            task_obj.status = CoursePlanningTask.Status.FAILED
            task_obj.error_message = 'Background worker broker (Redis) is unreachable.'
            task_obj.progress_message = 'Worker queue unavailable. Start Redis and Celery worker to plan courses.'
            task_obj.save(update_fields=['status', 'error_message', 'progress_message'])
            return Response(CoursePlanningTaskSerializer(task_obj).data, status=status.HTTP_503_SERVICE_UNAVAILABLE)

        task_obj.refresh_from_db()
        return Response(CoursePlanningTaskSerializer(task_obj).data, status=status.HTTP_202_ACCEPTED)


class CoursePlanningStatusView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, task_id):
        qs = CoursePlanningTask.objects.all()
        if not (request.user.is_staff or request.user.is_superuser):
            qs = qs.filter(owner=request.user)
        task_obj = qs.filter(pk=task_id).first()
        if not task_obj:
            return Response({'detail': 'Task not found.'}, status=status.HTTP_404_NOT_FOUND)
        return Response(CoursePlanningTaskSerializer(task_obj).data)
