"""Non-destructive owner report listing quarantined historical generated records (IND-01)."""

import json

from django.core.management.base import BaseCommand

from api.models import CodingProblem, DocumentChunk, Lesson, Module, Question, Resource


class Command(BaseCommand):
    help = 'Report historically unowned generated records quarantined during migration 0006 (read-only).'

    def add_arguments(self, parser):
        parser.add_argument('--json', action='store_true', dest='as_json')

    def handle(self, *args, **options):
        report = {
            'modules': list(
                Module.objects.filter(is_quarantined=True).values('id', 'course_id', 'order', 'title', 'is_generated')
            ),
            'lessons': list(
                Lesson.objects.filter(is_quarantined=True).values('id', 'module_id', 'order', 'title')
            ),
            'resources': list(
                Resource.objects.filter(is_quarantined=True).values('id', 'lesson_id', 'resource_type', 'title')
            ),
            'document_chunks_count': DocumentChunk.objects.filter(is_quarantined=True).count(),
            'questions_count': Question.objects.filter(is_quarantined=True).count(),
            'coding_problems': list(
                CodingProblem.objects.filter(is_quarantined=True).values('id', 'course_id', 'lesson_id', 'title', 'verification_status')
            ),
        }
        if options['as_json']:
            self.stdout.write(json.dumps(report, indent=2))
            return
        self.stdout.write('Quarantined unowned generated records (read-only; hidden from non-staff learners):')
        for k, v in report.items():
            cnt = len(v) if isinstance(v, list) else v
            self.stdout.write(f'  {k}: {cnt}')
