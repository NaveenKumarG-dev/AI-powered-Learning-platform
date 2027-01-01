"""Non-destructive, reversible quarantine of historically unowned generated records (IND-01).

Policy: NEVER guess the owner of pre-Phase-E generated rows lacking an explicit ``enrollment`` FK.
Instead, mark them ``is_quarantined=True`` so non-staff learners cannot view or collide with them.
Staff can inspect them read-only via ``manage.py report_quarantined_content``.
"""

from django.db import migrations


def quarantine_unowned_generated(apps, schema_editor):
    Module = apps.get_model('api', 'Module')
    Lesson = apps.get_model('api', 'Lesson')
    Resource = apps.get_model('api', 'Resource')
    DocumentChunk = apps.get_model('api', 'DocumentChunk')
    Question = apps.get_model('api', 'Question')
    CodingProblem = apps.get_model('api', 'CodingProblem')

    # 1. Generated modules with no enrollment ownership -> quarantined
    q_mod_ids = list(
        Module.objects.filter(enrollment__isnull=True, is_generated=True).values_list('id', flat=True)
    )
    if q_mod_ids:
        Module.objects.filter(id__in=q_mod_ids).update(is_quarantined=True)

    # 2. Lessons inside quarantined modules (with no enrollment ownership) -> quarantined
    q_lesson_ids = list(
        Lesson.objects.filter(enrollment__isnull=True, module_id__in=q_mod_ids).values_list('id', flat=True)
    ) if q_mod_ids else []
    if q_lesson_ids:
        Lesson.objects.filter(id__in=q_lesson_ids).update(is_quarantined=True)

    # 3. Generated or parent-quarantined resources with no owner/enrollment -> quarantined
    Resource.objects.filter(enrollment__isnull=True, owner__isnull=True, is_generated=True).update(is_quarantined=True)
    if q_lesson_ids:
        Resource.objects.filter(enrollment__isnull=True, owner__isnull=True, lesson_id__in=q_lesson_ids).update(is_quarantined=True)

    # 4. RAG DocumentChunks belonging to quarantined lessons (with no enrollment) -> quarantined
    if q_lesson_ids:
        DocumentChunk.objects.filter(enrollment__isnull=True, lesson_id__in=q_lesson_ids).update(is_quarantined=True)

    # 5. Generated Questions with no enrollment -> quarantined
    Question.objects.filter(enrollment__isnull=True, is_generated=True).update(is_quarantined=True)
    if q_lesson_ids:
        Question.objects.filter(enrollment__isnull=True, lesson_id__in=q_lesson_ids).update(is_quarantined=True)

    # 6. Generated CodingProblems with no enrollment -> quarantined
    CodingProblem.objects.filter(enrollment__isnull=True, is_generated=True).update(is_quarantined=True)
    if q_lesson_ids:
        CodingProblem.objects.filter(enrollment__isnull=True, lesson_id__in=q_lesson_ids).update(is_quarantined=True)


def unquarantine_all(apps, schema_editor):
    for model_name in ('Module', 'Lesson', 'Resource', 'DocumentChunk', 'Question', 'CodingProblem'):
        Model = apps.get_model('api', model_name)
        Model.objects.filter(is_quarantined=True).update(is_quarantined=False)


class Migration(migrations.Migration):

    dependencies = [
        ('api', '0005_multi_user_isolation_and_quiz_sessions'),
    ]

    operations = [
        migrations.RunPython(quarantine_unowned_generated, reverse_code=unquarantine_all),
    ]
