from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import (
    AIQuotaReservation,
    Achievement,
    ActivityLog,
    ChatHistory,
    CodeExecutionTask,
    CodeSubmission,
    CodingProblem,
    CodingTestCase,
    Course,
    CoursePlanningTask,
    DiagnosticSession,
    DocumentChunk,
    Enrollment,
    LearningProfile,
    LearningRoadmap,
    Lesson,
    LessonProgress,
    Module,
    ModuleProgress,
    PasswordResetToken,
    PersonalizedSyllabus,
    Question,
    QuizAnswer,
    QuizAttempt,
    QuizSession,
    Resource,
    TokenUsage,
    User,
    UserAchievement,
    VideoTask,
)


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ('email', 'full_name', 'is_staff', 'is_active', 'created_at')
    search_fields = ('email', 'full_name')
    ordering = ('email',)
    fieldsets = (
        (None, {'fields': ('email', 'password')}),
        ('Personal Info', {'fields': ('full_name', 'bio', 'avatar')}),
        ('Preferences', {'fields': ('notify_email', 'notify_push', 'notify_course_updates', 'language', 'theme')}),
        ('Permissions', {'fields': ('is_active', 'is_staff', 'is_superuser', 'groups', 'user_permissions')}),
    )
    add_fieldsets = (
        (None, {'classes': ('wide',), 'fields': ('email', 'full_name', 'password1', 'password2')}),
    )


admin.site.register(LearningProfile)
admin.site.register(PasswordResetToken)
admin.site.register(DiagnosticSession)
admin.site.register(DocumentChunk)
admin.site.register(CodingProblem)
admin.site.register(CodingTestCase)
admin.site.register(CodeSubmission)
admin.site.register(CodeExecutionTask)
admin.site.register(Course)
admin.site.register(Achievement)
admin.site.register(Enrollment)
admin.site.register(Module)
admin.site.register(Lesson)
admin.site.register(LessonProgress)
admin.site.register(Resource)
admin.site.register(Question)
admin.site.register(QuizSession)
admin.site.register(QuizAttempt)
admin.site.register(QuizAnswer)
admin.site.register(AIQuotaReservation)
admin.site.register(ModuleProgress)
admin.site.register(LearningRoadmap)
admin.site.register(PersonalizedSyllabus)
admin.site.register(UserAchievement)
admin.site.register(ActivityLog)
admin.site.register(VideoTask)
admin.site.register(CoursePlanningTask)
admin.site.register(ChatHistory)


@admin.register(TokenUsage)
class TokenUsageAdmin(admin.ModelAdmin):
    list_display = ('user', 'provider', 'model_name', 'activity_type', 'input_tokens', 'output_tokens', 'latency_ms', 'status', 'is_estimated', 'created_at')
    list_filter = ('provider', 'activity_type', 'status', 'is_estimated', 'model_name')
    search_fields = ('user__email', 'model_name')
    readonly_fields = ('created_at',)
