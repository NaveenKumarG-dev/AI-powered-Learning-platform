from rest_framework import serializers

from api.models import Question, QuizAnswer, QuizAttempt


class QuestionSerializer(serializers.ModelSerializer):
    """Admin/staff full question serializer."""

    class Meta:
        model = Question
        fields = (
            'id', 'course', 'module', 'lesson', 'primary_concept', 'concept_slug',
            'question_type', 'difficulty', 'question_text', 'options',
            'correct_answer_index', 'explanation', 'is_generated', 'created_at',
        )
        read_only_fields = ('id', 'created_at')


class LearnerQuestionSerializer(serializers.ModelSerializer):
    """Learner-safe serializer stripping correct answers and explanations."""

    class Meta:
        model = Question
        fields = (
            'id', 'course', 'module', 'lesson', 'concept_slug',
            'question_type', 'difficulty', 'question_text', 'options',
        )


class QuizAnswerSerializer(serializers.ModelSerializer):
    class Meta:
        model = QuizAnswer
        fields = ('id', 'attempt', 'question', 'selected_option_index', 'is_correct', 'response_time_seconds')
        read_only_fields = fields


class QuizAttemptSerializer(serializers.ModelSerializer):
    answers = QuizAnswerSerializer(many=True, read_only=True)

    class Meta:
        model = QuizAttempt
        fields = (
            'id', 'enrollment', 'module', 'lesson', 'attempt_type',
            'score_percent', 'passed', 'pass_threshold', 'diagnosis_confidence',
            'total_questions', 'correct_answers',
            'time_taken_seconds', 'weak_areas', 'started_at', 'completed_at', 'answers',
        )
        # SECURITY: Scores and completion state are strictly server-controlled.
        read_only_fields = fields


class DiagnosticStartRequestSerializer(serializers.Serializer):
    course_id = serializers.IntegerField(min_value=1)


class DiagnosticEvaluateRequestSerializer(serializers.Serializer):
    session_id = serializers.UUIDField()
    answers = serializers.ListField(
        child=serializers.IntegerField(min_value=0, max_value=3),
        min_length=1,
        max_length=20,
    )
    study_method = serializers.ChoiceField(
        choices=['real_world', 'theory_depth', 'project_based', 'custom'],
        default='real_world',
    )
    custom_study_method = serializers.CharField(required=False, allow_blank=True, default='', max_length=600)
    learning_style = serializers.ChoiceField(
        choices=['mindmap', 'videos', 'summary', 'books', 'reels'],
        required=False,
        allow_null=True,
    )

    def validate(self, attrs):
        if attrs['study_method'] == 'custom' and not attrs.get('custom_study_method', '').strip():
            raise serializers.ValidationError({'custom_study_method': 'Required when study_method is custom.'})
        return attrs


class GenerateTopicContentRequestSerializer(serializers.Serializer):
    enrollment_id = serializers.IntegerField(min_value=1)
    module_id = serializers.IntegerField(min_value=1, max_value=50)
    topic_name = serializers.CharField(max_length=255)
    regenerate = serializers.BooleanField(required=False, default=False)


class GenerateTopicQuizRequestSerializer(serializers.Serializer):
    lesson_id = serializers.IntegerField(min_value=1)
    topic_name = serializers.CharField(max_length=255)


class TopicQuizEvaluateRequestSerializer(serializers.Serializer):
    enrollment_id = serializers.IntegerField(min_value=1)
    module_id = serializers.IntegerField(min_value=1, max_value=50)
    lesson_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    quiz_session_id = serializers.UUIDField(required=False, allow_null=True)
    question_ids = serializers.ListField(child=serializers.IntegerField(min_value=1), min_length=1, max_length=20)
    answers = serializers.ListField(child=serializers.CharField(max_length=500), min_length=1, max_length=20)

    def validate(self, attrs):
        if len(attrs['question_ids']) != len(attrs['answers']):
            raise serializers.ValidationError('question_ids and answers must have the same length.')
        if len(set(attrs['question_ids'])) != len(attrs['question_ids']):
            raise serializers.ValidationError('question_ids must not contain duplicates.')
        return attrs


class GenerateTopicMindMapRequestSerializer(serializers.Serializer):
    lesson_id = serializers.IntegerField(min_value=1)
    topic_name = serializers.CharField(max_length=255)


class GenerateRemediationRequestSerializer(serializers.Serializer):
    enrollment_id = serializers.IntegerField(min_value=1)
    lesson_id = serializers.IntegerField(min_value=1)
    topic_name = serializers.CharField(max_length=255)
    weak_areas = serializers.ListField(
        child=serializers.CharField(max_length=400),
        min_length=1,
        max_length=10,
    )


class DynamicScriptBlockSerializer(serializers.Serializer):
    """Discriminated interactive study guide block serializer (PQA-11 v2.0)."""

    type = serializers.ChoiceField(
        choices=['worked_example', 'concept_check', 'hint_step', 'reflection'],
    )
    prompt = serializers.CharField(max_length=400)
    problem = serializers.CharField(required=False, allow_blank=True)
    steps = serializers.ListField(child=serializers.CharField(), required=False)
    takeaway = serializers.CharField(required=False, allow_blank=True)
    question = serializers.CharField(required=False, allow_blank=True)
    options = serializers.ListField(child=serializers.CharField(), required=False)
    correct_answer_index = serializers.IntegerField(min_value=0, max_value=3, required=False)
    explanation = serializers.CharField(required=False, allow_blank=True)
    challenge = serializers.CharField(required=False, allow_blank=True)
    hints = serializers.ListField(child=serializers.CharField(), required=False)
    solution_summary = serializers.CharField(required=False, allow_blank=True)
    guiding_questions = serializers.ListField(child=serializers.CharField(), required=False)
    rubric_hints = serializers.CharField(required=False, allow_blank=True)

    def validate(self, attrs):
        btype = attrs['type']
        if btype == 'worked_example':
            if not attrs.get('problem') or len(attrs.get('steps') or []) < 2:
                raise serializers.ValidationError('worked_example requires problem and >=2 steps.')
        elif btype == 'concept_check':
            if not attrs.get('question') or len(attrs.get('options') or []) != 4 or 'correct_answer_index' not in attrs:
                raise serializers.ValidationError('concept_check requires question, 4 options, and correct_answer_index.')
        elif btype == 'hint_step':
            if not attrs.get('challenge') or len(attrs.get('hints') or []) < 2:
                raise serializers.ValidationError('hint_step requires challenge and >=2 hints.')
        elif btype == 'reflection':
            if len(attrs.get('guiding_questions') or []) < 2:
                raise serializers.ValidationError('reflection requires >=2 guiding_questions.')
        return attrs


class GenerateDynamicScriptRequestSerializer(serializers.Serializer):
    enrollment_id = serializers.IntegerField(min_value=1)
    module_id = serializers.IntegerField(min_value=1, max_value=50)
    topic_name = serializers.CharField(max_length=255)
    regenerate = serializers.BooleanField(required=False, default=False)


class DynamicScriptResponseSerializer(serializers.Serializer):
    lesson_id = serializers.IntegerField()
    schema_version = serializers.CharField(default='2.0')
    title = serializers.CharField()
    overview = serializers.CharField(allow_blank=True, required=False)
    blocks = DynamicScriptBlockSerializer(many=True)
