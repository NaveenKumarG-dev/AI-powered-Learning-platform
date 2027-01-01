"""Catalog ViewSets (RBAC + N+1 annotations) and Celery-backed Course Planning views."""

from django.conf import settings
from django.db.models import Count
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
from api.tasks import plan_course_task
from api.throttles import AIGenerationRateThrottle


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
                modules_count=Count('modules', distinct=True),
                enrolled_count=Count('enrollments', distinct=True),
            )
            .order_by('-created_at')
        )

    def get_serializer_class(self):
        if self.action == 'list':
            return CourseListSerializer
        return CourseDetailSerializer

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user, is_popular=False)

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
        qs = course.modules.annotate(lessons_count=Count('lessons', distinct=True)).order_by('order')
        return Response(ModuleSerializer(qs, many=True).data)

    @action(detail=True, methods=['get'], permission_classes=[permissions.IsAuthenticated])
    def enrollments_with_curricula(self, request, pk=None):
        """Return anonymized curricula ONLY — strips enrollment IDs and user PII."""
        course = self.get_object()
        enrollments = (
            Enrollment.objects.filter(course=course, syllabus__isnull=False)
            .select_related('syllabus')
            .order_by('-enrolled_at')[:20]
        )
        curricula = []
        for idx, enrollment in enumerate(enrollments, start=1):
            curricula.append({
                'user_identifier': f'Learner #{idx}',
                'knowledge_level': enrollment.diagnosed_level,
                'study_method': enrollment.study_method_preference,
                'syllabus': enrollment.syllabus.syllabus_data,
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
    filterset_fields = ['course', 'difficulty_level']
    ordering_fields = ['order', 'title']

    def get_queryset(self):
        return (
            Module.objects.select_related('course')
            .annotate(lessons_count=Count('lessons', distinct=True))
            .order_by('order')
        )

    @action(detail=True, methods=['get'])
    def lessons(self, request, pk=None):
        module = self.get_object()
        return Response(LessonSerializer(module.lessons.all().order_by('order'), many=True).data)


class LessonViewSet(viewsets.ModelViewSet):
    serializer_class = LessonSerializer
    permission_classes = [IsAdminOrCourseOwner]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['module']
    ordering_fields = ['order', 'title']

    def get_queryset(self):
        return Lesson.objects.select_related('module__course').prefetch_related('resources').order_by('order')

    @action(detail=True, methods=['get'])
    def resources(self, request, pk=None):
        lesson = self.get_object()
        return Response(
            ResourceSerializer(lesson.resources.all(), many=True, context={'request': request}).data
        )


class ResourceViewSet(viewsets.ModelViewSet):
    serializer_class = ResourceSerializer
    permission_classes = [IsAdminOrCourseOwner]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['lesson', 'resource_type']

    def get_queryset(self):
        return Resource.objects.select_related('lesson__module__course').order_by('-created_at')


class CoursePlanningView(APIView):
    """Queue a durable Celery course planning task owned by the requesting user."""

    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [AIGenerationRateThrottle]

    def post(self, request):
        serializer = CoursePlanningTaskCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        task_obj = CoursePlanningTask.objects.create(owner=request.user, **serializer.validated_data)

        if getattr(settings, 'USE_CELERY', True) or getattr(settings, 'CELERY_TASK_ALWAYS_EAGER', False):
            async_res = plan_course_task.delay(str(task_obj.id))
            task_obj.celery_task_id = str(getattr(async_res, 'id', '') or '')
            task_obj.save(update_fields=['celery_task_id'])
        else:
            task_obj.status = CoursePlanningTask.Status.FAILED
            task_obj.error_message = 'Background worker queue is disabled.'
            task_obj.progress_message = 'Worker queue unavailable.'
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
