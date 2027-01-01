"""Server-authoritative diagnostic assessments, content generation, quizzes, mindmaps, and remediation."""

from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from api.models import (
    ActivityLog,
    Course,
    DiagnosticSession,
    Enrollment,
    LearningRoadmap,
    Lesson,
    LessonProgress,
    ModuleProgress,
    PersonalizedSyllabus,
    Question,
    QuizAnswer,
    QuizAttempt,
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
from api.services.ai.rag import index_lesson_content
from api.services.assessment_service import get_assessment_service
from api.services.dynamic_script_service import get_dynamic_script_service
from api.services.mindmap_service import MindMapService
from api.services.pre_assessment_service import PreKnowledgeAssessment
from api.services.syllabus_service import SyllabusGenerator
from api.throttles import AIGenerationRateThrottle

from .helpers import (
    ai_error_response,
    get_or_create_module_from_syllabus,
    get_topic_description_from_syllabus,
    recalculate_enrollment_progress,
    user_has_lesson_access,
)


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
            syllabus_wf = SyllabusGenerator().generate_syllabus(
                course_name=course.title or course.name,
                course_description=course.description,
                difficulty=course.difficulty_level,
                study_method=study_method,
                custom_study_method=custom_study_method,
                assessment_result=assessment_dict,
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
            session.save(update_fields=['status', 'submitted_at'])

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
            QuizAttempt.objects.create(
                enrollment=enrollment,
                attempt_type=QuizAttempt.AttemptType.DIAGNOSTIC,
                score_percent=assessment_result.knowledge_percentage,
                correct_answers=assessment_result.correct_answers,
                total_questions=assessment_result.total_questions,
                weak_areas=assessment_result.weak_topics,
                completed_at=timezone.now(),
            )
            ActivityLog.objects.create(
                user=request.user,
                activity_type=ActivityLog.ActivityType.COURSE_STARTED,
                title=f'Started {course.title}',
                description=f'Completed diagnostic assessment ({assessment_result.knowledge_level}).',
                metadata={
                    'course_id': course.id,
                    'knowledge_level': assessment_result.knowledge_level,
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
            existing = Lesson.objects.filter(module=module, title=topic_name).exclude(content='').first()
            if existing:
                return Response({'lesson_id': existing.id, 'content': existing.content, 'cached': True})

        topic_desc = get_topic_description_from_syllabus(enrollment, payload['module_id'], topic_name)
        try:
            wf = get_assessment_service().generate_topic_content(
                enrollment.course.title,
                topic_name,
                enrollment.learning_style_override or 'summary',
                topic_desc,
                system_prompt=enrollment.ai_system_prompt or None,
                user=request.user,
            )
        except Exception as exc:
            return ai_error_response(exc)

        cfg = get_gemini_config()
        lesson, created = Lesson.objects.get_or_create(
            module=module,
            title=topic_name,
            defaults={'order': module.lessons.count() + 1, 'content': wf.value},
        )
        if not created:
            lesson.content = wf.value
            lesson.save(update_fields=['content', 'updated_at'])

        notes_count = Resource.objects.filter(lesson=lesson, resource_type=Resource.ResourceType.NOTES).count()
        Resource.objects.create(
            lesson=lesson,
            resource_type=Resource.ResourceType.NOTES,
            title=f'{topic_name} - Notes #{notes_count + 1}',
            content_text=wf.value,
            is_generated=True,
            generation_provider=cfg.provider,
            generation_model=cfg.default_model,
        )

        # Best-effort RAG indexing into MySQL DocumentChunk (non-fatal if embeddings unavailable)
        try:
            index_lesson_content(lesson, user=request.user)
        except Exception:
            pass

        return Response({
            'lesson_id': lesson.id,
            'content': wf.value,
            'review_status': wf.review_status,
            'review_feedback': wf.feedback,
            'cached': False,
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
        lesson, _ = Lesson.objects.get_or_create(
            module=module,
            title=topic_name,
            defaults={'order': module.lessons.count() + 1, 'content': ''},
        )

        if not payload['regenerate']:
            existing = Resource.objects.filter(
                lesson=lesson,
                resource_type=Resource.ResourceType.VIDEO_SCRIPT,
                title__startswith=f'Dynamic Script: {topic_name}',
            ).order_by('-created_at').first()
            if existing and isinstance(existing.content_json, dict):
                cached = {
                    'lesson_id': lesson.id,
                    'schema_version': existing.content_json.get('schema_version', '1.0'),
                    'title': existing.content_json.get('title', topic_name),
                    'overview': existing.content_json.get('overview', ''),
                    'blocks': existing.content_json.get('blocks', []),
                }
                rs = DynamicScriptResponseSerializer(data=cached)
                rs.is_valid(raise_exception=True)
                return Response(rs.validated_data)

        topic_desc = get_topic_description_from_syllabus(enrollment, payload['module_id'], topic_name)
        try:
            script = get_dynamic_script_service().generate_script(
                course_title=enrollment.course.title,
                topic_name=topic_name,
                topic_description=topic_desc,
                lesson_content=lesson.content or '',
                system_prompt=enrollment.ai_system_prompt or None,
                user=request.user,
            )
        except Exception as exc:
            return ai_error_response(exc)

        response_data = {
            'lesson_id': lesson.id,
            'schema_version': script.get('schema_version', '1.0'),
            'title': script['title'],
            'overview': script.get('overview', ''),
            'blocks': script['blocks'],
        }
        rs = DynamicScriptResponseSerializer(data=response_data)
        rs.is_valid(raise_exception=True)

        Resource.objects.create(
            lesson=lesson,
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

        try:
            quiz = get_assessment_service().generate_topic_quiz(
                serializer.validated_data['topic_name'],
                lesson.content,
                user=request.user,
            )
        except Exception as exc:
            return ai_error_response(exc)

        saved = [
            Question.objects.create(
                course=lesson.module.course,
                module=lesson.module,
                lesson=lesson,
                question_type=Question.QuestionType.TOPIC_QUIZ,
                difficulty=Question.Difficulty.INTERMEDIATE,
                question_text=q.question,
                options=q.options,
                correct_answer_index=q.correct_answer_index,
                explanation=q.explanation,
                is_generated=True,
            )
            for q in quiz.questions
        ]
        # SECURITY: Never return correct_answer_index or explanation before submission.
        return Response({
            'questions': [
                {'id': dbq.id, 'question': dbq.question_text, 'options': dbq.options}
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
            resource_type=Resource.ResourceType.MINDMAP,
            title=f'Mind Map: {topic_name}',
            defaults={'content_json': mindmap, 'is_generated': True, 'generation_provider': 'google_gemini'},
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
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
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

        question_ids = payload['question_ids']
        answers = payload['answers']
        q_map = {
            q.id: q
            for q in Question.objects.filter(id__in=question_ids, course=enrollment.course)
        }
        if len(q_map) != len(question_ids):
            return Response({'error': 'One or more question IDs are invalid for this course.'}, status=status.HTTP_400_BAD_REQUEST)

        lesson = None
        if payload.get('lesson_id'):
            lesson = Lesson.objects.filter(pk=payload['lesson_id'], module__course=enrollment.course).first()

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

        with transaction.atomic():
            attempt = QuizAttempt.objects.create(
                enrollment=enrollment,
                module=module,
                lesson=lesson,
                attempt_type=QuizAttempt.AttemptType.TOPIC_QUIZ,
                score_percent=score_percent,
                total_questions=total,
                correct_answers=correct_count,
                weak_areas=weak_areas,
                completed_at=timezone.now(),
            )
            QuizAnswer.objects.bulk_create([
                QuizAnswer(attempt=attempt, question=q, selected_option_index=sel_idx, is_correct=is_c)
                for q, sel_idx, is_c in records
            ])
            ModuleProgress.objects.update_or_create(
                enrollment=enrollment,
                module=module,
                defaults={'status': ModuleProgress.Status.COMPLETED, 'completed_at': timezone.now()},
            )
            if lesson:
                LessonProgress.objects.update_or_create(
                    enrollment=enrollment,
                    lesson=lesson,
                    defaults={'is_completed': True, 'completed_at': timezone.now()},
                )
            recalculate_enrollment_progress(enrollment)
            ActivityLog.objects.create(
                user=request.user,
                activity_type=ActivityLog.ActivityType.QUIZ_COMPLETED,
                title=f'Completed quiz for {module.title}',
                description=f'Scored {correct_count}/{total} ({score_percent}%).',
                metadata={'course_id': enrollment.course_id, 'module_id': module.id, 'score_percent': score_percent},
            )

        evaluation = {
            'score': f'{correct_count}/{total}',
            'correct_count': correct_count,
            'total_questions': total,
            'score_percent': score_percent,
            'weak_areas': weak_areas,
        }
        return Response({'evaluation': evaluation, 'progress_updated': True})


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

        lesson = Lesson.objects.filter(pk=payload['lesson_id'], module__course=enrollment.course).first()
        if not lesson:
            return Response({'error': 'Lesson not found.'}, status=status.HTTP_404_NOT_FOUND)

        try:
            wf = get_assessment_service().generate_remediation_content(
                enrollment.course.title,
                payload['topic_name'],
                payload['weak_areas'],
                lesson.content or '',
                system_prompt=enrollment.ai_system_prompt or None,
                user=request.user,
            )
        except Exception as exc:
            return ai_error_response(exc)

        data = wf.value.model_dump()
        data['review_status'] = wf.review_status
        return Response(data)
