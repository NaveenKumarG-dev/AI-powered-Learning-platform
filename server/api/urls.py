from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.routers import DefaultRouter

from .permissions import IsStaffOnly

from .views import (
    AchievementViewSet,
    ActivityLogViewSet,
    AdminStatsView,
    ChangePasswordView,
    ChatWithContextView,
    ClearChatHistoryView,
    CodeExecutionTaskStatusView,
    CodeSubmissionResultView,
    CodingProblemDetailView,
    CodingProblemSubmissionsView,
    CookieTokenRefreshView,
    CoursePlanningStatusView,
    CoursePlanningView,
    CourseViewSet,
    CreateCodeSubmissionView,
    CustomTokenObtainPairView,
    DashboardView,
    EnrollmentViewSet,
    EvaluateAssessmentView,
    EvaluateRemediationPracticeView,
    EvaluateTopicQuizView,
    GenerateCodingProblemView,
    GenerateDynamicScriptView,
    GeneratePersonaOptionsView,
    GeneratePodcastView,
    GenerateRemediationContentView,
    GenerateSampleCodeView,
    GenerateScenarioOptionsView,
    GenerateTopicContentView,
    GenerateTopicMindMapView,
    GenerateTopicQuizView,
    GenerateVideoView,
    GetChatHistoryView,
    GetSyllabusView,
    HealthLiveView,
    HealthReadyView,
    InitialAssessmentView,
    LearnerMasteryProfileView,
    LearningProfileView,
    LearningRoadmapViewSet,
    LessonProgressViewSet,
    LessonViewSet,
    LogoutView,
    MediaStreamTokenView,
    ModuleProgressViewSet,
    ModuleViewSet,
    MultimediaJobCancelView,
    MultimediaJobDetailView,
    MultimediaJobListCreateView,
    PasswordResetConfirmView,
    PasswordResetRequestView,
    ProtectedMediaView,
    QuestionViewSet,
    QuizAnswerViewSet,
    QuizAttemptViewSet,
    RegisterView,
    RemediationListView,
    ResourceViewSet,
    RunSampleCodeView,
    SendInteractiveSampleInputView,
    SkipTopicView,
    StartInteractiveSampleCodeView,
    StopInteractiveSampleCodeView,
    StudyHeartbeatView,
    UpdateSyllabusPreferencesView,
    UserAchievementViewSet,
    UserProfileView,
    VideoTaskStatusView,
)

router = DefaultRouter()
router.register(r'courses', CourseViewSet, basename='course')
router.register(r'modules', ModuleViewSet, basename='module')
router.register(r'lessons', LessonViewSet, basename='lesson')
router.register(r'resources', ResourceViewSet, basename='resource')
router.register(r'enrollments', EnrollmentViewSet, basename='enrollment')
router.register(r'questions', QuestionViewSet, basename='question')
router.register(r'quiz-attempts', QuizAttemptViewSet, basename='quiz-attempt')
router.register(r'quiz-answers', QuizAnswerViewSet, basename='quiz-answer')
router.register(r'module-progress', ModuleProgressViewSet, basename='module-progress')
router.register(r'lesson-progress', LessonProgressViewSet, basename='lesson-progress')
router.register(r'learning-roadmaps', LearningRoadmapViewSet, basename='learning-roadmap')
router.register(r'achievements', AchievementViewSet, basename='achievement')
router.register(r'user-achievements', UserAchievementViewSet, basename='user-achievement')
router.register(r'activity-logs', ActivityLogViewSet, basename='activity-log')

urlpatterns = [
    # Health / Readiness & OpenAPI 3.0 Schema (staff-only API docs)
    path('health/', HealthLiveView.as_view(), name='health-live'),
    path('health/ready/', HealthReadyView.as_view(), name='health-ready'),
    path('schema/', SpectacularAPIView.as_view(permission_classes=[IsStaffOnly]), name='openapi-schema'),
    path(
        'schema/swagger-ui/',
        SpectacularSwaggerView.as_view(url_name='openapi-schema', permission_classes=[IsStaffOnly]),
        name='swagger-ui',
    ),

    # Authentication
    path('auth/register/', RegisterView.as_view(), name='auth-register'),
    path('auth/login/', CustomTokenObtainPairView.as_view(), name='auth-login'),
    path('auth/logout/', LogoutView.as_view(), name='auth-logout'),
    path('auth/token/refresh/', CookieTokenRefreshView.as_view(), name='auth-token-refresh'),
    path('auth/change-password/', ChangePasswordView.as_view(), name='auth-change-password'),
    path('auth/password-reset/', PasswordResetRequestView.as_view(), name='auth-password-reset'),
    path('auth/password-reset/confirm/', PasswordResetConfirmView.as_view(), name='auth-password-reset-confirm'),

    # User Profile
    path('users/me/', UserProfileView.as_view(), name='user-profile'),
    path('users/me/learning-profile/', LearningProfileView.as_view(), name='learning-profile'),

    # Dashboard & Admin
    path('dashboard/', DashboardView.as_view(), name='dashboard'),
    path('progress/study-heartbeat/', StudyHeartbeatView.as_view(), name='study-heartbeat'),
    path('admin/stats/', AdminStatsView.as_view(), name='admin-stats'),

    # Shared Multimedia Jobs (Phase C: Video & Podcast) & Signed Range 206 Streaming
    path('media/jobs/', MultimediaJobListCreateView.as_view(), name='multimedia-jobs'),
    path('media/jobs/<uuid:job_id>/', MultimediaJobDetailView.as_view(), name='multimedia-job-detail'),
    path('media/jobs/<uuid:job_id>/cancel/', MultimediaJobCancelView.as_view(), name='multimedia-job-cancel'),
    path('media/stream-token/', MediaStreamTokenView.as_view(), name='media-stream-token'),

    # Authenticated Media Serving (works when DEBUG=False)
    path('media/<path:rel_path>', ProtectedMediaView.as_view(), name='protected-media'),

    # Video Generation
    path('videos/generate/', GenerateVideoView.as_view(), name='video-generate'),
    path('videos/status/<uuid:task_id>/', VideoTaskStatusView.as_view(), name='video-status'),

    # Course Planning
    path('courses/plan/', CoursePlanningView.as_view(), name='course-plan'),
    path('courses/plan/status/<uuid:task_id>/', CoursePlanningStatusView.as_view(), name='course-plan-status'),

    # Assessment & Personalized Learning
    path('assessment/initial/', InitialAssessmentView.as_view(), name='assessment-initial'),
    path('assessment/evaluate/', EvaluateAssessmentView.as_view(), name='assessment-evaluate'),
    path('assessment/syllabus/<int:enrollment_id>/', GetSyllabusView.as_view(), name='assessment-syllabus'),
    path('assessment/syllabus/<int:enrollment_id>/preferences/', UpdateSyllabusPreferencesView.as_view(), name='assessment-syllabus-preferences'),

    # Concept Mastery & Remediation (Phase B)
    path('mastery/profile/', LearnerMasteryProfileView.as_view(), name='mastery-profile'),
    path('mastery/remediation/', RemediationListView.as_view(), name='remediation-list'),
    path('mastery/remediation/<int:record_id>/practice/evaluate/', EvaluateRemediationPracticeView.as_view(), name='remediation-practice-evaluate'),
    path('assessment/topic/content/', GenerateTopicContentView.as_view(), name='topic-content'),
    path('assessment/topic/dynamic-script/', GenerateDynamicScriptView.as_view(), name='topic-dynamic-script'),
    path('assessment/topic/quiz/', GenerateTopicQuizView.as_view(), name='topic-quiz'),
    path('assessment/topic/evaluate/', EvaluateTopicQuizView.as_view(), name='topic-evaluate'),
    path('assessment/topic/skip/', SkipTopicView.as_view(), name='topic-skip'),
    path('assessment/topic/remediation/', GenerateRemediationContentView.as_view(), name='topic-remediation'),
    path('assessment/topic/mindmap/', GenerateTopicMindMapView.as_view(), name='topic-mindmap'),

    # Coding Lab
    path('coding/problems/generate/', GenerateCodingProblemView.as_view(), name='coding-problem-generate'),
    path('coding/problems/<int:problem_id>/', CodingProblemDetailView.as_view(), name='coding-problem-detail'),
    path('coding/problems/<int:problem_id>/submissions/', CodingProblemSubmissionsView.as_view(), name='coding-problem-submissions'),
    path('coding/submissions/', CreateCodeSubmissionView.as_view(), name='coding-submission-create'),
    path('coding/tasks/<uuid:task_id>/', CodeExecutionTaskStatusView.as_view(), name='coding-task-status'),
    path('coding/submissions/<uuid:submission_id>/result/', CodeSubmissionResultView.as_view(), name='coding-submission-result'),
    path('coding/samples/generate/', GenerateSampleCodeView.as_view(), name='coding-sample-generate'),
    path('coding/samples/run/', RunSampleCodeView.as_view(), name='coding-sample-run'),
    path('coding/samples/interactive/start/', StartInteractiveSampleCodeView.as_view(), name='coding-sample-interactive-start'),
    path('coding/samples/interactive/input/', SendInteractiveSampleInputView.as_view(), name='coding-sample-interactive-input'),
    path('coding/samples/interactive/stop/', StopInteractiveSampleCodeView.as_view(), name='coding-sample-interactive-stop'),

    # Podcast Generation
    path('podcast/personas/', GeneratePersonaOptionsView.as_view(), name='podcast-personas'),
    path('podcast/scenarios/', GenerateScenarioOptionsView.as_view(), name='podcast-scenarios'),
    path('podcast/generate/', GeneratePodcastView.as_view(), name='podcast-generate'),

    # Grounded RAG AI Tutor
    path('chat/', ChatWithContextView.as_view(), name='chat'),
    path('chat/history/', GetChatHistoryView.as_view(), name='chat-history'),
    path('chat/clear/', ClearChatHistoryView.as_view(), name='chat-clear'),

    # Router ViewSets
    path('', include(router.urls)),
]
