from rest_framework import serializers

from api.models import CodeExecutionTask, CodeSubmission, CodingProblem, CodingTestCase


class CodingTestCaseSerializer(serializers.ModelSerializer):
    class Meta:
        model = CodingTestCase
        fields = ('id', 'input_data', 'expected_output', 'explanation', 'is_hidden', 'weight', 'order')


class CodingProblemSerializer(serializers.ModelSerializer):
    test_cases = serializers.SerializerMethodField()

    class Meta:
        model = CodingProblem
        fields = (
            'id', 'course', 'module', 'lesson', 'concept_slug', 'title', 'problem_statement',
            'starter_code', 'explanation', 'examples', 'oracle_key', 'floating_point_tolerance',
            'language', 'difficulty', 'constraints', 'hints',
            'is_generated', 'is_verified', 'verification_status', 'verification_notes',
            'generation_provider', 'generation_model',
            'created_at', 'updated_at', 'test_cases',
        )

    def get_test_cases(self, obj):
        visible = obj.test_cases.filter(is_hidden=False).order_by('order', 'id')
        return CodingTestCaseSerializer(visible, many=True).data


class GenerateCodingProblemRequestSerializer(serializers.Serializer):
    enrollment_id = serializers.IntegerField(min_value=1)
    module_id = serializers.IntegerField(min_value=1, max_value=50)
    topic_name = serializers.CharField(max_length=255)
    regenerate = serializers.BooleanField(required=False, default=False)


class GenerateSampleCodeRequestSerializer(serializers.Serializer):
    enrollment_id = serializers.IntegerField(min_value=1)
    module_id = serializers.IntegerField(min_value=1, max_value=50)
    topic_name = serializers.CharField(max_length=255)
    regenerate = serializers.BooleanField(required=False, default=False)


class RunSampleCodeRequestSerializer(serializers.Serializer):
    source_code = serializers.CharField(max_length=20000)
    raw_input = serializers.CharField(required=False, allow_blank=True, default='', max_length=4000)


class CreateCodeSubmissionSerializer(serializers.Serializer):
    enrollment_id = serializers.IntegerField(min_value=1)
    problem_id = serializers.IntegerField(min_value=1)
    source_code = serializers.CharField(max_length=20000)
    language = serializers.ChoiceField(
        choices=CodingProblem.Language.choices,
        default=CodingProblem.Language.PYTHON,
    )


class CodeSubmissionSerializer(serializers.ModelSerializer):
    class Meta:
        model = CodeSubmission
        fields = (
            'id', 'user', 'enrollment', 'problem', 'language', 'source_code',
            'status', 'score_percent', 'passed_tests', 'total_tests', 'feedback',
            'error_message', 'submitted_at', 'completed_at',
        )
        read_only_fields = fields


class CodeExecutionTaskSerializer(serializers.ModelSerializer):
    class Meta:
        model = CodeExecutionTask
        fields = (
            'id', 'submission', 'status', 'progress_message',
            'result_data', 'error_message', 'created_at', 'completed_at',
        )
        read_only_fields = fields
