"""Management command to expire orphaned/crashed MultimediaJob rows cleanly."""

from django.core.management.base import BaseCommand

from api.services.media_jobs import reap_stale_multimedia_jobs


class Command(BaseCommand):
    help = 'Mark stale in-flight MultimediaJob rows as failed (supports --dry-run).'

    def add_arguments(self, parser):
        parser.add_argument('--max-age-minutes', type=int, default=30)
        parser.add_argument('--dry-run', action='store_true')

    def handle(self, *args, **options):
        res = reap_stale_multimedia_jobs(
            max_age_minutes=options['max_age_minutes'],
            dry_run=options['dry_run'],
        )
        mode = 'DRY RUN' if options['dry_run'] else 'APPLIED'
        self.stdout.write(f"[{mode}] matched={res['matched']} reaped={res['reaped']}")
