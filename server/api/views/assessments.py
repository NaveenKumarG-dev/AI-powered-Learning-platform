"""Server-authoritative diagnostic assessments, content generation, quizzes, mindmaps, and remediation."""

import hashlib
import logging
from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from api.models import (
    ActivityLog,
    Course,
    CourseConcept,
    DiagnosticSession,
    Enrollment,
    LearningRoadmap,
    Lesson,
    MasteryEvidence,
    PersonalizedSyllabus,
    Question,
    QuizAnswer,
    QuizAttempt,
    QuizSession,
    RemediationRecord,
    Resource,
)
from api.serializers import (
    CourseListSerializer,
    DiagnosticEvaluateRequestSerializer,
    DiagnosticStartRequestSerializer,
    DynamicScriptResponseSerializer,
    GenerateDynamicScriptRequestSerializer,
    GenerateRemediationRequestSerializer,
    GenerateTopicContentRequestSerializer,
    GenerateTopicMindMapRequestSerializer,
    GenerateTopicQuizRequestSerializer,
    TopicQuizEvaluateRequestSerializer,
)
from api.services.ai import get_gemini_config
from api.services.ai.rag import index_lesson_content, mark_lesson_index_stale
from api.services.assessment_service import get_assessment_service
from api.services.concept_service import (
    link_lesson_concept,
    resolve_or_create_concept,
    topological_sort_concepts,
)
from api.services.dynamic_script_service import get_dynamic_script_service
from api.services.mastery_service import build_learner_mastery_brief, record_mastery_evidence
from api.services.mindmap_service import MindMapService
from api.services.pre_assessment_service import PreKnowledgeAssessment
from api.services.progression_service import (
    get_mastery_pass_threshold,
    record_lesson_viewed,
    record_skip_ahead,
    record_topic_quiz_result,
)
from api.services.syllabus_service import SyllabusGenerator
from api.throttles import AIGenerationRateThrottle

from .helpers import (
    ai_error_response,
    get_or_create_lesson_for_enrollment,
    get_or_create_module_from_syllabus,
    get_topic_description_from_syllabus,
    parse_positive_int,
    user_has_lesson_access,
)

logger = logging.getLogger(__name__)


class InitialAssessmentView(APIView):
    """Generate diagnostic MCQs, persist answer keys server-side, return sanitized questions."""

    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [AIGenerationRateThrottle]

    def post(self, request):
        serializer = DiagnosticStartRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        course = Course.objects.filter(pk=serializer.validated_data['course_id']).first()
        if not course:
            return Response({'error': 'Course not found.'}, status=status.HTTP_404_NOT_FOUND)

        if not course.is_sub_topic:
            subs = Course.objects.filter(is_sub_topic=True, parent_topic_name=course.title)
            return Response(
                {
                    'error': f"Cannot enroll in '{course.title}' directly.",
                    'message': f"Choose an individual sub-topic under '{course.title}'.",
                    'learnable': False,
                    'suggested_sub_topics': CourseListSerializer(subs, many=True).data,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        svc = PreKnowledgeAssessment()
        try:
            decision = svc.determine_question_count(
                course.title or course.name,
                course.description,
                course.difficulty_level,
                user=request.user,
            )
            qset = svc.generate_questions(
                course.title or course.name,
                course.description,
                course.difficulty_level,
                decision['question_count'],
                user=request.user,
            )
        except Exception as exc:
            return ai_error_response(exc)

        session = DiagnosticSession.objects.create(
            user=request.user,
            course=course,
            questions_data=[q.model_dump() for q in qset.questions],
            question_count_reasoning=decision['reasoning'],
            expires_at=timezone.now() + timedelta(hours=2),
        )

        return Response(
            {
                'session_id': str(session.id),
                'question_count': len(qset.questions),
                'question_count_reasoning': decision['reasoning'],
                'questions': svc.sanitize_for_client(qset),
            },
            status=status.HTTP_200_OK,
        )


class EvaluateAssessmentView(APIView):
    """SECURITY: Grades strictly against server-stored DiagnosticSession (never client questions)."""

    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [AIGenerationRateThrottle]

    def post(self, request):
        serializer = DiagnosticEvaluateRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        payload = serializer.validated_data

        session = (
            DiagnosticSession.objects.select_related('course')
            .filter(pk=payload['session_id'], user=request.user)
            .first()
        )
        if not session:
            return Response({'error': 'Diagnostic session not found.'}, status=status.HTTP_404_NOT_FOUND)
        if session.status != DiagnosticSession.Status.OPEN:
            return Response({'error': 'Diagnostic session already submitted.'}, status=status.HTTP_400_BAD_REQUEST)
        if session.expires_at <= timezone.now():
            session.status = DiagnosticSession.Status.EXPIRED
            session.save(update_fields=['status'])
            return Response({'error': 'Diagnostic session expired.'}, status=status.HTTP_400_BAD_REQUEST)

        course = session.course
        if Enrollment.objects.filter(user=request.user, course=course).exists():
            return Response({'error': 'Already enrolled in this sub-topic.'}, status=status.HTTP_400_BAD_REQUEST)

        pre_svc = PreKnowledgeAssessment()
        try:
            assessment_result = pre_svc.evaluate_assessment(
                session.questions_data,
                payload['answers'],
                course_name=course.title or course.name,
            )
        except ValueError as exc:
            return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        assessment_dict = pre_svc.result_to_dict(assessment_result)
        study_method = payload['study_method']
        custom_study_method = payload.get('custom_study_method', '')

        try:
            mastery_brief = build_learner_mastery_brief(request.user, course)
            course_concepts = [
                cc.concept
                for cc in CourseConcept.objects.filter(course=course).select_related('concept')
            ]
            prereq_order = [c.title for c in topological_sort_concepts(course_concepts)]

            syllabus_wf = SyllabusGenerator().generate_syllabus(
                course_name=course.title or course.name,
                course_description=course.description,
                difficulty=course.difficulty_level,
                study_method=study_method,
                custom_study_method=custom_study_method,
                assessment_result=assessment_dict,
                mastery_brief=mastery_brief,
                prerequisite_order=prereq_order,
                user=request.user,
            )
            syllabus_dict = SyllabusGenerator.syllabus_to_dict(syllabus_wf.value)

            level_map = {'None': 'beginner', 'Basic': 'beginner', 'Intermediate': 'intermediate', 'Advanced': 'advanced'}
            diagnosed_level = level_map.get(assessment_result.knowledge_level, 'beginner')

            study_desc_map = {
                'real_world': 'real-world examples, case studies, and practical applications.',
                'theory_depth': 'deep theoretical foundations, formal definitions, and first principles.',
                'project_based': 'hands-on project building with concrete milestones.',
                'custom': f'learner-defined preference: {custom_study_method[:300]}',
            }
            ai_system_prompt = get_assessment_service().generate_personalized_system_prompt(
                course_title=course.title or course.name,
                diagnosed_level=diagnosed_level,
                study_method=study_method,
                study_desc=study_desc_map[study_method],
                user=request.user,
            )
        except Exception as exc:
            return ai_error_response(exc)

        learning_style = payload.get('learning_style') or {
            'beginner': 'videos',
            'intermediate': 'summary',
            'advanced': 'mindmap',
        }.get(diagnosed_level, 'summary')

        cfg = get_gemini_config()
        with transaction.atomic():
            session.status = DiagnosticSession.Status.SUBMITTED
            session.submitted_at = timezone.now()
            session.scoring_metadata = {
                'scoring_method': assessment_result.scoring_method,
                'raw_answered_percentage': assessment_result.raw_answered_percentage,
                'weighted_score_percentage': assessment_result.weighted_score_percentage,
                'diagnosis_confidence': assessment_result.diagnosis_confidence,
                'contradiction_detected': assessment_result.contradiction_detected,
            }
            session.save(update_fields=['status', 'submitted_at', 'scoring_metadata'])

            enrollment = Enrollment.objects.create(
                user=request.user,
                course=course,
                diagnosed_level=diagnosed_level,
                learning_style_override=learning_style,
                study_method_preference=study_method,
                custom_study_method=custom_study_method,
                ai_system_prompt=ai_system_prompt,
                assessment_questions_count=len(session.questions_data),
                status=Enrollment.Status.ACTIVE,
            )
            roadmap_data = {
                'topics': [
                    {
                        'topic_name': mod.get('module_name', ''),
                        'level': diagnosed_level,
                        'description': mod.get('module_description', ''),
                    }
                    for mod in syllabus_dict.get('modules', [])
                ]
            }
            LearningRoadmap.objects.create(
                enrollment=enrollment,
                roadmap_data=roadmap_data,
                generated_by_model=cfg.default_model,
                is_active=True,
                version=1,
            )
            PersonalizedSyllabus.objects.create(
                enrollment=enrollment,
                syllabus_data=syllabus_dict,
                generated_by_model=cfg.default_model,
                review_status=syllabus_wf.review_status,
                prompt_version=cfg.prompt_version,
            )
            diag_attempt = QuizAttempt.objects.create(
                enrollment=enrollment,
                attempt_type=QuizAttempt.AttemptType.DIAGNOSTIC,
                score_percent=assessment_result.knowledge_percentage,
                passed=True,
                pass_threshold=0,
                diagnosis_confidence=assessment_result.diagnosis_confidence,
                correct_answers=assessment_result.correct_answers,
                total_questions=assessment_result.total_questions,
                weak_areas=assessment_result.weak_topics,
                completed_at=timezone.now(),
            )
            # Phase B (PQA-16): Initialize concept-level mastery from diagnostic evidence.
            for idx, (qdata, ans_idx) in enumerate(zip(session.questions_data, payload['answers'], strict=True)):
                topic_label = str(qdata.get('topic') or course.title or 'General')
                concept = resolve_or_create_concept(
                    topic_label,
                    domain=course.category or 'other',
                    difficulty=str(qdata.get('difficulty_hint') or 'beginner').lower(),
                )
                CourseConcept.objects.get_or_create(
                    course=course, concept=concept, defaults={'order': idx + 1, 'is_core': True},
                )
                if ans_idx == 3:
                    outcome = MasteryEvidence.Outcome.UNCERTAIN
                elif ans_idx == int(qdata.get('correct_answer_index', -1)):
                    outcome = MasteryEvidence.Outcome.CORRECT
                else:
                    outcome = MasteryEvidence.Outcome.INCORRECT
                record_mastery_evidence(
                    user=request.user,
                    concept=concept,
                    source_type=MasteryEvidence.SourceType.DIAGNOSTIC,
                    outcome=outcome,
                    difficulty=str(qdata.get('difficulty_hint') or 'beginner').lower(),
                    enrollment=enrollment,
                    quiz_attempt=diag_attempt,
                    idempotency_key=f'diag:{session.id}:idx:{idx}',
                    metadata={'topic': topic_label},
                )
            ActivityLog.objects.create(
                user=request.user,
                activity_type=ActivityLog.ActivityType.COURSE_STARTED,
                title=f'Started {course.title}',
                description=(
                    f'Completed diagnostic assessment ({assessment_result.knowledge_level}, '
                    f'confidence: {assessment_result.diagnosis_confidence}).'
                ),
                metadata={
                    'course_id': course.id,
                    'knowledge_level': assessment_result.knowledge_level,
                    'diagnosis_confidence': assessment_result.diagnosis_confidence,
                    'review_status': syllabus_wf.review_status,
                },
            )

        return Response(
            {
                'enrollment_id': enrollment.id,
                'assessment_result': assessment_dict,
                'syllabus': syllabus_dict,
                'roadmap': roadmap_data,
                'review_status': syllabus_wf.review_status,
                'message': 'Enrollment created successfully with personalized syllabus.',
            },
            status=status.HTTP_201_CREATED,
        )


class GetSyllabusView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, enrollment_id):
        enrollment = Enrollment.objects.select_related('course').filter(pk=enrollment_id, user=request.user).first()
        if not enrollment:
            return Response({'error': 'Enrollment not found.'}, status=status.HTTP_404_NOT_FOUND)
        syllabus = PersonalizedSyllabus.objects.filter(enrollment=enrollment).first()
        if not syllabus:
            return Response({'error': 'No syllabus found for this enrollment.'}, status=status.HTTP_404_NOT_FOUND)
        return Response({
            'enrollment_id': enrollment.id,
            'course_name': enrollment.course.title,
            'syllabus': syllabus.syllabus_data,
            'generated_by_model': syllabus.generated_by_model,
            'review_status': syllabus.review_status,
            'prompt_version': syllabus.prompt_version,
            'total_modules': syllabus.total_modules,
            'total_topics': syllabus.total_topics,
            'created_at': syllabus.created_at,
        })


class GenerateTopicContentView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [AIGenerationRateThrottle]

    def get(self, request):
        """Read-only hydration of cached lesson notes, remediation notes, and mastery state (0 LLM calls)."""
        enrollment_id, err = parse_positive_int(request.query_params.get('enrollment_id'), 'enrollment_id')
        if err:
            return err
        module_order, err = parse_positive_int(request.query_params.get('module_id'), 'module_id')
        if err:
            return err
        topic_name = (request.query_params.get('topic_name') or '').strip()
        if not topic_name:
            return Response(
                {'error': 'enrollment_id, module_id, and topic_name are required.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        enrollment = Enrollment.objects.select_related('course').filter(
            pk=enrollment_id, user=request.user,
        ).first()
        if not enrollment:
            return Response({'error': 'Enrollment not found.'}, status=status.HTTP_404_NOT_FOUND)

        module = get_or_create_module_from_syllabus(enrollment, module_order)
        if not module:
            return Response({'exists': False}, status=status.HTTP_200_OK)

        lesson = Lesson.objects.filter(
            module=module, enrollment=enrollment, title=topic_name, is_quarantined=False,
        ).exclude(content='').first()
        if not lesson:
            return Response({'exists': False}, status=status.HTTP_200_OK)

        lp = record_lesson_viewed(enrollment, lesson)
        latest_notes = Resource.objects.filter(
            lesson=lesson,
            enrollment=enrollment,
            resource_type=Resource.ResourceType.NOTES,
            is_quarantined=False,
        ).order_by('-created_at').first()
        remediation_resources = list(
            Resource.objects.filter(
                lesson=lesson,
                enrollment=enrollment,
                resource_type=Resource.ResourceType.REMEDIATION,
                is_quarantined=False,
            ).order_by('-created_at')[:5]
        )
        remediation_notes = []
        for r in remediation_resources:
            if isinstance(r.content_json, dict) and isinstance(r.content_json.get('remediation_notes'), list):
                remediation_notes.extend(r.content_json['remediation_notes'])

        return Response({
            'exists': True,
            'cached': True,
            'lesson_id': lesson.id,
            'content': lesson.content,
            'review_status': (latest_notes.content_json or {}).get('review_status', '') if latest_notes else '',
            'review_feedback': (latest_notes.content_json or {}).get('review_feedback', '') if latest_notes else '',
            'remediation_notes': remediation_notes,
            'lesson_progress': {
                'status': lp.status,
                'mastery_state': lp.mastery_state,
                'is_completed': lp.is_completed,
                'best_quiz_score': float(lp.best_quiz_score) if lp.best_quiz_score is not None else None,
                'attempts_count': lp.attempts_count,
                'skip_acknowledged': lp.skip_acknowledged,
            },
        })

    def post(self, request):
        serializer = GenerateTopicContentRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        payload = serializer.validated_data

        enrollment = Enrollment.objects.select_related('course').filter(
            pk=payload['enrollment_id'], user=request.user,
        ).first()
        if not enrollment:
            return Response({'error': 'Enrollment not found.'}, status=status.HTTP_404_NOT_FOUND)

        module = get_or_create_module_from_syllabus(enrollment, payload['module_id'])
        if not module:
            return Response({'error': 'Module not found in syllabus.'}, status=status.HTTP_404_NOT_FOUND)

        topic_name = payload['topic_name']
        if not payload['regenerate']:
            existing = Lesson.objects.filter(
                module=module, enrollment=enrollment, title=topic_name, is_quarantined=False,
            ).exclude(content='').first()
            if existing:
                lp = record_lesson_viewed(enrollment, existing)
                latest_notes = Resource.objects.filter(
                    lesson=existing,
                    enrollment=enrollment,
                    resource_type=Resource.ResourceType.NOTES,
                    is_quarantined=False,
                ).order_by('-created_at').first()
                return Response({
                    'lesson_id': existing.id,
                    'content': existing.content,
                    'review_status': (latest_notes.content_json or {}).get('review_status', '') if latest_notes else '',
                    'review_feedback': (latest_notes.content_json or {}).get('review_feedback', '') if latest_notes else '',
                    'cached': True,
                    'lesson_progress': {
                        'status': lp.status,
                        'mastery_state': lp.mastery_state,
                        'is_completed': lp.is_completed,
                        'best_quiz_score': float(lp.best_quiz_score) if lp.best_quiz_score is not None else None,
                        'attempts_count': lp.attempts_count,
                        'skip_acknowledged': lp.skip_acknowledged,
                    },
                })

        topic_desc = get_topic_description_from_syllabus(enrollment, payload['module_id'], topic_name)
        mastery_brief = build_learner_mastery_brief(request.user, enrollment.course)
        try:
            wf = get_assessment_service().generate_topic_content(
                enrollment.course.title,
                topic_name,
                # PQA-13: Use actual study_method_preference instead of learning_style_override ('videos'/'summary').
                enrollment.study_method_preference or 'real_world',
                topic_desc,
                system_prompt=enrollment.ai_system_prompt or None,
                mastery_brief=mastery_brief['prompt_summary'],
                user=request.user,
            )
        except Exception as exc:
            return ai_error_response(exc)

        cfg = get_gemini_config()
        lesson, created = get_or_create_lesson_for_enrollment(enrollment, module, topic_name, content=wf.value)
        if not created:
            lesson.content = wf.value
            lesson.enrollment = enrollment
            lesson.is_quarantined = False
            lesson.save(update_fields=['content', 'enrollment', 'is_quarantined', 'updated_at'])
            mark_lesson_index_stale(lesson)
        link_lesson_concept(lesson, topic_name, difficulty=module.difficulty_level)

        notes_count = Resource.objects.filter(
            lesson=lesson, enrollment=enrollment, resource_type=Resource.ResourceType.NOTES,
        ).count()
        Resource.objects.create(
            lesson=lesson,
            enrollment=enrollment,
            owner=request.user,
            resource_type=Resource.ResourceType.NOTES,
            title=f'{topic_name} - Notes #{notes_count + 1}',
            content_text=wf.value,
            content_json={
                'version': notes_count + 1,
                'review_status': wf.review_status,
                'review_feedback': wf.feedback,
                'reviewed_chunks': wf.reviewed_chunks,
                'reviewed_chars': wf.reviewed_chars,
            },
            is_generated=True,
            generation_provider=cfg.provider,
            generation_model=cfg.default_model,
        )

        # Track study view (NOT completion/mastery!)
        lp = record_lesson_viewed(enrollment, lesson)

        # Best-effort RAG indexing into MySQL DocumentChunk (log explicitly instead of silent pass!)
        rag_indexed = True
        try:
            index_lesson_content(lesson, user=request.user)
        except Exception as exc:
            rag_indexed = False
            logger.warning(
                'RAG indexing failed for lesson_id=%s (%s)', lesson.id, exc.__class__.__name__,
            )

        return Response({
            'lesson_id': lesson.id,
            'content': wf.value,
            'review_status': wf.review_status,
            'review_feedback': wf.feedback,
            'reviewed_chunks': wf.reviewed_chunks,
            'reviewed_chars': wf.reviewed_chars,
            'rag_indexed': rag_indexed,
            'cached': False,
            'lesson_progress': {
                'status': lp.status,
                'mastery_state': lp.mastery_state,
                'is_completed': lp.is_completed,
                'best_quiz_score': float(lp.best_quiz_score) if lp.best_quiz_score is not None else None,
                'attempts_count': lp.attempts_count,
                'skip_acknowledged': lp.skip_acknowledged,
            },
        })


class GenerateDynamicScriptView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [AIGenerationRateThrottle]

    def post(self, request):
        serializer = GenerateDynamicScriptRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        payload = serializer.validated_data

        enrollment = Enrollment.objects.select_related('course').filter(
            pk=payload['enrollment_id'], user=request.user,
        ).first()
        if not enrollment:
            return Response({'error': 'Enrollment not found.'}, status=status.HTTP_404_NOT_FOUND)

        module = get_or_create_module_from_syllabus(enrollment, payload['module_id'])
        if not module:
            return Response({'error': 'Module not found in syllabus.'}, status=status.HTTP_404_NOT_FOUND)

        topic_name = payload['topic_name']
        lesson, _ = get_or_create_lesson_for_enrollment(enrollment, module, topic_name, content='')

        if not payload['regenerate']:
            existing = Resource.objects.filter(
                lesson=lesson,
                enrollment=enrollment,
                resource_type=Resource.ResourceType.VIDEO_SCRIPT,
                title__startswith=f'Dynamic Script: {topic_name}',
                is_quarantined=False,
            ).order_by('-created_at').first()
            if existing and isinstance(existing.content_json, dict) and existing.content_json.get('schema_version') == '2.0':
                cached = {
                    'lesson_id': lesson.id,
                    'schema_version': '2.0',
                    'title': existing.content_json.get('title', topic_name),
                    'overview': existing.content_json.get('overview', ''),
                    'blocks': existing.content_json.get('blocks', []),
                }
                rs = DynamicScriptResponseSerializer(data=cached)
                rs.is_valid(raise_exception=True)
                return Response(rs.validated_data)

        topic_desc = get_topic_description_from_syllabus(enrollment, payload['module_id'], topic_name)
        mastery_brief = build_learner_mastery_brief(request.user, enrollment.course)
        try:
            script = get_dynamic_script_service().generate_script(
                course_title=enrollment.course.title,
                topic_name=topic_name,
                topic_description=topic_desc,
                lesson_content=lesson.content or '',
                system_prompt=enrollment.ai_system_prompt or None,
                mastery_brief=mastery_brief['prompt_summary'],
                user=request.user,
            )
        except Exception as exc:
            return ai_error_response(exc)

        response_data = {
            'lesson_id': lesson.id,
            'schema_version': script.get('schema_version', '2.0'),
            'title': script['title'],
            'overview': script.get('overview', ''),
            'blocks': script['blocks'],
        }
        rs = DynamicScriptResponseSerializer(data=response_data)
        rs.is_valid(raise_exception=True)

        Resource.objects.create(
            lesson=lesson,
            enrollment=enrollment,
            owner=request.user,
            resource_type=Resource.ResourceType.VIDEO_SCRIPT,
            title=f'Dynamic Script: {topic_name}',
            content_text=response_data['overview'],
            content_json=response_data,
            is_generated=True,
            generation_provider='google_gemini',
            generation_model=script.get('generation_model', ''),
        )
        return Response(rs.validated_data)


class GenerateTopicQuizView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [AIGenerationRateThrottle]

    def post(self, request):
        serializer = GenerateTopicQuizRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        lesson = Lesson.objects.select_related('module__course').filter(
            pk=serializer.validated_data['lesson_id'],
        ).first()
        if not lesson or not user_has_lesson_access(request.user, lesson):
            return Response({'error': 'Lesson not found.'}, status=status.HTTP_404_NOT_FOUND)
        if not lesson.content:
            return Response(
                {'error': 'Lesson content not found. Generate content first.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        mastery_brief = build_learner_mastery_brief(request.user, lesson.module.course)
        try:
            quiz = get_assessment_service().generate_topic_quiz(
                serializer.validated_data['topic_name'],
                lesson.content,
                mastery_brief=mastery_brief['prompt_summary'],
                user=request.user,
            )
        except Exception as exc:
            return ai_error_response(exc)

        default_concept = link_lesson_concept(lesson, serializer.validated_data['topic_name'], difficulty=lesson.module.difficulty_level)
        enrollment = None
        if lesson.enrollment_id:
            enrollment = Enrollment.objects.filter(pk=lesson.enrollment_id, user=request.user).first()
        else:
            enrollment = Enrollment.objects.filter(course=lesson.module.course, user=request.user).first()
        if not enrollment and not (request.user.is_staff or request.user.is_superuser):
            return Response({'error': 'Enrollment required to generate topic quiz.'}, status=status.HTTP_403_FORBIDDEN)

        saved = []
        for q in quiz.questions:
            c_obj = (
                resolve_or_create_concept(q.concept_tag, domain=lesson.module.course.category or 'other', difficulty=lesson.module.difficulty_level)
                if q.concept_tag.strip()
                else default_concept
            )
            CourseConcept.objects.get_or_create(
                course=lesson.module.course,
                concept=c_obj,
                defaults={'order': CourseConcept.objects.filter(course=lesson.module.course).count() + 1, 'is_core': False},
            )
            saved.append(
                Question.objects.create(
                    course=lesson.module.course,
                    enrollment=enrollment,
                    module=lesson.module,
                    lesson=lesson,
                    primary_concept=c_obj,
                    concept_slug=c_obj.slug,
                    question_type=Question.QuestionType.TOPIC_QUIZ,
                    difficulty=Question.Difficulty.INTERMEDIATE,
                    question_text=q.question,
                    options=q.options,
                    correct_answer_index=q.correct_answer_index,
                    explanation=q.explanation,
                    is_generated=True,
                    is_quarantined=False,
                )
            )
        # IND-02: Bind issued questions to a single-use server-side QuizSession!
        quiz_session = None
        if enrollment is not None:
            quiz_session = QuizSession.objects.create(
                user=request.user,
                enrollment=enrollment,
                module=lesson.module,
                lesson=lesson,
                session_type=QuizSession.SessionType.TOPIC_QUIZ,
                question_ids=[dbq.id for dbq in saved],
                expires_at=timezone.now() + timedelta(hours=2),
            )
        # SECURITY: Never return correct_answer_index or explanation before submission.
        return Response({
            'quiz_session_id': str(quiz_session.id) if quiz_session else None,
            'questions': [
                {
                    'id': dbq.id,
                    'question': dbq.question_text,
                    'options': dbq.options,
                    'concept_slug': dbq.concept_slug,
                }
                for dbq in saved
            ]
        })


class GenerateTopicMindMapView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [AIGenerationRateThrottle]

    def post(self, request):
        serializer = GenerateTopicMindMapRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        lesson = Lesson.objects.select_related('module__course').filter(
            pk=serializer.validated_data['lesson_id'],
        ).first()
        if not lesson or not user_has_lesson_access(request.user, lesson):
            return Response({'error': 'Lesson not found.'}, status=status.HTTP_404_NOT_FOUND)
        if not lesson.content:
            return Response({'error': 'Lesson content not found.'}, status=status.HTTP_400_BAD_REQUEST)

        topic_name = serializer.validated_data['topic_name']
        try:
            mindmap = MindMapService.generate_topic_mindmap(topic_name, lesson.content, user=request.user)
        except Exception as exc:
            return ai_error_response(exc)

        Resource.objects.update_or_create(
            lesson=lesson,
            enrollment=lesson.enrollment,
            owner=request.user,
            resource_type=Resource.ResourceType.MINDMAP,
            title=f'Mind Map: {topic_name}',
            defaults={'content_json': mindmap, 'is_generated': True, 'generation_provider': 'google_gemini', 'is_quarantined': False},
        )
        ActivityLog.objects.create(
            user=request.user,
            activity_type=ActivityLog.ActivityType.MINDMAP_GENERATED,
            title=f'Mind Map generated for {topic_name}',
            description=f'Topic mind map generated for {topic_name}.',
            metadata={'lesson_id': lesson.id},
        )
        return Response(mindmap)


class EvaluateTopicQuizView(APIView):
    """IND-02: Server-authoritative QuizSession validation — blocks cross-lesson, wrong-type, & replay bypass."""

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        from django.db.models import Q

        serializer = TopicQuizEvaluateRequestSerializer(data=request.data)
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

        lesson = None
        if payload.get('lesson_id'):
            lesson = (
                Lesson.objects.select_related('module')
                .filter(pk=payload['lesson_id'], module=module, is_quarantined=False)
                .filter(Q(enrollment=enrollment) | Q(enrollment__isnull=True, module__enrollment__isnull=True))
                .first()
            )
            if not lesson:
                return Response({'error': 'Lesson not found for this module and enrollment.'}, status=status.HTTP_400_BAD_REQUEST)

        question_ids = payload['question_ids']
        answers = payload['answers']
        raw_session_id = request.data.get('quiz_session_id')

        with transaction.atomic():
            quiz_session = None
            if raw_session_id:
                quiz_session = (
                    QuizSession.objects.select_for_update()
                    .filter(
                        pk=raw_session_id,
                        user=request.user,
                        enrollment=enrollment,
                        session_type=QuizSession.SessionType.TOPIC_QUIZ,
                    )
                    .first()
                )
                if not quiz_session:
                    return Response({'error': 'Quiz session not found for this enrollment.'}, status=status.HTTP_404_NOT_FOUND)
                if quiz_session.status != QuizSession.Status.OPEN:
                    return Response({'error': 'Quiz session has already been submitted.'}, status=status.HTTP_400_BAD_REQUEST)
                if quiz_session.expires_at <= timezone.now():
                    quiz_session.status = QuizSession.Status.EXPIRED
                    quiz_session.save(update_fields=['status'])
                    return Response({'error': 'Quiz session has expired. Generate a fresh quiz to retry.'}, status=status.HTTP_400_BAD_REQUEST)
                if quiz_session.module_id and quiz_session.module_id != module.id:
                    return Response({'error': 'Quiz session does not match this module.'}, status=status.HTTP_400_BAD_REQUEST)
                if lesson is not None and quiz_session.lesson_id and quiz_session.lesson_id != lesson.id:
                    return Response({'error': 'Quiz session does not match this lesson.'}, status=status.HTTP_400_BAD_REQUEST)
                if sorted(quiz_session.question_ids or []) != sorted(question_ids):
                    return Response({'error': 'Submitted questions do not match the issued quiz session.'}, status=status.HTTP_400_BAD_REQUEST)
            else:
                # Strict fallback for callers without quiz_session_id: require an exact OPEN session or
                # match ONLY unsubmitted TOPIC_QUIZ questions belonging to THIS lesson + enrollment.
                candidate_qs = Question.objects.select_for_update().filter(
                    id__in=question_ids,
                    course=enrollment.course,
                    module=module,
                    question_type=Question.QuestionType.TOPIC_QUIZ,
                    is_quarantined=False,
                ).filter(Q(enrollment=enrollment) | Q(enrollment__isnull=True))
                if lesson is not None:
                    candidate_qs = candidate_qs.filter(lesson=lesson)
                if candidate_qs.count() != len(question_ids):
                    return Response(
                        {'error': 'One or more question IDs are invalid for this lesson, module, or quiz type.'},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                # Block replaying questions already answered in a completed TOPIC_QUIZ attempt!
                already_answered = QuizAnswer.objects.filter(
                    attempt__enrollment=enrollment,
                    attempt__attempt_type=QuizAttempt.AttemptType.TOPIC_QUIZ,
                    question_id__in=question_ids,
                ).exists()
                if already_answered:
                    return Response(
                        {'error': 'These quiz questions have already been submitted. Generate a fresh quiz attempt to retry.'},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

            q_qs = Question.objects.filter(
                id__in=question_ids,
                course=enrollment.course,
                module=module,
                question_type=Question.QuestionType.TOPIC_QUIZ,
                is_quarantined=False,
            ).filter(Q(enrollment=enrollment) | Q(enrollment__isnull=True))
            if lesson is not None:
                q_qs = q_qs.filter(lesson=lesson)
            q_map = {q.id: q for q in q_qs}
            if len(q_map) != len(question_ids):
                return Response(
                    {'error': 'One or more question IDs are invalid for this lesson, module, or quiz type.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            correct_count = 0
            weak_areas: list[str] = []
            records: list[tuple[Question, int | None, bool]] = []

            for qid, raw_answer in zip(question_ids, answers, strict=True):
                q = q_map[qid]
                if not q.options or not (0 <= q.correct_answer_index < len(q.options)):
                    continue
                correct_text = q.options[q.correct_answer_index]
                is_correct = raw_answer.strip().upper() == correct_text.strip().upper()
                if is_correct:
                    correct_count += 1
                else:
                    weak_areas.append(q.question_text)

                sel_idx = next(
                    (i for i, opt in enumerate(q.options) if opt.strip().upper() == raw_answer.strip().upper()),
                    None,
                )
                records.append((q, sel_idx, is_correct))

            total = len(question_ids)
            score_percent = round((correct_count / total) * 100) if total else 0
            pass_threshold = get_mastery_pass_threshold()
            passed = score_percent >= pass_threshold

            if quiz_session is not None:
                quiz_session.status = QuizSession.Status.SUBMITTED
                quiz_session.submitted_at = timezone.now()
                quiz_session.save(update_fields=['status', 'submitted_at'])

            attempt = QuizAttempt.objects.create(
                enrollment=enrollment,
                quiz_session=quiz_session,
                module=module,
                lesson=lesson,
                attempt_type=QuizAttempt.AttemptType.TOPIC_QUIZ,
                score_percent=score_percent,
                passed=passed,
                pass_threshold=pass_threshold,
                total_questions=total,
                correct_answers=correct_count,
                weak_areas=weak_areas,
                completed_at=timezone.now(),
            )
            QuizAnswer.objects.bulk_create([
                QuizAnswer(attempt=attempt, question=q, selected_option_index=sel_idx, is_correct=is_c)
                for q, sel_idx, is_c in records
            ])
            # Phase B (PQA-16): Update concept-level mastery deterministically from quiz evidence.
            concept_updates = []
            fallback_concept = link_lesson_concept(lesson, lesson.title, difficulty=module.difficulty_level) if lesson else None
            for q, sel_idx, is_c in records:
                target_concept = q.primary_concept or fallback_concept
                if target_concept is None:
                    continue
                outcome = (
                    MasteryEvidence.Outcome.CORRECT if is_c
                    else (MasteryEvidence.Outcome.UNANSWERED if sel_idx is None else MasteryEvidence.Outcome.INCORRECT)
                )
                _, mastery, _ = record_mastery_evidence(
                    user=request.user,
                    concept=target_concept,
                    source_type=MasteryEvidence.SourceType.TOPIC_QUIZ,
                    outcome=outcome,
                    difficulty=q.difficulty,
                    enrollment=enrollment,
                    lesson=lesson,
                    quiz_attempt=attempt,
                    question=q,
                    idempotency_key=f'quiz:{attempt.id}:q:{q.id}',
                )
                concept_updates.append({
                    'concept_slug': target_concept.slug,
                    'title': target_concept.title,
                    'state': mastery.state,
                    'mastery_score': float(mastery.mastery_score),
                    'confidence': float(mastery.confidence),
                })

            # PQA-01: Mastery gating — failed quizzes NEVER mark lessons/modules mastered or unlock next module.
            prog = record_topic_quiz_result(
                enrollment=enrollment,
                module=module,
                lesson=lesson,
                score_percent=score_percent,
                total_questions=total,
                correct_count=correct_count,
                weak_areas=weak_areas,
                threshold=pass_threshold,
            )

        evaluation = {
            'attempt_id': attempt.id,
            'score': f'{correct_count}/{total}',
            'correct_count': correct_count,
            'total_questions': total,
            'score_percent': score_percent,
            'passed': prog['passed'],
            'pass_threshold': prog['pass_threshold'],
            'mastery_state': prog['mastery_state'],
            'lesson_status': prog['lesson_status'],
            'module_status': prog['module_status'],
            'module_completed': prog['module_completed'],
            'next_module_unlocked': prog['next_module_unlocked'],
            'overall_progress': prog['overall_progress'],
            'attempts_count': prog['attempts_count'],
            'best_quiz_score': prog['best_quiz_score'],
            'achievements_awarded': prog['achievements_awarded'],
            'concept_updates': concept_updates,
            'weak_areas': weak_areas,
        }
        return Response({'evaluation': evaluation, 'progress_updated': True})


class SkipTopicView(APIView):
    """Explicit skip-ahead action clearly separated from mastery (PQA-01)."""

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        enrollment_id = request.data.get('enrollment_id')
        lesson_id = request.data.get('lesson_id')
        if not enrollment_id or not lesson_id:
            return Response(
                {'error': 'enrollment_id and lesson_id are required.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        enrollment = Enrollment.objects.select_related('course').filter(
            pk=enrollment_id, user=request.user,
        ).first()
        if not enrollment:
            return Response({'error': 'Enrollment not found.'}, status=status.HTTP_404_NOT_FOUND)
        from django.db.models import Q

        lesson = (
            Lesson.objects.select_related('module')
            .filter(pk=lesson_id, module__course=enrollment.course, is_quarantined=False)
            .filter(Q(enrollment=enrollment) | Q(enrollment__isnull=True, module__enrollment__isnull=True))
            .first()
        )
        if not lesson:
            return Response({'error': 'Lesson not found.'}, status=status.HTTP_404_NOT_FOUND)

        lp = record_skip_ahead(enrollment, lesson)
        return Response({
            'lesson_id': lesson.id,
            'status': lp.status,
            'mastery_state': lp.mastery_state,
            'is_completed': lp.is_completed,
            'skip_acknowledged': lp.skip_acknowledged,
        })


class GenerateRemediationContentView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [AIGenerationRateThrottle]

    def post(self, request):
        serializer = GenerateRemediationRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        payload = serializer.validated_data

        enrollment = Enrollment.objects.select_related('course').filter(
            pk=payload['enrollment_id'], user=request.user,
        ).first()
        if not enrollment:
            return Response({'error': 'Enrollment not found.'}, status=status.HTTP_404_NOT_FOUND)

        from django.db.models import Q

        lesson = (
            Lesson.objects.select_related('module')
            .filter(pk=payload['lesson_id'], module__course=enrollment.course, is_quarantined=False)
            .filter(Q(enrollment=enrollment) | Q(enrollment__isnull=True, module__enrollment__isnull=True))
            .first()
        )
        if not lesson:
            return Response({'error': 'Lesson not found.'}, status=status.HTTP_404_NOT_FOUND)

        normalized_weak = sorted({w.strip().lower() for w in payload['weak_areas'] if w.strip()})
        dedup_hash = hashlib.sha256(f"{enrollment.id}:{lesson.id}:{'|'.join(normalized_weak)}".encode('utf-8')).hexdigest()

        # Deduplicate open remediation plans for identical weak areas (prevents duplicate Gemini calls!).
        existing_rec = RemediationRecord.objects.filter(
            user=request.user,
            enrollment=enrollment,
            lesson=lesson,
            dedup_hash=dedup_hash,
            status__in=[RemediationRecord.Status.OPEN, RemediationRecord.Status.PRACTICING],
        ).first()
        if existing_rec and not request.data.get('regenerate'):
            follow_qs = Question.objects.filter(id__in=(existing_rec.follow_up_question_ids or []))
            return Response({
                'remediation_record_id': existing_rec.id,
                'remediation_notes': [
                    {
                        'sub_topic': existing_rec.concept.title if existing_rec.concept else payload['topic_name'],
                        'content': existing_rec.alternative_explanation,
                        'worked_example': existing_rec.worked_example,
                        'likely_misconception': existing_rec.likely_misconception,
                        'uncertainty_note': existing_rec.uncertainty_note,
                    }
                ],
                'follow_up_questions': [
                    {'id': q.id, 'question': q.question_text, 'options': q.options, 'concept_slug': q.concept_slug}
                    for q in follow_qs
                ],
                'cached': True,
                'review_status': 'approved',
            })

        mastery_brief = build_learner_mastery_brief(request.user, enrollment.course)
        try:
            wf = get_assessment_service().generate_remediation_content(
                enrollment.course.title,
                payload['topic_name'],
                payload['weak_areas'],
                lesson.content or '',
                system_prompt=enrollment.ai_system_prompt or None,
                mastery_brief=mastery_brief['prompt_summary'],
                user=request.user,
            )
        except Exception as exc:
            return ai_error_response(exc)

        cfg = get_gemini_config()
        data = wf.value.model_dump()
        data['review_status'] = wf.review_status
        data['review_feedback'] = wf.feedback

        lesson_concept = link_lesson_concept(lesson, payload['topic_name'], difficulty=lesson.module.difficulty_level)
        # Persist follow-up practice questions server-side (strip answer keys before browser response!)
        saved_follow_ups = []
        for fq in wf.value.follow_up_questions:
            fc = (
                resolve_or_create_concept(fq.concept_tag, domain=enrollment.course.category or 'other', difficulty=lesson.module.difficulty_level)
                if fq.concept_tag.strip()
                else lesson_concept
            )
            saved_follow_ups.append(
                Question.objects.create(
                    course=enrollment.course,
                    enrollment=enrollment,
                    module=lesson.module,
                    lesson=lesson,
                    primary_concept=fc,
                    concept_slug=fc.slug,
                    # IND-02: Never tag remediation practice questions as TOPIC_QUIZ!
                    question_type=Question.QuestionType.REMEDIATION,
                    difficulty=Question.Difficulty.INTERMEDIATE,
                    question_text=fq.question,
                    options=fq.options,
                    correct_answer_index=fq.correct_answer_index,
                    explanation=fq.explanation,
                    is_generated=True,
                    is_quarantined=False,
                )
            )

        notes_list = data.get('remediation_notes', [])
        first_note = notes_list[0] if notes_list else {}
        rem_record = RemediationRecord.objects.create(
            user=request.user,
            enrollment=enrollment,
            lesson=lesson,
            concept=lesson_concept,
            status=RemediationRecord.Status.OPEN,
            evidence_summary=f"Targeted review for {len(payload['weak_areas'])} missed area(s).",
            weak_areas=payload['weak_areas'],
            likely_misconception=first_note.get('likely_misconception', ''),
            uncertainty_note=(
                first_note.get('uncertainty_note', '')
                or ('Single miss does not establish a fixed misconception.' if len(payload['weak_areas']) <= 1 else '')
            ),
            alternative_explanation='\n\n'.join(n.get('content', '') for n in notes_list),
            worked_example='\n\n'.join(n.get('worked_example', '') for n in notes_list if n.get('worked_example')),
            follow_up_question_ids=[q.id for q in saved_follow_ups],
            dedup_hash=dedup_hash,
        )

        # PQA-15: Also keep Resource(resource_type='remediation') populated for TopicPage hydration.
        rem_count = Resource.objects.filter(
            lesson=lesson, enrollment=enrollment, resource_type=Resource.ResourceType.REMEDIATION,
        ).count()
        combined_md = '\n\n'.join(
            f"### {item['sub_topic']}\n\n{item['content']}"
            for item in notes_list
        )
        res_obj = Resource.objects.create(
            lesson=lesson,
            enrollment=enrollment,
            owner=request.user,
            resource_type=Resource.ResourceType.REMEDIATION,
            title=f"{payload['topic_name']} - Review Notes #{rem_count + 1}",
            content_text=combined_md,
            content_json={
                'version': rem_count + 1,
                'remediation_record_id': rem_record.id,
                'weak_areas': payload['weak_areas'],
                'remediation_notes': notes_list,
                'review_status': wf.review_status,
                'review_feedback': wf.feedback,
            },
            is_generated=True,
            generation_provider=cfg.provider,
            generation_model=cfg.default_model,
        )
        ActivityLog.objects.create(
            user=request.user,
            activity_type=ActivityLog.ActivityType.REMEDIATION_GENERATED,
            title=f"Generated review notes for {payload['topic_name']}",
            description=f"Saved targeted remediation for {len(payload['weak_areas'])} weak area(s).",
            metadata={'lesson_id': lesson.id, 'resource_id': res_obj.id, 'remediation_record_id': rem_record.id, 'version': rem_count + 1},
        )
        data['remediation_record_id'] = rem_record.id
        data['follow_up_questions'] = [
            {'id': q.id, 'question': q.question_text, 'options': q.options, 'concept_slug': q.concept_slug}
            for q in saved_follow_ups
        ]
        data['resource_id'] = res_obj.id
        data['version'] = rem_count + 1
        data['cached'] = False
        data['created_at'] = res_obj.created_at
        return Response(data)
