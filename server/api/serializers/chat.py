from rest_framework import serializers

from api.models import ChatHistory


class ChatHistorySerializer(serializers.ModelSerializer):
    class Meta:
        model = ChatHistory
        fields = (
            'id', 'enrollment', 'role', 'content', 'topic_name',
            'tutor_mode', 'rewritten_query', 'citations', 'created_at',
        )
        read_only_fields = fields


class ChatRequestSerializer(serializers.Serializer):
    message = serializers.CharField(min_length=1, max_length=2000)
    enrollment_id = serializers.IntegerField(min_value=1)
    lesson_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    topic_name = serializers.CharField(required=False, allow_blank=True, default='', max_length=255)
    scope = serializers.ChoiceField(choices=['course', 'lesson'], required=False, default='course')
    tutor_mode = serializers.ChoiceField(choices=['explain', 'socratic'], required=False, default='explain')
    difficulty_override = serializers.ChoiceField(
        choices=['auto', 'beginner', 'intermediate', 'advanced'],
        required=False,
        default='auto',
    )
