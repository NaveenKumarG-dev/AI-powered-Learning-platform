"""Management command to run offline deterministic RAG & AI evaluation metrics."""

import json

from django.core.management.base import BaseCommand

from api.services.ai.eval import run_builtin_offline_eval


class Command(BaseCommand):
    help = 'Run offline deterministic evaluation metrics for the LangChain RAG pipeline.'

    def handle(self, *args, **options):
        results = run_builtin_offline_eval()
        self.stdout.write(json.dumps(results, indent=2))
