"""Learner concept mastery, persisted remediation plans, and follow-up practice grading (Phase B)."""

from django.db import transaction
from django.utils import timezone
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from api.models import (
    Course,
    CourseConcept,
    Enrollment,
    LearnerConceptMastery,
    MasteryEvidence,
    PersonalizedSyllabus,
    Question,
    RemediationRecord,
)
from api.services.concept_service import get_course_concept_graph
from api.services.mastery_service import build_learner_mastery_brief, record_mastery_evidence


class LearnerMasteryProfileView(APIView):
    """Returns authoritative concept-level mastery, confidence, misconceptions & due reviews."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        course_id = request.query_params.get('course_id')
        qs = (
            LearnerConceptMastery.objects.filter(user=request.user)
            .select_related('concept')
            .order_by('state', '-mastery_score')
        )
        course = None
        if course_id:
            course = Course.objects.filter(pk=course_id).first()
            if not course:
                return Response({'error': 'Course not found.'}, status=status.HTTP_404_NOT_FOUND)
            cids = CourseConcept.objects.filter(course=course).values_list('concept_id', flat=True)
            qs = qs.filter(concept_id__in=cids)

        now = timezone.now()
        items = [
            {
                'concept_id': m.concept_id,
                'slug': m.concept.slug,
                'title': m.concept.title,
                'domain': m.concept.domain,
                'difficulty': m.concept.difficulty,
                'state': m.state,
                'mastery_score': float(m.mastery_score),
                'confidence': float(m.confidence),
                'evidence_count': m.evidence_count,
                'correct_count': m.correct_count,
                'incorrect_count': m.incorrect_count,
                'uncertain_count': m.uncertain_count,
                'contradiction_flag': m.contradiction_flag,
                'misconception_counts': m.misconception_counts,
                'interval_days': m.interval_days,
                'next_review_at': m.next_review_at.isoformat() if m.next_review_at else None,
                'is_due_for_review': bool(m.next_review_at and m.next_review_at <= now),
                'explanation_summary': m.explanation_summary,
            }
            for m in qs
        ]
        summary = {
            'total_concepts': len(items),
            'mastered': sum(1 for i in items if i['state'] == 'mastered'),
            'proficient': sum(1 for i in items if i['state'] == 'proficient'),
            'developing': sum(1 for i in items if i['state'] == 'developing'),
            'needs_reinforcement': sum(1 for i in items if i['state'] == 'needs_reinforcement'),
            'attempted': sum(1 for i in items if i['state'] == 'attempted'),
            'due_for_review': sum(1 for i in items if i['is_due_for_review']),
        }
        data = {'summary': summary, 'concepts': items}
        if course is not None:
            data['brief'] = build_learner_mastery_brief(request.user, course)
            data['graph'] = get_course_concept_graph(course, user=request.user)
        return Response(data)


class RemediationListView(APIView):
    """Returns persisted RemediationRecord items scoped strictly to the authenticated learner."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        enrollment_id = request.query_params.get('enrollment_id')
        lesson_id = request.query_params.get('lesson_id')
        qs = RemediationRecord.objects.filter(user=request.user).select_related('concept', 'lesson')
        if enrollment_id:
            qs = qs.filter(enrollment_id=enrollment_id)
        if lesson_id:
            qs = qs.filter(lesson_id=lesson_id)

        records = []
        for rec in qs[:30]:
            q_qs = Question.objects.filter(id__in=(rec.follow_up_question_ids or []))
            # SECURITY: Strip answer keys before returning follow-up practice questions!
            questions = [
                {
                    'id': q.id,
                    'question': q.question_text,
                    'options': q.options,
                    'concept_slug': q.concept_slug,
                }
                for q in q_qs
            ]
            records.append({
                'id': rec.id,
                'enrollment_id': rec.enrollment_id,
                'lesson_id': rec.lesson_id,
                'lesson_title': rec.lesson.title,
                'concept': rec.concept.title if rec.concept else None,
                'concept_slug': rec.concept.slug if rec.concept else None,
                'status': rec.status,
                'evidence_summary': rec.evidence_summary,
                'weak_areas': rec.weak_areas,
                'likely_misconception': rec.likely_misconception,
                'uncertainty_note': rec.uncertainty_note,
                'alternative_explanation': rec.alternative_explanation,
                'worked_example': rec.worked_example,
                'follow_up_questions': questions,
                'created_at': rec.created_at,
                'resolved_at': rec.resolved_at,
            })
        return Response({'records': records})


class EvaluateRemediationPracticeView(APIView):
    """Server-authoritative grading for remediation follow-up practice; updates concept mastery."""

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, record_id):
        rec = (
            RemediationRecord.objects.select_related('enrollment__course', 'lesson', 'concept')
            .filter(pk=record_id, user=request.user)
            .first()
        )
        if not rec:
            return Response({'error': 'Remediation record not found.'}, status=status.HTTP_404_NOT_FOUND)

        question_ids = request.data.get('question_ids') or []
        answers = request.data.get('answers') or []
        if (
            not isinstance(question_ids, list)
            or not isinstance(answers, list)
            or not question_ids
            or len(question_ids) != len(answers)
            or len(set(question_ids)) != len(question_ids)
        ):
            return Response(
                {'error': 'Provide matching unique question_ids and answers arrays.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        allowed = set(rec.follow_up_question_ids or [])
        if not set(question_ids).issubset(allowed):
            return Response(
                {'error': 'One or more questions do not belong to this remediation plan.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        q_map = {q.id: q for q in Question.objects.filter(id__in=question_ids, course=rec.enrollment.course)}
        correct = 0
        updated_masteries = []
        results = []

        with transaction.atomic():
            for qid, raw_ans in zip(question_ids, answers, strict=True):
                q = q_map.get(qid)
                if not q or not q.options or not (0 <= q.correct_answer_index < len(q.options)):
                    continue
                is_ok = str(raw_ans).strip().upper() == q.options[q.correct_answer_index].strip().upper()
                if is_ok:
                    correct += 1
                results.append({
                    'question_id': q.id,
                    'is_correct': is_ok,
                    'explanation': q.explanation,
                })
                if q.primary_concept is not None:
                    idem = f'rem:{rec.id}:q:{q.id}:u:{request.user.id}'
                    _, mastery, _ = record_mastery_evidence(
                        user=request.user,
                        concept=q.primary_concept,
                        source_type=MasteryEvidence.SourceType.FOLLOW_UP_PRACTICE,
                        outcome=(
                            MasteryEvidence.Outcome.CORRECT if is_ok else MasteryEvidence.Outcome.INCORRECT
                        ),
                        difficulty=q.difficulty,
                        enrollment=rec.enrollment,
                        lesson=rec.lesson,
                        question=q,
                        idempotency_key=idem,
                        metadata={'remediation_record_id': rec.id},
                    )
                    updated_masteries.append({
                        'concept_slug': q.primary_concept.slug,
                        'state': mastery.state,
                        'mastery_score': float(mastery.mastery_score),
                        'confidence': float(mastery.confidence),
                    })

            total = len(results)
            score_pct = round((correct / total) * 100.0, 1) if total else 0.0
            if score_pct >= 80.0 and total > 0:
                rec.status = RemediationRecord.Status.RESOLVED
                rec.resolved_at = timezone.now()
            else:
                rec.status = RemediationRecord.Status.PRACTICING
            rec.save(update_fields=['status', 'resolved_at', 'updated_at'])

        return Response({
            'record_id': rec.id,
            'status': rec.status,
            'correct_count': correct,
            'total_questions': total,
            'score_percent': score_pct,
            'results': results,
            'updated_masteries': updated_masteries,
        })


class UpdateSyllabusPreferencesView(APIView):
    """Allows learners to review/adjust study method or mark optional recap modules (never drops prerequisites)."""

    permission_classes = [permissions.IsAuthenticated]

    def put(self, request, enrollment_id):
        enrollment = Enrollment.objects.filter(pk=enrollment_id, user=request.user).first()
        if not enrollment:
            return Response({'error': 'Enrollment not found.'}, status=status.HTTP_404_NOT_FOUND)
        syllabus = PersonalizedSyllabus.objects.filter(enrollment=enrollment).first()
        if not syllabus:
            return Response({'error': 'Syllabus not found.'}, status=status.HTTP_404_NOT_FOUND)

        study_method = request.data.get('study_method')
        if study_method in ('real_world', 'theory_depth', 'project_based', 'custom'):
            enrollment.study_method_preference = study_method
            enrollment.save(update_fields=['study_method_preference'])
            syllabus.syllabus_data['study_method'] = study_method

        module_order = request.data.get('module_order')
        if isinstance(module_order, list):
            mods = syllabus.syllabus_data.get('modules', [])
            if len(module_order) == len(mods) and sorted(module_order) == list(range(len(mods))):
                reordered = [mods[i] for i in module_order]
                for idx, m in enumerate(reordered, start=1):
                    m['order'] = idx
                syllabus.syllabus_data['modules'] = reordered
            else:
                return Response(
                    {'error': 'module_order must be a valid permutation of all existing modules.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        syllabus.save(update_fields=['syllabus_data', 'updated_at'])
        return Response({
            'enrollment_id': enrollment.id,
            'study_method': enrollment.study_method_preference,
            'syllabus': syllabus.syllabus_data,
        })
