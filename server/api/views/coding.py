"""Coding lab views using hardened sandbox execution (disabled by default)."""

from django.utils import timezone
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from api.models import (
    ActivityLog,
    CodeExecutionTask,
    CodeSubmission,
    CodingProblem,
    CodingTestCase,
    Enrollment,
    MasteryEvidence,
    Resource,
)
from api.services.concept_service import resolve_or_create_concept
from api.services.mastery_service import record_mastery_evidence
from api.serializers import (
    CodeExecutionTaskSerializer,
    CodeSubmissionSerializer,
    CodingProblemSerializer,
    CreateCodeSubmissionSerializer,
    GenerateCodingProblemRequestSerializer,
    GenerateSampleCodeRequestSerializer,
    ResourceSerializer,
    RunSampleCodeRequestSerializer,
)
from api.services.code_execution_service import (
    CodeRunnerDisabledError,
    CodeRunnerValidationError,
    get_code_execution_service,
)
from api.services.code_problem_service import get_code_problem_service
from api.services.sample_code_service import get_sample_code_service
from api.throttles import AIGenerationRateThrottle, CodeExecutionRateThrottle

from .helpers import ai_error_response, get_or_create_lesson_for_enrollment, get_or_create_module_from_syllabus


class GenerateCodingProblemView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [AIGenerationRateThrottle]

    def post(self, request):
        serializer = GenerateCodingProblemRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        payload = serializer.validated_data

        enrollment = Enrollment.objects.select_related('course').filter(
            pk=payload['enrollment_id'], user=request.user,
        ).first()
        if not enrollment:
            return Response({'error': 'Enrollment not found.'}, status=status.HTTP_404_NOT_FOUND)

        module = get_or_create_module_from_syllabus(enrollment, payload['module_id'])
        if not module:
            return Response({'error': 'Module not found.'}, status=status.HTTP_404_NOT_FOUND)

        topic_name = payload['topic_name']
        lesson, _ = get_or_create_lesson_for_enrollment(enrollment, module, topic_name, content='')

        if not payload['regenerate']:
            existing = CodingProblem.objects.filter(
                lesson=lesson, enrollment=enrollment, language='python', is_quarantined=False,
            ).order_by('-created_at').first()
            if existing:
                return Response(CodingProblemSerializer(existing).data)

        try:
            gen = get_code_problem_service().generate_problem(
                course_name=enrollment.course.title,
                topic_name=topic_name,
                topic_context=lesson.content or '',
                user=request.user,
            )
        except Exception as exc:
            return ai_error_response(exc)

        primary_concept = None
        if gen.concept_tag:
            primary_concept = resolve_or_create_concept(
                gen.concept_tag,
                domain=enrollment.course.category or 'programming',
                difficulty='intermediate' if gen.difficulty == 'intermediate' else ('beginner' if gen.difficulty == 'easy' else 'advanced'),
            )

        problem = CodingProblem.objects.create(
            course=enrollment.course,
            enrollment=enrollment,
            module=module,
            lesson=lesson,
            primary_concept=primary_concept,
            concept_slug=primary_concept.slug if primary_concept else '',
            title=gen.title,
            problem_statement=gen.problem_statement,
            starter_code=gen.starter_code,
            reference_solution=gen.reference_solution,
            explanation=gen.explanation,
            examples=gen.examples,
            oracle_key=gen.oracle_key,
            floating_point_tolerance=gen.floating_point_tolerance,
            language='python',
            difficulty=gen.difficulty,
            constraints=gen.constraints,
            hints=gen.hints,
            is_generated=True,
            is_verified=gen.is_verified,
            verification_status=gen.verification_status,
            verification_notes=gen.verification_notes,
            generation_provider=gen.generation_provider,
            generation_model=gen.generation_model,
        )
        CodingTestCase.objects.bulk_create([
            CodingTestCase(
                problem=problem,
                input_data=t['input_data'],
                expected_output=t['expected_output'],
                explanation=t.get('explanation', ''),
                is_hidden=bool(t['is_hidden']),
                weight=t.get('weight', 1.0),
                order=t['order'],
            )
            for t in [*gen.visible_tests, *gen.hidden_tests]
        ])
        Resource.objects.create(
            lesson=lesson,
            enrollment=enrollment,
            owner=request.user,
            resource_type=Resource.ResourceType.CODE_EXERCISE,
            title=f'{topic_name} - Code Exercise',
            content_json={'coding_problem_id': problem.id, 'language': problem.language},
            is_generated=True,
            generation_provider=gen.generation_provider,
            generation_model=gen.generation_model,
        )
        return Response(CodingProblemSerializer(problem).data, status=status.HTTP_201_CREATED)


class CodingProblemDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, problem_id):
        problem = CodingProblem.objects.select_related('course', 'enrollment').filter(pk=problem_id).first()
        if not problem:
            return Response({'error': 'Coding problem not found.'}, status=status.HTTP_404_NOT_FOUND)
        is_staff = bool(request.user.is_staff or request.user.is_superuser)
        if not is_staff:
            if problem.is_quarantined:
                return Response({'error': 'Access denied.'}, status=status.HTTP_403_FORBIDDEN)
            if problem.enrollment_id is not None:
                if problem.enrollment.user_id != request.user.id:
                    return Response({'error': 'Access denied.'}, status=status.HTTP_403_FORBIDDEN)
            elif not Enrollment.objects.filter(user=request.user, course=problem.course).exists():
                return Response({'error': 'Access denied.'}, status=status.HTTP_403_FORBIDDEN)
        return Response(CodingProblemSerializer(problem).data)


class CreateCodeSubmissionView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [CodeExecutionRateThrottle]

    def post(self, request):
        serializer = CreateCodeSubmissionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        payload = serializer.validated_data

        enrollment = Enrollment.objects.filter(pk=payload['enrollment_id'], user=request.user).first()
        if not enrollment:
            return Response({'error': 'Enrollment not found.'}, status=status.HTTP_404_NOT_FOUND)
        problem = CodingProblem.objects.filter(pk=payload['problem_id']).first()
        if (
            not problem
            or problem.course_id != enrollment.course_id
            or problem.is_quarantined
            or (problem.enrollment_id is not None and problem.enrollment_id != enrollment.id)
        ):
            return Response({'error': 'Coding problem not found for this enrollment.'}, status=status.HTTP_404_NOT_FOUND)

        submission = CodeSubmission.objects.create(
            user=request.user,
            enrollment=enrollment,
            problem=problem,
            language=payload['language'],
            source_code=payload['source_code'],
            status=CodeSubmission.Status.PENDING,
        )
        task = CodeExecutionTask.objects.create(
            submission=submission,
            status=CodeExecutionTask.Status.PENDING,
            progress_message='Queued for sandbox execution',
        )

        try:
            executor = get_code_execution_service()
            if executor.is_available() and problem.verification_status != CodingProblem.VerificationStatus.VERIFIED:
                # PQA-03: Never use unverified AI-generated test cases for authoritative grading.
                submission.status = CodeSubmission.Status.DISABLED
                submission.error_message = (
                    'This coding problem is unverified practice material and cannot be authoritatively graded '
                    'until its reference solution and test cases pass sandbox verification.'
                )
                submission.completed_at = timezone.now()
                submission.save(update_fields=['status', 'error_message', 'completed_at'])
                task.status = CodeExecutionTask.Status.DISABLED
                task.error_message = submission.error_message
                task.progress_message = 'Unverified problem blocked from authoritative grading.'
                task.completed_at = timezone.now()
                task.save(update_fields=['status', 'error_message', 'progress_message', 'completed_at'])
                return Response(
                    {
                        'error': submission.error_message,
                        'verification_status': problem.verification_status,
                        'submission': CodeSubmissionSerializer(submission).data,
                        'task': CodeExecutionTaskSerializer(task).data,
                    },
                    status=status.HTTP_409_CONFLICT,
                )
            tests = list(problem.test_cases.all().order_by('order', 'id'))
            result = executor.run_python_tests(
                source_code=submission.source_code,
                test_cases=tests,
                tolerance=problem.floating_point_tolerance or 1e-4,
            )
        except CodeRunnerDisabledError as exc:
            submission.status = CodeSubmission.Status.DISABLED
            submission.error_message = str(exc)
            submission.completed_at = timezone.now()
            submission.save(update_fields=['status', 'error_message', 'completed_at'])
            task.status = CodeExecutionTask.Status.DISABLED
            task.error_message = str(exc)
            task.progress_message = 'Sandbox runner disabled.'
            task.completed_at = timezone.now()
            task.save(update_fields=['status', 'error_message', 'progress_message', 'completed_at'])
            return Response(
                {
                    'error': str(exc),
                    'submission': CodeSubmissionSerializer(submission).data,
                    'task': CodeExecutionTaskSerializer(task).data,
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        except CodeRunnerValidationError as exc:
            submission.status = CodeSubmission.Status.FAILED
            submission.error_message = str(exc)
            submission.completed_at = timezone.now()
            submission.save(update_fields=['status', 'error_message', 'completed_at'])
            task.status = CodeExecutionTask.Status.FAILED
            task.error_message = str(exc)
            task.completed_at = timezone.now()
            task.save(update_fields=['status', 'error_message', 'completed_at'])
            return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        submission.status = CodeSubmission.Status.COMPLETED
        submission.score_percent = result['score_percent']
        submission.passed_tests = result['passed_tests']
        submission.total_tests = result['total_tests']
        submission.feedback = {'summary': result['feedback'], 'test_results': result['test_results']}
        submission.completed_at = timezone.now()
        submission.save()

        task.status = CodeExecutionTask.Status.COMPLETED
        task.progress_message = 'Execution complete'
        task.result_data = {
            'score_percent': result['score_percent'],
            'passed_tests': result['passed_tests'],
            'total_tests': result['total_tests'],
        }
        task.completed_at = timezone.now()
        task.save()

        # Mastery integration (Phase C): ONLY authoritative Docker-sandbox-verified runs may award mastery!
        if problem.primary_concept is not None and problem.verification_status == CodingProblem.VerificationStatus.VERIFIED:
            outcome = (
                MasteryEvidence.Outcome.CORRECT
                if result['score_percent'] >= 80.0
                else MasteryEvidence.Outcome.INCORRECT
            )
            record_mastery_evidence(
                user=request.user,
                concept=problem.primary_concept,
                source_type=MasteryEvidence.SourceType.TOPIC_QUIZ,
                outcome=outcome,
                difficulty='beginner' if problem.difficulty == 'easy' else ('advanced' if problem.difficulty == 'difficult' else 'intermediate'),
                enrollment=enrollment,
                lesson=problem.lesson,
                idempotency_key=f'code_sub:{submission.id}',
                metadata={'problem_id': problem.id, 'score_percent': result['score_percent']},
            )

        ActivityLog.objects.create(
            user=request.user,
            activity_type=ActivityLog.ActivityType.CODING_SUBMITTED,
            title=f'Submitted solution for {problem.title}',
            description=f"Passed {result['passed_tests']}/{result['total_tests']} tests.",
            metadata={'problem_id': problem.id, 'score_percent': result['score_percent']},
        )
        return Response(
            {
                'submission': CodeSubmissionSerializer(submission).data,
                'task': CodeExecutionTaskSerializer(task).data,
            },
            status=status.HTTP_201_CREATED,
        )


class CodingProblemSubmissionsView(APIView):
    """Returns authenticated learner's submission history for a coding problem."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, problem_id):
        qs = CodeSubmission.objects.filter(problem_id=problem_id, user=request.user).order_by('-submitted_at')[:20]
        return Response({'submissions': CodeSubmissionSerializer(qs, many=True).data})


class CodeExecutionTaskStatusView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, task_id):
        task = CodeExecutionTask.objects.select_related('submission').filter(
            pk=task_id, submission__user=request.user,
        ).first()
        if not task:
            return Response({'error': 'Task not found.'}, status=status.HTTP_404_NOT_FOUND)
        return Response(CodeExecutionTaskSerializer(task).data)


class CodeSubmissionResultView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, submission_id):
        submission = CodeSubmission.objects.filter(pk=submission_id, user=request.user).first()
        if not submission:
            return Response({'error': 'Submission not found.'}, status=status.HTTP_404_NOT_FOUND)
        return Response(CodeSubmissionSerializer(submission).data)


class GenerateSampleCodeView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [AIGenerationRateThrottle]

    def post(self, request):
        serializer = GenerateSampleCodeRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        payload = serializer.validated_data

        enrollment = Enrollment.objects.select_related('course').filter(
            pk=payload['enrollment_id'], user=request.user,
        ).first()
        if not enrollment:
            return Response({'error': 'Enrollment not found.'}, status=status.HTTP_404_NOT_FOUND)

        module = get_or_create_module_from_syllabus(enrollment, payload['module_id'])
        if not module:
            return Response({'error': 'Module not found.'}, status=status.HTTP_404_NOT_FOUND)

        topic_name = payload['topic_name']
        lesson, _ = get_or_create_lesson_for_enrollment(enrollment, module, topic_name, content='')
        if not payload['regenerate']:
            existing = Resource.objects.filter(
                lesson=lesson,
                enrollment=enrollment,
                resource_type=Resource.ResourceType.CODE_EXERCISE,
                title__startswith=f'Sample Code: {topic_name}',
            ).order_by('-created_at').first()
            if existing:
                return Response(ResourceSerializer(existing, context={'request': request}).data)

        try:
            sample = get_sample_code_service().generate_sample(
                course_title=enrollment.course.title,
                topic_name=topic_name,
                topic_content=lesson.content or '',
                user=request.user,
            )
        except Exception as exc:
            return ai_error_response(exc)

        resource = Resource.objects.create(
            lesson=lesson,
            enrollment=enrollment,
            owner=request.user,
            resource_type=Resource.ResourceType.CODE_EXERCISE,
            title=f'Sample Code: {topic_name}',
            content_text=sample['explanation'],
            content_json={
                'mode': 'sample_code',
                'title': sample['title'],
                'explanation': sample['explanation'],
                'language': 'python',
                'starter_code': sample['starter_code'],
                'sample_input': sample['sample_input'],
            },
            is_generated=True,
            generation_provider=sample['generation_provider'],
            generation_model=sample['generation_model'],
        )
        return Response(ResourceSerializer(resource, context={'request': request}).data, status=status.HTTP_201_CREATED)


class RunSampleCodeView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [CodeExecutionRateThrottle]

    def post(self, request):
        serializer = RunSampleCodeRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            result = get_code_execution_service().run_python_sample(
                source_code=serializer.validated_data['source_code'],
                raw_input=serializer.validated_data.get('raw_input', ''),
            )
            return Response(result)
        except CodeRunnerDisabledError as exc:
            return Response({'error': str(exc)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        except CodeRunnerValidationError as exc:
            return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)


class _DisabledInteractiveView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [CodeExecutionRateThrottle]

    def post(self, request):
        return Response(
            {'error': 'Interactive terminal execution is disabled for security. Use single-run sandbox execution when enabled.'},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )


StartInteractiveSampleCodeView = _DisabledInteractiveView
SendInteractiveSampleInputView = _DisabledInteractiveView
StopInteractiveSampleCodeView = _DisabledInteractiveView
