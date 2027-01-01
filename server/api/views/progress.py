"""Enrollment, progress, roadmap, achievement, activity log, and dashboard views."""

from django.db.models import Avg, Q, Sum
from django.utils import timezone
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from api.models import (
    Achievement,
    ActivityLog,
    Enrollment,
    LearningRoadmap,
    Lesson,
    LessonProgress,
    ModuleProgress,
    Question,
    QuizAnswer,
    QuizAttempt,
    Resource,
    UserAchievement,
)
from api.permissions import IsAdminOrReadOnly, IsStaffOnly
from api.serializers import (
    AchievementSerializer,
    ActivityLogSerializer,
    EnrollmentSerializer,
    LearnerQuestionSerializer,
    LearningRoadmapSerializer,
    LessonProgressSerializer,
    ModuleProgressSerializer,
    QuestionSerializer,
    QuizAnswerSerializer,
    QuizAttemptSerializer,
    UserAchievementSerializer,
)
from api.services.mindmap_service import MindMapService
from api.throttles import AIGenerationRateThrottle

from .helpers import ai_error_response, recalculate_enrollment_progress
from api.services.progression_service import (
    compute_user_streak_days,
    evaluate_and_award_achievements,
    record_skip_ahead,
    record_study_heartbeat,
)


class EnrollmentViewSet(viewsets.ModelViewSet):
    serializer_class = EnrollmentSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['course', 'status']

    def get_queryset(self):
        return (
            Enrollment.objects.filter(user=self.request.user)
            .select_related('course')
            .order_by('-enrolled_at')
        )

    def perform_create(self, serializer):
        enrollment = serializer.save(user=self.request.user)
        ActivityLog.objects.create(
            user=self.request.user,
            activity_type=ActivityLog.ActivityType.COURSE_STARTED,
            title=f'Enrolled in {enrollment.course.title}',
            description=f'Enrolled in course: {enrollment.course.title}',
            metadata={'course_id': enrollment.course_id},
        )

    @action(detail=True, methods=['get'])
    def progress(self, request, pk=None):
        enrollment = self.get_object()
        module_progress = enrollment.module_progresses.select_related('module').order_by('module__order')
        return Response({
            'enrollment': EnrollmentSerializer(enrollment).data,
            'module_progress': ModuleProgressSerializer(module_progress, many=True).data,
            'overall_progress': enrollment.overall_progress,
            'status': enrollment.status,
        })

    @action(detail=True, methods=['post'], throttle_classes=[AIGenerationRateThrottle])
    def generate_mindmap(self, request, pk=None):
        enrollment = self.get_object()
        course_title = enrollment.course.title or enrollment.course.name
        try:
            mindmap_data = MindMapService.generate_course_mindmap(
                course_title, enrollment.diagnosed_level, user=request.user,
            )
        except Exception as exc:
            return ai_error_response(exc)

        first_module = enrollment.personalized_modules.order_by('order').first()
        first_lesson = first_module.lessons.order_by('order').first() if first_module else None
        if first_lesson:
            Resource.objects.update_or_create(
                lesson=first_lesson,
                enrollment=enrollment,
                owner=request.user,
                resource_type=Resource.ResourceType.MINDMAP,
                title=f'Course Mind Map: {course_title}',
                defaults={
                    'content_json': mindmap_data,
                    'is_generated': True,
                    'generation_provider': 'google_gemini',
                    'is_quarantined': False,
                },
            )

        ActivityLog.objects.create(
            user=request.user,
            activity_type=ActivityLog.ActivityType.MINDMAP_GENERATED,
            title=f'Mind Map generated for {course_title}',
            description=f'Course mind map generated at {enrollment.diagnosed_level} level.',
            metadata={'course_id': enrollment.course_id},
        )
        return Response(mindmap_data)


class QuestionViewSet(viewsets.ModelViewSet):
    """SECURITY: Answers never exposed to learners; writes strictly staff-only."""

    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['course', 'module', 'lesson', 'question_type', 'difficulty']

    def get_permissions(self):
        if self.request.method in permissions.SAFE_METHODS:
            return [permissions.IsAuthenticated()]
        return [IsStaffOnly()]

    def get_serializer_class(self):
        if self.request.user.is_staff or self.request.user.is_superuser:
            return QuestionSerializer
        return LearnerQuestionSerializer

    def get_queryset(self):
        user = self.request.user
        qs = Question.objects.select_related('course', 'module', 'lesson').order_by('id')
        if user.is_staff or user.is_superuser:
            return qs
        enrolled_ids = Enrollment.objects.filter(user=user).values_list('course_id', flat=True)
        return qs.filter(
            Q(enrollment__user=user)
            | Q(enrollment__isnull=True, is_quarantined=False, course_id__in=enrolled_ids)
        )


class QuizAttemptViewSet(viewsets.ReadOnlyModelViewSet):
    """Read-only viewset; quiz attempts are created & scored strictly server-side."""

    serializer_class = QuizAttemptSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return (
            QuizAttempt.objects.filter(enrollment__user=self.request.user)
            .prefetch_related('answers')
            .order_by('-started_at')
        )

    @action(detail=False, methods=['get'])
    def by_enrollment(self, request):
        enrollment_id = request.query_params.get('enrollment_id')
        if not enrollment_id:
            return Response({'detail': 'enrollment_id is required.'}, status=status.HTTP_400_BAD_REQUEST)
        enrollment = Enrollment.objects.filter(id=enrollment_id, user=request.user).first()
        if not enrollment:
            return Response({'detail': 'Enrollment not found.'}, status=status.HTTP_404_NOT_FOUND)
        attempts = self.get_queryset().filter(enrollment=enrollment, attempt_type='topic_quiz')
        return Response(self.get_serializer(attempts, many=True).data)


class QuizAnswerViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = QuizAnswerSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['attempt', 'question', 'is_correct']

    def get_queryset(self):
        return QuizAnswer.objects.filter(attempt__enrollment__user=self.request.user)


class ModuleProgressViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = ModuleProgressSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['enrollment', 'module', 'status']

    def get_queryset(self):
        return (
            ModuleProgress.objects.filter(enrollment__user=self.request.user)
            .select_related('module')
            .order_by('id')
        )


class LessonProgressViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = LessonProgressSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['enrollment', 'lesson', 'is_completed']

    def get_queryset(self):
        return (
            LessonProgress.objects.filter(enrollment__user=self.request.user)
            .select_related('lesson__module')
            .order_by('id')
        )

    @action(detail=False, methods=['post'])
    def mark_complete(self, request):
        enrollment_id = request.data.get('enrollment_id')
        lesson_id = request.data.get('lesson_id')
        is_completed = bool(request.data.get('is_completed', True))

        if not enrollment_id or not lesson_id:
            return Response(
                {'detail': 'enrollment_id and lesson_id are required.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        enrollment = Enrollment.objects.filter(id=enrollment_id, user=request.user).first()
        if not enrollment:
            return Response({'detail': 'Enrollment not found.'}, status=status.HTTP_404_NOT_FOUND)

        lesson = Lesson.objects.select_related('module').filter(id=lesson_id).first()
        if (
            not lesson
            or lesson.is_quarantined
            or lesson.module.course_id != enrollment.course_id
            or (lesson.enrollment_id is not None and lesson.enrollment_id != enrollment.id)
            or (lesson.module.enrollment_id is not None and lesson.module.enrollment_id != enrollment.id)
        ):
            return Response({'detail': 'Lesson not found for this enrollment.'}, status=status.HTTP_404_NOT_FOUND)

        if is_completed:
            # PQA-01: Clients cannot self-declare mastery completion without a passing quiz attempt.
            passed_attempt = QuizAttempt.objects.filter(
                enrollment=enrollment,
                lesson=lesson,
                attempt_type=QuizAttempt.AttemptType.TOPIC_QUIZ,
                passed=True,
            ).exists()
            if not passed_attempt:
                return Response(
                    {
                        'detail': (
                            'Cannot mark lesson mastered without passing the topic quiz at or above '
                            'the mastery threshold. Use the skip-ahead endpoint if you want to jump forward.'
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
            progress, _ = LessonProgress.objects.get_or_create(enrollment=enrollment, lesson=lesson)
            progress.is_completed = True
            progress.status = LessonProgress.Status.COMPLETED
            progress.mastery_state = LessonProgress.MasteryState.MASTERED
            progress.completed_at = progress.completed_at or timezone.now()
            progress.save(update_fields=['is_completed', 'status', 'mastery_state', 'completed_at', 'updated_at'])
        else:
            progress = record_skip_ahead(enrollment, lesson) if request.data.get('skipped') else LessonProgress.objects.get_or_create(
                enrollment=enrollment, lesson=lesson
            )[0]
            if not request.data.get('skipped'):
                progress.is_completed = False
                progress.status = LessonProgress.Status.NEEDS_REVIEW
                progress.mastery_state = LessonProgress.MasteryState.ATTEMPTED
                progress.completed_at = None
                progress.save(update_fields=['is_completed', 'status', 'mastery_state', 'completed_at', 'updated_at'])

        recalculate_enrollment_progress(enrollment)
        return Response(self.get_serializer(progress).data)

    @action(detail=False, methods=['get'])
    def by_enrollment(self, request):
        enrollment_id = request.query_params.get('enrollment_id')
        if not enrollment_id:
            return Response({'detail': 'enrollment_id is required.'}, status=status.HTTP_400_BAD_REQUEST)
        enrollment = Enrollment.objects.filter(id=enrollment_id, user=request.user).first()
        if not enrollment:
            return Response({'detail': 'Enrollment not found.'}, status=status.HTTP_404_NOT_FOUND)
        items = self.get_queryset().filter(enrollment=enrollment)
        return Response(self.get_serializer(items, many=True).data)


class LearningRoadmapViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = LearningRoadmapSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['enrollment', 'is_active']

    def get_queryset(self):
        return LearningRoadmap.objects.filter(enrollment__user=self.request.user).order_by('-version')


class AchievementViewSet(viewsets.ModelViewSet):
    queryset = Achievement.objects.all().order_by('id')
    serializer_class = AchievementSerializer
    permission_classes = [IsAdminOrReadOnly]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['category']


class UserAchievementViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = UserAchievementSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return UserAchievement.objects.filter(user=self.request.user).select_related('achievement')


class ActivityLogViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = ActivityLogSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['activity_type']
    ordering_fields = ['created_at']
    ordering = ['-created_at']

    def get_queryset(self):
        return ActivityLog.objects.filter(user=self.request.user)


class StudyHeartbeatView(APIView):
    """Records bounded active study time (max 300s/call) for real study hours & streaks (PQA-10)."""

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        enrollment_id = request.data.get('enrollment_id')
        lesson_id = request.data.get('lesson_id')
        raw_seconds = request.data.get('seconds_delta', 30)
        try:
            seconds_delta = int(raw_seconds)
        except (TypeError, ValueError):
            return Response({'error': 'seconds_delta must be an integer.'}, status=status.HTTP_400_BAD_REQUEST)
        if not enrollment_id:
            return Response({'error': 'enrollment_id is required.'}, status=status.HTTP_400_BAD_REQUEST)

        enrollment = Enrollment.objects.select_related('course').filter(pk=enrollment_id, user=request.user).first()
        if not enrollment:
            return Response({'error': 'Enrollment not found.'}, status=status.HTTP_404_NOT_FOUND)

        lesson = None
        if lesson_id:
            lesson = (
                Lesson.objects.select_related('module')
                .filter(pk=lesson_id, module__course=enrollment.course, is_quarantined=False)
                .filter(Q(enrollment=enrollment) | Q(enrollment__isnull=True, module__enrollment__isnull=True))
                .first()
            )

        data = record_study_heartbeat(enrollment=enrollment, lesson=lesson, seconds_delta=seconds_delta)
        return Response(data, status=status.HTTP_200_OK)


class DashboardView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        from api.serializers import UserSerializer

        user = request.user
        evaluate_and_award_achievements(user)
        enrollments = Enrollment.objects.filter(user=user).select_related('course')
        active = enrollments.filter(status=Enrollment.Status.ACTIVE)
        completed = enrollments.filter(status=Enrollment.Status.COMPLETED)
        avg_progress = enrollments.aggregate(Avg('overall_progress'))['overall_progress__avg'] or 0
        total_minutes = enrollments.aggregate(total=Sum('total_study_time_minutes'))['total'] or 0
        recent = ActivityLog.objects.filter(user=user).order_by('-created_at')[:10]
        earned = UserAchievement.objects.filter(user=user).count()
        mastered_lessons = LessonProgress.objects.filter(
            enrollment__user=user,
            is_completed=True,
            mastery_state=LessonProgress.MasteryState.MASTERED,
        ).count()
        passed_quizzes = QuizAttempt.objects.filter(
            enrollment__user=user,
            attempt_type=QuizAttempt.AttemptType.TOPIC_QUIZ,
            passed=True,
        ).count()
        streak_days = compute_user_streak_days(user)

        return Response({
            'user': UserSerializer(user).data,
            'stats': {
                'total_courses': enrollments.count(),
                'active_courses': active.count(),
                'completed_courses': completed.count(),
                'average_progress': round(float(avg_progress), 1),
                'study_time_hours': round(total_minutes / 60, 1),
                'streak_days': streak_days,
                'achievements_earned': earned,
                'mastered_lessons_count': mastered_lessons,
                'passed_quizzes_count': passed_quizzes,
            },
            'recent_activities': ActivityLogSerializer(recent, many=True).data,
            'active_enrollments': EnrollmentSerializer(active[:5], many=True).data,
        })
