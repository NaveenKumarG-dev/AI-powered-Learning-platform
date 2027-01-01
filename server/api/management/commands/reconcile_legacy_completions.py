"""Non-destructive reconciliation command for historical LessonProgress completions.

Usage:
    python manage.py reconcile_legacy_completions            # dry-run (DEFAULT, read-only)
    python manage.py reconcile_legacy_completions --apply    # explicitly mutates flagged rows
"""

import json

from django.core.management.base import BaseCommand
from django.db import transaction

from api.models import LessonProgress
from api.services.progression_service import (
    recalculate_enrollment_progress,
    recalculate_module_progress,
    reconcile_legacy_completion_report,
)


class Command(BaseCommand):
    help = 'Reports (and optionally reconciles) legacy lessons completed below the mastery threshold.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--apply',
            action='store_true',
            help='Apply proposed changes in a transaction. Omit for safe read-only dry-run.',
        )
        parser.add_argument(
            '--enrollment-id',
            type=int,
            default=None,
            help='Limit inspection/reconciliation to one enrollment ID.',
        )
        parser.add_argument(
            '--json',
            action='store_true',
            help='Output machine-readable JSON.',
        )

    def handle(self, *args, **options):
        apply_changes = bool(options['apply'])
        enrollment_id = options['enrollment_id']
        from api.models import Enrollment

        enrollment = None
        if enrollment_id is not None:
            enrollment = Enrollment.objects.filter(pk=enrollment_id).first()
            if not enrollment:
                self.stderr.write(self.style.ERROR(f'Enrollment {enrollment_id} not found.'))
                return

        flagged = reconcile_legacy_completion_report(enrollment=enrollment)
        proposals = [
            {
                **row,
                'proposed_is_completed': False,
                'proposed_status': LessonProgress.Status.NEEDS_REVIEW,
                'proposed_mastery_state': (
                    LessonProgress.MasteryState.FAMILIAR
                    if row['best_score_percent'] >= 50.0
                    else LessonProgress.MasteryState.ATTEMPTED
                ),
            }
            for row in flagged
        ]

        applied_count = 0
        if apply_changes and proposals:
            touched_enrollments = set()
            touched_modules = set()
            with transaction.atomic():
                for p in proposals:
                    lp = LessonProgress.objects.select_related('enrollment', 'lesson__module').filter(
                        enrollment_id=p['enrollment_id'], lesson_id=p['lesson_id'],
                    ).first()
                    if not lp:
                        continue
                    lp.is_completed = False
                    lp.status = p['proposed_status']
                    lp.mastery_state = p['proposed_mastery_state']
                    lp.completed_at = None
                    lp.save(update_fields=['is_completed', 'status', 'mastery_state', 'completed_at', 'updated_at'])
                    touched_enrollments.add(lp.enrollment)
                    touched_modules.add((lp.enrollment, lp.lesson.module))
                    applied_count += 1
                for enr, mod in touched_modules:
                    recalculate_module_progress(enr, mod)
                for enr in touched_enrollments:
                    recalculate_enrollment_progress(enr)

        payload = {
            'mode': 'apply' if apply_changes else 'dry_run',
            'flagged_count': len(proposals),
            'applied_count': applied_count,
            'proposals': proposals,
        }
        if options['json']:
            self.stdout.write(json.dumps(payload, indent=2))
            return

        self.stdout.write(
            self.style.WARNING(f'Mode: {payload["mode"].upper()} | Flagged rows: {len(proposals)}')
        )
        for p in proposals:
            self.stdout.write(
                f"  - enrollment={p['enrollment_id']} lesson={p['lesson_id']} "
                f"({p['lesson_title']}) best={p['best_score_percent']}% < {p['pass_threshold']}% "
                f"-> status={p['proposed_status']}, mastery_state={p['proposed_mastery_state']}, is_completed=False"
            )
        if apply_changes:
            self.stdout.write(self.style.SUCCESS(f'Applied {applied_count} reconciliation update(s).'))
        elif proposals:
            self.stdout.write('No database records modified. Re-run with --apply only after owner approval.')
