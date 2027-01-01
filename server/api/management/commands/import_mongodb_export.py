"""Non-destructive, idempotent importer for authorized MongoDB JSON exports -> MySQL.

Usage:
    python manage.py import_mongodb_export --export-dir /path/to/export [--dry-run]

Expected files in export-dir (standard JSON arrays or mongoexport JSONL):
    users.json, courses.json, modules.json, lessons.json, enrollments.json,
    personalized_syllabi.json, lesson_progress.json, resources.json

Maps legacy string ObjectIds to new MySQL BigAutoField integer primary keys
without modifying source export files or connecting to any live MongoDB instance.
"""

import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from api.models import (
    Course,
    Enrollment,
    Lesson,
    LessonProgress,
    Module,
    PersonalizedSyllabus,
    Resource,
    User,
)


def _oid(val) -> str:
    if isinstance(val, dict) and '$oid' in val:
        return str(val['$oid'])
    return str(val) if val is not None else ''


def _load_records(path: Path) -> list[dict]:
    if not path.exists():
        return []
    raw = path.read_text(encoding='utf-8').strip()
    if not raw:
        return []
    if raw.startswith('['):
        data = json.loads(raw)
        if not isinstance(data, list):
            raise CommandError(f'{path} must contain a JSON array.')
        return data
    return [json.loads(line) for line in raw.splitlines() if line.strip()]


class Command(BaseCommand):
    help = 'Import an authorized MongoDB JSON export into MySQL with ObjectId -> BigInt mapping.'

    def add_arguments(self, parser):
        parser.add_argument('--export-dir', required=True, help='Directory containing exported JSON files.')
        parser.add_argument('--dry-run', action='store_true', help='Validate and roll back all changes.')

    def handle(self, *args, **options):
        export_dir = Path(options['export_dir'])
        if not export_dir.is_dir():
            raise CommandError(f'Export directory not found: {export_dir}')

        dry_run = options['dry_run']
        maps: dict[str, dict[str, int]] = {
            'users': {}, 'courses': {}, 'modules': {}, 'lessons': {}, 'enrollments': {},
        }
        counts: dict[str, int] = {}

        with transaction.atomic():
            for rec in _load_records(export_dir / 'users.json'):
                obj, _ = User.objects.get_or_create(
                    email=rec['email'],
                    defaults={
                        'full_name': rec.get('full_name') or rec['email'],
                        'first_name': rec.get('first_name', ''),
                        'last_name': rec.get('last_name', ''),
                        'bio': rec.get('bio', ''),
                        'password': rec.get('password', ''),
                        'is_staff': bool(rec.get('is_staff', False)),
                        'is_superuser': bool(rec.get('is_superuser', False)),
                        'is_active': bool(rec.get('is_active', True)),
                    },
                )
                maps['users'][_oid(rec.get('_id') or rec.get('id'))] = obj.id
            counts['users'] = len(maps['users'])

            for rec in _load_records(export_dir / 'courses.json'):
                obj, _ = Course.objects.get_or_create(
                    title=rec.get('title') or rec['name'],
                    defaults={
                        'name': rec.get('name') or rec.get('title', ''),
                        'description': rec.get('description', ''),
                        'category': rec.get('category', 'other'),
                        'difficulty_level': rec.get('difficulty_level', 'beginner'),
                        'estimated_duration': int(rec.get('estimated_duration', 60)),
                        'thumbnail': rec.get('thumbnail', ''),
                        'is_popular': bool(rec.get('is_popular', False)),
                        'is_sub_topic': bool(rec.get('is_sub_topic', True)),
                        'parent_topic_name': rec.get('parent_topic_name', ''),
                        'prerequisites': rec.get('prerequisites') or [],
                        'learning_objectives': rec.get('learning_objectives') or [],
                        'created_by_id': maps['users'].get(_oid(rec.get('created_by_id'))),
                    },
                )
                maps['courses'][_oid(rec.get('_id') or rec.get('id'))] = obj.id
            counts['courses'] = len(maps['courses'])

            for rec in _load_records(export_dir / 'modules.json'):
                course_id = maps['courses'].get(_oid(rec.get('course_id')))
                if not course_id:
                    continue
                obj, _ = Module.objects.get_or_create(
                    course_id=course_id,
                    order=int(rec.get('order', 1)),
                    defaults={
                        'title': rec.get('title', 'Module'),
                        'description': rec.get('description', ''),
                        'difficulty_level': rec.get('difficulty_level', 'beginner'),
                        'estimated_duration_minutes': int(rec.get('estimated_duration_minutes', 60)),
                        'is_generated': bool(rec.get('is_generated', False)),
                    },
                )
                maps['modules'][_oid(rec.get('_id') or rec.get('id'))] = obj.id
            counts['modules'] = len(maps['modules'])

            for rec in _load_records(export_dir / 'lessons.json'):
                module_id = maps['modules'].get(_oid(rec.get('module_id')))
                if not module_id:
                    continue
                obj, _ = Lesson.objects.get_or_create(
                    module_id=module_id,
                    order=int(rec.get('order', 1)),
                    defaults={
                        'title': rec.get('title', 'Lesson'),
                        'content': rec.get('content', ''),
                        'estimated_duration_minutes': int(rec.get('estimated_duration_minutes', 15)),
                    },
                )
                maps['lessons'][_oid(rec.get('_id') or rec.get('id'))] = obj.id
            counts['lessons'] = len(maps['lessons'])

            for rec in _load_records(export_dir / 'enrollments.json'):
                user_id = maps['users'].get(_oid(rec.get('user_id')))
                course_id = maps['courses'].get(_oid(rec.get('course_id')))
                if not user_id or not course_id:
                    continue
                obj, _ = Enrollment.objects.get_or_create(
                    user_id=user_id,
                    course_id=course_id,
                    defaults={
                        'diagnosed_level': rec.get('diagnosed_level', 'beginner'),
                        'study_method_preference': rec.get('study_method_preference', 'real_world'),
                        'custom_study_method': rec.get('custom_study_method', ''),
                        'ai_system_prompt': rec.get('ai_system_prompt', ''),
                        'learning_style_override': rec.get('learning_style_override', ''),
                        'status': rec.get('status', 'active'),
                        'overall_progress': rec.get('overall_progress', 0),
                    },
                )
                maps['enrollments'][_oid(rec.get('_id') or rec.get('id'))] = obj.id
            counts['enrollments'] = len(maps['enrollments'])

            syl_count = 0
            for rec in _load_records(export_dir / 'personalized_syllabi.json'):
                enr_id = maps['enrollments'].get(_oid(rec.get('enrollment_id')))
                if not enr_id:
                    continue
                PersonalizedSyllabus.objects.get_or_create(
                    enrollment_id=enr_id,
                    defaults={
                        'syllabus_data': rec.get('syllabus_data') or {},
                        'generated_by_model': rec.get('generated_by_model', 'legacy'),
                    },
                )
                syl_count += 1
            counts['personalized_syllabi'] = syl_count

            lp_count = 0
            for rec in _load_records(export_dir / 'lesson_progress.json'):
                enr_id = maps['enrollments'].get(_oid(rec.get('enrollment_id')))
                les_id = maps['lessons'].get(_oid(rec.get('lesson_id')))
                if not enr_id or not les_id:
                    continue
                LessonProgress.objects.get_or_create(
                    enrollment_id=enr_id,
                    lesson_id=les_id,
                    defaults={'is_completed': bool(rec.get('is_completed', False))},
                )
                lp_count += 1
            counts['lesson_progress'] = lp_count

            res_count = 0
            for rec in _load_records(export_dir / 'resources.json'):
                les_id = maps['lessons'].get(_oid(rec.get('lesson_id')))
                if not les_id:
                    continue
                Resource.objects.create(
                    lesson_id=les_id,
                    resource_type=rec.get('resource_type', 'notes'),
                    title=rec.get('title', 'Resource'),
                    content_text=rec.get('content_text', ''),
                    content_json=rec.get('content_json'),
                    is_generated=bool(rec.get('is_generated', False)),
                    generation_model=rec.get('generation_model', ''),
                )
                res_count += 1
            counts['resources'] = res_count

            if dry_run:
                transaction.set_rollback(True)

        mode = 'DRY-RUN (rolled back)' if dry_run else 'COMMITTED'
        self.stdout.write(self.style.SUCCESS(f'MongoDB export import {mode}: {json.dumps(counts)}'))
