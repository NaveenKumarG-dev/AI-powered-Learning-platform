"""Read-only inspection of live local MySQL 8.0.43 database + health/readiness state."""
import os
import sys
import pathlib

REPO = pathlib.Path(r'd:\AI-powered-Learning-platform')
sys.path.insert(0, str(REPO / 'server'))
os.environ.setdefault('DJANGO_ENV', 'development')
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'server.settings')

import django
django.setup()

from django.conf import settings
from django.db import connection
from django.db.models import Count, Sum
from api.models import (
    Course, Concept, ConceptPrerequisite, Enrollment, Lesson, LessonProgress,
    Module, MultimediaJob, PersonalizedSyllabus, TokenUsage, User, CodingProblem,
    Resource, ChatHistory,
)

with connection.cursor() as cur:
    cur.execute("SELECT VERSION()")
    print("MYSQL_VERSION:", cur.fetchone()[0])
    cur.execute("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = DATABASE()")
    print("TABLE_COUNT:", cur.fetchone()[0])
    cur.execute("""
        SELECT COUNT(*) FROM information_schema.table_constraints
        WHERE table_schema = DATABASE() AND constraint_type IN ('UNIQUE','FOREIGN KEY','CHECK')
    """)
    print("KEY_CONSTRAINTS:", cur.fetchone()[0])

print("COURSES_TOTAL:", Course.objects.count(), "PARENT_DOMAINS:", Course.objects.filter(is_sub_topic=False).count())
print("CATEGORIES:", list(Course.objects.values('category').annotate(c=Count('id')).order_by('-c')))
print("CONCEPTS:", Concept.objects.count(), "PREREQ_EDGES:", ConceptPrerequisite.objects.count())
print("USERS:", User.objects.count(), "ENROLLMENTS:", Enrollment.objects.count())
print("MODULES:", Module.objects.count(), "LESSONS:", Lesson.objects.count(), "RESOURCES:", Resource.objects.count())
print("MULTIMEDIA_JOBS:", MultimediaJob.objects.count())
print("CODING_PROBLEMS:", list(CodingProblem.objects.values('verification_status').annotate(c=Count('id'))))
print("CHAT_MSGS:", ChatHistory.objects.count())
print("TOKEN_USAGE_ROWS:", TokenUsage.objects.count())
print("TOKEN_MODELS:", list(TokenUsage.objects.values('model_name', 'is_estimated').annotate(c=Count('id'), inp=Sum('input_tokens'), out=Sum('output_tokens'))))
print("SYLLABUS_REVIEWS:", list(PersonalizedSyllabus.objects.values('review_status').annotate(c=Count('id'))))
lp_hist = LessonProgress.objects.filter(enrollment_id=2, lesson_id=7).values('is_completed', 'status', 'mastery_state', 'best_quiz_score').first()
print("HISTORICAL_ENR2_LES7:", lp_hist)
print("PROMPT_VERSION_CFG:", settings.AI_PROMPT_VERSION, "EXPECTED:", settings.AI_EXPECTED_PROMPT_VERSION)
print("DRIFT:", settings.AI_PROMPT_VERSION != settings.AI_EXPECTED_PROMPT_VERSION)
print("CODE_RUNNER_ENABLED:", settings.CODE_RUNNER_ENABLED, "BACKEND:", settings.CODE_RUNNER_BACKEND)
print("MEDIA_DISPATCH_MODE:", settings.MEDIA_DISPATCH_MODE, "ALLOW_LOCAL_THREAD:", settings.MEDIA_ALLOW_LOCAL_THREAD)
print("CACHES_BACKEND:", settings.CACHES['default']['BACKEND'])
print("EMAIL_BACKEND:", settings.EMAIL_BACKEND)
