from rest_framework import serializers

from api.models import Lesson, MultimediaJob, VideoTask


class VideoTaskCreateSerializer(serializers.Serializer):
    topic = serializers.CharField(max_length=255)
    lesson_id = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    idempotency_key = serializers.CharField(required=False, allow_blank=True, default='', max_length=128)

    def validate_lesson_id(self, value):
        if value is not None and not Lesson.objects.filter(pk=value).exists():
            raise serializers.ValidationError('Lesson not found.')
        return value


class VideoTaskStatusSerializer(serializers.ModelSerializer):
    video_url = serializers.SerializerMethodField()
    task_id = serializers.CharField(source='id', read_only=True)

    class Meta:
        model = VideoTask
        fields = (
            'id', 'task_id', 'topic', 'status', 'progress_message', 'script_data',
            'video_url', 'duration_seconds', 'error_message', 'created_at', 'completed_at',
        )
        read_only_fields = fields

    def get_video_url(self, obj):
        if not obj.video_file:
            return None
        request = self.context.get('request')
        url = obj.video_file.url
        return request.build_absolute_uri(url) if request else url


class MultimediaJobCreateSerializer(serializers.Serializer):
    job_type = serializers.ChoiceField(choices=MultimediaJob.JobType.choices)
    topic = serializers.CharField(max_length=255)
    lesson_id = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    enrollment_id = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    idempotency_key = serializers.CharField(required=False, allow_blank=True, default='', max_length=128)
    theme = serializers.ChoiceField(
        choices=('editorial_warm', 'academic_midnight', 'clean_slate'),
        required=False, default='editorial_warm',
    )
    target_scenes = serializers.IntegerField(required=False, default=5, min_value=4, max_value=7)
    voice_name = serializers.CharField(required=False, allow_blank=True, default='', max_length=40)
    # Podcast options
    text = serializers.CharField(required=False, allow_blank=True, default='', max_length=15000)
    instruction = serializers.CharField(required=False, allow_blank=True, default='', max_length=500)
    person1 = serializers.CharField(required=False, allow_blank=True, default='', max_length=100)
    person2 = serializers.CharField(required=False, allow_blank=True, default='', max_length=100)
    voice1 = serializers.CharField(required=False, allow_blank=True, default='', max_length=40)
    voice2 = serializers.CharField(required=False, allow_blank=True, default='', max_length=40)
    length_mode = serializers.ChoiceField(choices=('concise', 'standard'), required=False, default='standard')
    format_mode = serializers.ChoiceField(
        choices=('quick_concept', 'detailed_discussion', 'guided_revision', 'misconception_focus'),
        required=False,
        default='detailed_discussion',
    )


class MultimediaJobSerializer(serializers.ModelSerializer):
    artifact_url = serializers.SerializerMethodField()
    captions_url = serializers.SerializerMethodField()

    class Meta:
        model = MultimediaJob
        fields = (
            'id', 'job_type', 'topic', 'lesson', 'enrollment', 'resource',
            'status', 'execution_backend', 'progress_percent', 'progress_message',
            'current_stage', 'stages_completed', 'artifact_url', 'captions_url',
            'storyboard_data', 'transcript_data', 'chapters_data', 'quality_report',
            'duration_seconds', 'retry_count', 'cancel_requested', 'error_message',
            'created_at', 'updated_at', 'completed_at',
        )
        read_only_fields = fields

    def get_artifact_url(self, obj):
        if not obj.artifact_file:
            return None
        request = self.context.get('request')
        url = obj.artifact_file.url
        return request.build_absolute_uri(url) if request else url

    def get_captions_url(self, obj):
        if not obj.captions_file:
            return None
        request = self.context.get('request')
        url = obj.captions_file.url
        return request.build_absolute_uri(url) if request else url


class GeneratePersonaOptionsSerializer(serializers.Serializer):
    lesson_id = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    text = serializers.CharField(required=False, allow_blank=True, default='', max_length=15000)


class GenerateScenarioOptionsSerializer(serializers.Serializer):
    lesson_id = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    text = serializers.CharField(required=False, allow_blank=True, default='', max_length=15000)
    personas = serializers.DictField(child=serializers.CharField(max_length=100), required=False, allow_null=True)


class GeneratePodcastRequestSerializer(serializers.Serializer):
    lesson_id = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    enrollment_id = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    text = serializers.CharField(required=False, allow_blank=True, default='', max_length=15000)
    instruction = serializers.CharField(required=False, allow_blank=True, default='', max_length=500)
    person1 = serializers.CharField(required=False, allow_blank=True, default='', max_length=100)
    person2 = serializers.CharField(required=False, allow_blank=True, default='', max_length=100)
    voice1 = serializers.CharField(required=False, allow_blank=True, default='', max_length=40)
    voice2 = serializers.CharField(required=False, allow_blank=True, default='', max_length=40)
    length_mode = serializers.ChoiceField(choices=('concise', 'standard'), required=False, default='standard')
    format_mode = serializers.ChoiceField(
        choices=('quick_concept', 'detailed_discussion', 'guided_revision', 'misconception_focus'),
        required=False,
        default='detailed_discussion',
    )
    topic_name = serializers.CharField(required=False, allow_blank=True, default='', max_length=255)
    index_transcript = serializers.BooleanField(required=False, default=False)
