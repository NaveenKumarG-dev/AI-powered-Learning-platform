from rest_framework import serializers

from api.models import Lesson, VideoTask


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
    topic_name = serializers.CharField(required=False, allow_blank=True, default='', max_length=255)
