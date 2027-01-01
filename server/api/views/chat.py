"""Genuine LangChain RAG tutor endpoints (authoritative MySQL chunks + citations)."""

from django.db.models import Q
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from api.models import ChatHistory, Enrollment, Lesson
from api.serializers import ChatHistorySerializer, ChatRequestSerializer
from api.services.ai.rag import answer_with_rag
from api.throttles import AIChatRateThrottle

from .helpers import ai_error_response


class ChatWithContextView(APIView):
    """Grounds tutoring strictly in authoritative server-stored lesson chunks (no client context)."""

    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [AIChatRateThrottle]

    def post(self, request):
        serializer = ChatRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        payload = serializer.validated_data

        enrollment = Enrollment.objects.select_related('course').filter(
            pk=payload['enrollment_id'], user=request.user,
        ).first()
        if not enrollment:
            return Response({'error': 'Enrollment not found.'}, status=status.HTTP_404_NOT_FOUND)

        lesson = None
        topic_name = payload.get('topic_name', '').strip()
        if payload.get('lesson_id'):
            lesson = (
                Lesson.objects.select_related('module')
                .filter(pk=payload['lesson_id'], module__course=enrollment.course, is_quarantined=False)
                .filter(Q(enrollment=enrollment) | Q(enrollment__isnull=True, module__enrollment__isnull=True))
                .first()
            )
            if not lesson:
                return Response({'error': 'Lesson not found for this enrollment.'}, status=status.HTTP_404_NOT_FOUND)
            topic_name = topic_name or lesson.title
        elif topic_name:
            lesson = (
                Lesson.objects.filter(module__course=enrollment.course, title=topic_name, is_quarantined=False)
                .filter(Q(enrollment=enrollment) | Q(enrollment__isnull=True, module__enrollment__isnull=True))
                .order_by('-enrollment_id')
                .first()
            )

        # Fetch only the 10 most recent messages for this enrollment & topic
        hist_qs = ChatHistory.objects.filter(enrollment=enrollment)
        if topic_name:
            hist_qs = hist_qs.filter(topic_name=topic_name)
        recent = list(hist_qs.order_by('-created_at')[:10])
        recent.reverse()
        chat_history = [{'role': m.role, 'content': m.content} for m in recent]

        try:
            rag_result = answer_with_rag(
                question=payload['message'],
                enrollment=enrollment,
                lesson=lesson,
                topic_name=topic_name,
                chat_history=chat_history,
                user=request.user,
                scope=payload.get('scope', 'course'),
                tutor_mode=payload.get('tutor_mode', 'explain'),
                difficulty_override=payload.get('difficulty_override', 'auto'),
            )
        except Exception as exc:
            return ai_error_response(exc)

        ChatHistory.objects.create(
            enrollment=enrollment,
            role=ChatHistory.Role.USER,
            content=payload['message'],
            topic_name=topic_name,
            tutor_mode=rag_result.get('tutor_mode', 'explain'),
            rewritten_query=rag_result.get('rewritten_query', ''),
        )
        ChatHistory.objects.create(
            enrollment=enrollment,
            role=ChatHistory.Role.ASSISTANT,
            content=rag_result['response'],
            topic_name=topic_name,
            tutor_mode=rag_result.get('tutor_mode', 'explain'),
            rewritten_query=rag_result.get('rewritten_query', ''),
            citations=rag_result.get('citations', []),
        )

        return Response(rag_result)


class GetChatHistoryView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        enrollment_id = request.query_params.get('enrollment_id')
        if not enrollment_id:
            return Response({'error': 'enrollment_id is required.'}, status=status.HTTP_400_BAD_REQUEST)
        enrollment = Enrollment.objects.filter(id=enrollment_id, user=request.user).first()
        if not enrollment:
            return Response({'error': 'Enrollment not found.'}, status=status.HTTP_404_NOT_FOUND)
        qs = ChatHistory.objects.filter(enrollment=enrollment)
        topic = request.query_params.get('topic_name')
        if topic:
            qs = qs.filter(topic_name=topic)
        return Response({'messages': ChatHistorySerializer(qs.order_by('created_at')[:200], many=True).data})


class ClearChatHistoryView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def delete(self, request):
        enrollment_id = request.query_params.get('enrollment_id')
        if not enrollment_id:
            return Response({'error': 'enrollment_id is required.'}, status=status.HTTP_400_BAD_REQUEST)
        enrollment = Enrollment.objects.filter(id=enrollment_id, user=request.user).first()
        if not enrollment:
            return Response({'error': 'Enrollment not found.'}, status=status.HTTP_404_NOT_FOUND)
        deleted_count, _ = ChatHistory.objects.filter(enrollment=enrollment).delete()
        return Response({'message': 'Chat history cleared.', 'deleted_count': deleted_count})
