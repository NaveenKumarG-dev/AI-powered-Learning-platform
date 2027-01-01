from rest_framework import serializers

from api.models import (
    Achievement,
    ActivityLog,
    Course,
    CoursePlanningTask,
    Enrollment,
    LearningRoadmap,
    Lesson,
    LessonProgress,
    Module,
    ModuleProgress,
    PersonalizedSyllabus,
    Resource,
    UserAchievement,
)


class ResourceSerializer(serializers.ModelSerializer):
    file_url = serializers.SerializerMethodField()

    class Meta:
        model = Resource
        fields = (
            'id', 'lesson', 'resource_type', 'title', 'content_text', 'content_json',
            'file', 'file_url', 'file_size_bytes', 'duration_seconds',
            'is_generated', 'generation_provider', 'generation_model', 'created_at',
        )
        read_only_fields = ('id', 'file_url', 'is_generated', 'generation_provider', 'generation_model', 'created_at')

    def get_file_url(self, obj):
        if not obj.file:
            return None
        request = self.context.get('request')
        url = obj.file.url
        return request.build_absolute_uri(url) if request else url


class LessonSerializer(serializers.ModelSerializer):
    resources = ResourceSerializer(many=True, read_only=True)

    class Meta:
        model = Lesson
        fields = (
            'id', 'module', 'title', 'content', 'order',
            'estimated_duration_minutes', 'resources', 'created_at', 'updated_at',
        )
        read_only_fields = ('id', 'created_at', 'updated_at')


class ModuleSerializer(serializers.ModelSerializer):
    lessons = LessonSerializer(many=True, read_only=True)
    lessons_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Module
        fields = (
            'id', 'course', 'title', 'description', 'order',
            'difficulty_level', 'estimated_duration_minutes', 'is_generated',
            'lessons', 'lessons_count', 'created_at',
        )
        read_only_fields = ('id', 'created_at')


class CourseListSerializer(serializers.ModelSerializer):
    """Lightweight list serializer preventing N+1 nested serialization."""

    modules_count = serializers.IntegerField(read_only=True, default=0)
    enrolled_count = serializers.IntegerField(read_only=True, default=0)
    created_by_email = serializers.CharField(source='created_by.email', read_only=True, default=None)

    class Meta:
        model = Course
        fields = (
            'id', 'name', 'title', 'description', 'category', 'difficulty_level',
            'estimated_duration', 'thumbnail', 'is_popular', 'is_sub_topic',
            'parent_topic_name', 'prerequisites', 'learning_objectives',
            'modules_count', 'enrolled_count', 'created_by', 'created_by_email',
            'created_at', 'updated_at',
        )
        read_only_fields = ('id', 'is_popular', 'created_by', 'created_at', 'updated_at')


class CourseDetailSerializer(CourseListSerializer):
    modules = ModuleSerializer(many=True, read_only=True)

    class Meta(CourseListSerializer.Meta):
        fields = CourseListSerializer.Meta.fields + ('modules',)


CourseSerializer = CourseDetailSerializer


class EnrollmentSerializer(serializers.ModelSerializer):
    course = CourseListSerializer(read_only=True)
    course_id = serializers.PrimaryKeyRelatedField(
        queryset=Course.objects.filter(is_sub_topic=True),
        source='course',
        write_only=True,
    )

    class Meta:
        model = Enrollment
        fields = (
            'id', 'user', 'course', 'course_id', 'learning_style_override',
            'diagnosed_level', 'study_method_preference', 'custom_study_method',
            'share_curriculum_anonymously',
            'assessment_questions_count', 'status', 'overall_progress',
            'total_study_time_minutes', 'enrolled_at', 'completed_at',
        )
        # SECURITY: Learners cannot forge diagnosed_level, ai_system_prompt, status, or progress.
        read_only_fields = (
            'id', 'user', 'diagnosed_level', 'ai_system_prompt',
            'assessment_questions_count', 'status', 'overall_progress',
            'total_study_time_minutes', 'enrolled_at', 'completed_at',
        )


class EnrollmentCreateSerializer(serializers.ModelSerializer):
    course_id = serializers.PrimaryKeyRelatedField(
        queryset=Course.objects.filter(is_sub_topic=True),
        source='course',
    )

    class Meta:
        model = Enrollment
        fields = ('course_id', 'learning_style_override', 'study_method_preference', 'custom_study_method')


class ModuleProgressSerializer(serializers.ModelSerializer):
    module = ModuleSerializer(read_only=True)

    class Meta:
        model = ModuleProgress
        fields = (
            'id', 'enrollment', 'module', 'status', 'progress_percent',
            'best_score_percent', 'mastered_topics_count',
            'started_at', 'completed_at', 'time_spent_minutes',
        )
        read_only_fields = (
            'id', 'enrollment', 'module', 'status', 'progress_percent',
            'best_score_percent', 'mastered_topics_count', 'started_at', 'completed_at',
        )


class LessonProgressSerializer(serializers.ModelSerializer):
    lesson_title = serializers.CharField(source='lesson.title', read_only=True)
    module_id = serializers.IntegerField(source='lesson.module_id', read_only=True)

    class Meta:
        model = LessonProgress
        fields = (
            'id', 'enrollment', 'lesson', 'lesson_title', 'module_id',
            'status', 'mastery_state', 'viewed_at', 'best_quiz_score',
            'attempts_count', 'skip_acknowledged',
            'is_completed', 'completed_at', 'time_spent_minutes',
            'created_at', 'updated_at',
        )
        read_only_fields = (
            'id', 'enrollment', 'status', 'mastery_state', 'viewed_at',
            'best_quiz_score', 'attempts_count', 'skip_acknowledged',
            'is_completed', 'completed_at', 'created_at', 'updated_at',
        )


class LearningRoadmapSerializer(serializers.ModelSerializer):
    class Meta:
        model = LearningRoadmap
        fields = ('id', 'enrollment', 'version', 'roadmap_data', 'generated_by_model', 'is_active', 'created_at')
        read_only_fields = ('id', 'enrollment', 'version', 'generated_by_model', 'created_at')


class PersonalizedSyllabusSerializer(serializers.ModelSerializer):
    total_modules = serializers.ReadOnlyField()
    total_topics = serializers.ReadOnlyField()

    class Meta:
        model = PersonalizedSyllabus
        fields = (
            'id', 'enrollment', 'syllabus_data', 'generated_by_model',
            'review_status', 'prompt_version', 'total_modules', 'total_topics',
            'created_at', 'updated_at',
        )
        read_only_fields = fields


class AchievementSerializer(serializers.ModelSerializer):
    class Meta:
        model = Achievement
        fields = ('id', 'name', 'description', 'icon', 'category', 'criteria', 'created_at')
        read_only_fields = ('id', 'created_at')


class UserAchievementSerializer(serializers.ModelSerializer):
    achievement = AchievementSerializer(read_only=True)

    class Meta:
        model = UserAchievement
        fields = ('id', 'user', 'achievement', 'earned_at')
        read_only_fields = fields


class ActivityLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = ActivityLog
        fields = ('id', 'user', 'activity_type', 'title', 'description', 'metadata', 'created_at')
        read_only_fields = fields


class CoursePlanningTaskCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = CoursePlanningTask
        fields = (
            'course_title', 'course_description', 'category',
            'difficulty_level', 'estimated_duration', 'thumbnail',
        )


class CoursePlanningTaskSerializer(serializers.ModelSerializer):
    class Meta:
        model = CoursePlanningTask
        fields = (
            'id', 'course_title', 'course_description', 'category', 'difficulty_level',
            'estimated_duration', 'thumbnail', 'status', 'progress_message',
            'result_data', 'created_courses', 'error_message', 'created_at', 'completed_at',
        )
        read_only_fields = fields
