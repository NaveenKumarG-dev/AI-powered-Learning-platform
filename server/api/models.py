"""Relational Django ORM models designed for MySQL 8.x."""

import uuid

from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.db.models import F, Q


# ---------------------------------------------------------------------------
# Custom User Manager
# ---------------------------------------------------------------------------

class UserManager(BaseUserManager):
    """Manager for email-based User model (no username field)."""

    def create_user(self, email, full_name, password=None, **extra_fields):
        if not email:
            raise ValueError('Email is required')
        email = self.normalize_email(email)
        user = self.model(email=email, full_name=full_name, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, full_name, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        if extra_fields.get('is_staff') is not True:
            raise ValueError('Superuser must have is_staff=True.')
        if extra_fields.get('is_superuser') is not True:
            raise ValueError('Superuser must have is_superuser=True.')
        return self.create_user(email, full_name, password, **extra_fields)


# ===========================================================================
# 1. User & PasswordResetToken
# ===========================================================================

class User(AbstractUser):
    """Custom user model — email-based login, no username."""

    username = None
    email = models.EmailField(unique=True)
    full_name = models.CharField(max_length=255)
    bio = models.TextField(blank=True, default='')
    avatar = models.ImageField(upload_to='avatars/', blank=True, null=True)

    # Notification preferences
    notify_email = models.BooleanField(default=True)
    notify_push = models.BooleanField(default=True)
    notify_course_updates = models.BooleanField(default=False)

    # Display preferences
    language = models.CharField(max_length=20, default='en')
    theme = models.CharField(max_length=20, default='light')

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['full_name']

    objects = UserManager()

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'users'

    def __str__(self):
        return self.email


class PasswordResetToken(models.Model):
    """Single-use expiring password reset token (stored as SHA-256 hash only)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='password_reset_tokens')
    token_hash = models.CharField(max_length=64, unique=True, db_index=True)
    expires_at = models.DateTimeField(db_index=True)
    used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'password_reset_tokens'
        ordering = ['-created_at']

    def __str__(self):
        return f'PasswordResetToken({self.user_id})'


# ===========================================================================
# 2. LearningProfile
# ===========================================================================

class LearningProfile(models.Model):
    class LearningStyle(models.TextChoices):
        MINDMAP = 'mindmap', 'Mind Map'
        VIDEOS = 'videos', 'Videos'
        SUMMARY = 'summary', 'Summary Notes'
        BOOKS = 'books', 'Books'
        REELS = 'reels', 'Short Reels'

    class DepthPreference(models.TextChoices):
        SURFACE = 'surface', 'Surface'
        DEEP = 'deep', 'Deep'

    class PacePreference(models.TextChoices):
        SLOW = 'slow', 'Slow'
        MODERATE = 'moderate', 'Moderate'
        FAST = 'fast', 'Fast'

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='learning_profile')
    preferred_style = models.CharField(
        max_length=20, choices=LearningStyle.choices, default=LearningStyle.SUMMARY,
    )
    depth_preference = models.CharField(
        max_length=10, choices=DepthPreference.choices, default=DepthPreference.DEEP,
    )
    pace_preference = models.CharField(
        max_length=10, choices=PacePreference.choices, default=PacePreference.MODERATE,
    )
    quiz_preference = models.BooleanField(default=True)
    attention_span_minutes = models.PositiveIntegerField(default=25)
    podcast_enabled = models.BooleanField(default=True)
    podcast_auto_generate = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'learning_profiles'

    def __str__(self):
        return f'{self.user.email} – {self.preferred_style}'


# ===========================================================================
# 3. Course
# ===========================================================================

class Course(models.Model):
    """Represents both broad topics (is_sub_topic=False) and learnable sub-topics."""

    CATEGORY_CHOICES = [
        ('web_dev', 'Web Development'),
        ('data_science', 'Data Science'),
        ('ai_ml', 'AI & Machine Learning'),
        ('mobile_dev', 'Mobile Development'),
        ('cloud', 'Cloud Computing'),
        ('mathematics', 'Mathematics & Statistics'),
        ('biology', 'Biology'),
        ('physics', 'Physics'),
        ('business', 'Business & Product'),
        ('design', 'Design'),
        ('devops', 'DevOps'),
        ('cybersecurity', 'Cybersecurity'),
        ('blockchain', 'Blockchain'),
        ('other', 'Other'),
    ]

    DIFFICULTY_CHOICES = [
        ('beginner', 'Beginner'),
        ('intermediate', 'Intermediate'),
        ('advanced', 'Advanced'),
    ]

    name = models.CharField(max_length=255, db_index=True)
    title = models.CharField(max_length=255, db_index=True, default='')
    description = models.TextField(blank=True, default='')
    category = models.CharField(max_length=50, choices=CATEGORY_CHOICES, default='other', db_index=True)
    difficulty_level = models.CharField(max_length=20, choices=DIFFICULTY_CHOICES, default='beginner')
    estimated_duration = models.PositiveIntegerField(default=60, help_text='Estimated duration in minutes')
    thumbnail = models.URLField(blank=True, default='')
    is_popular = models.BooleanField(default=False, db_index=True)
    is_sub_topic = models.BooleanField(default=True, db_index=True)
    parent_topic_name = models.CharField(max_length=255, blank=True, default='', db_index=True)
    prerequisites = models.JSONField(default=list, blank=True)
    learning_objectives = models.JSONField(default=list, blank=True)
    created_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name='created_courses',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'courses'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['category', 'is_popular']),
            models.Index(fields=['-created_at']),
            models.Index(fields=['is_sub_topic', 'parent_topic_name']),
        ]

    def __str__(self):
        return self.title or self.name


# ===========================================================================
# 4. Achievement
# ===========================================================================

class Achievement(models.Model):
    CATEGORY_CHOICES = [
        ('completion', 'Completion'),
        ('progress', 'Progress'),
        ('assessment', 'Assessment'),
        ('streak', 'Streak'),
        ('consistency', 'Consistency'),
        ('mastery', 'Mastery'),
        ('engagement', 'Engagement'),
    ]

    name = models.CharField(max_length=100, unique=True)
    description = models.TextField()
    icon = models.CharField(max_length=50)
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default='completion', db_index=True)
    criteria = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'achievements'

    def __str__(self):
        return self.name


# ===========================================================================
# 5. Enrollment
# ===========================================================================

class Enrollment(models.Model):
    class KnowledgeLevel(models.TextChoices):
        BEGINNER = 'beginner', 'Beginner'
        INTERMEDIATE = 'intermediate', 'Intermediate'
        ADVANCED = 'advanced', 'Advanced'

    class Status(models.TextChoices):
        ACTIVE = 'active', 'Active'
        COMPLETED = 'completed', 'Completed'
        PAUSED = 'paused', 'Paused'

    class StudyMethod(models.TextChoices):
        REAL_WORLD = 'real_world', 'Real-world Examples'
        THEORY_DEPTH = 'theory_depth', 'Theory Depth'
        PROJECT_BASED = 'project_based', 'Project-Based'
        CUSTOM = 'custom', 'Custom'

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='enrollments')
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='enrollments')
    learning_style_override = models.CharField(
        max_length=20, choices=LearningProfile.LearningStyle.choices, blank=True, default='',
    )
    diagnosed_level = models.CharField(
        max_length=15, choices=KnowledgeLevel.choices, default=KnowledgeLevel.BEGINNER,
    )
    study_method_preference = models.CharField(
        max_length=20, choices=StudyMethod.choices, default=StudyMethod.REAL_WORLD,
    )
    custom_study_method = models.TextField(blank=True, default='')
    ai_system_prompt = models.TextField(blank=True, default='')
    assessment_questions_count = models.PositiveIntegerField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)
    share_curriculum_anonymously = models.BooleanField(default=False)
    overall_progress = models.DecimalField(max_digits=5, decimal_places=2, default=0.00)
    total_study_time_minutes = models.PositiveIntegerField(default=0)
    enrolled_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'enrollments'
        constraints = [
            models.UniqueConstraint(fields=['user', 'course'], name='uniq_enrollment_user_course'),
            models.CheckConstraint(
                condition=Q(overall_progress__gte=0) & Q(overall_progress__lte=100),
                name='chk_enrollment_progress_range',
            ),
        ]
        indexes = [
            models.Index(fields=['user', 'status']),
        ]

    def __str__(self):
        return f'{self.user.email} → {self.course.name}'


# ===========================================================================
# 6. Module & Lesson & LessonProgress
# ===========================================================================

class Module(models.Model):
    class DifficultyLevel(models.TextChoices):
        BEGINNER = 'beginner', 'Beginner'
        INTERMEDIATE = 'intermediate', 'Intermediate'
        ADVANCED = 'advanced', 'Advanced'

    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='modules')
    enrollment = models.ForeignKey(
        Enrollment, on_delete=models.CASCADE, related_name='personalized_modules', null=True, blank=True,
    )
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True, default='')
    order = models.PositiveIntegerField()
    difficulty_level = models.CharField(
        max_length=15, choices=DifficultyLevel.choices, default=DifficultyLevel.BEGINNER,
    )
    estimated_duration_minutes = models.PositiveIntegerField(default=60)
    is_generated = models.BooleanField(default=False)
    is_quarantined = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'modules'
        ordering = ['order']
        constraints = [
            models.UniqueConstraint(fields=['enrollment', 'order'], name='uniq_module_enrollment_order'),
        ]
        indexes = [
            models.Index(fields=['course', 'enrollment', 'order']),
        ]

    def __str__(self):
        return f'{self.course.name} – {self.title}'


class Lesson(models.Model):
    class IndexStatus(models.TextChoices):
        PENDING = 'pending', 'Pending'
        INDEXING = 'indexing', 'Indexing'
        INDEXED = 'indexed', 'Indexed'
        STALE = 'stale', 'Stale'
        FAILED = 'failed', 'Failed'

    module = models.ForeignKey(Module, on_delete=models.CASCADE, related_name='lessons')
    enrollment = models.ForeignKey(
        Enrollment, on_delete=models.CASCADE, related_name='personalized_lessons', null=True, blank=True,
    )
    title = models.CharField(max_length=255)
    content = models.TextField(blank=True, default='')
    order = models.PositiveIntegerField()
    estimated_duration_minutes = models.PositiveIntegerField(default=15)
    index_status = models.CharField(
        max_length=12, choices=IndexStatus.choices, default=IndexStatus.PENDING, db_index=True,
    )
    indexed_chunk_count = models.PositiveIntegerField(default=0)
    index_error = models.TextField(blank=True, default='')
    content_version_hash = models.CharField(max_length=64, blank=True, default='')
    last_indexed_at = models.DateTimeField(null=True, blank=True)
    is_quarantined = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'lessons'
        ordering = ['order']
        constraints = [
            models.UniqueConstraint(fields=['module', 'order'], name='uniq_lesson_module_order'),
        ]
        indexes = [
            models.Index(fields=['module', 'title']),
            models.Index(fields=['enrollment', 'module']),
        ]

    def __str__(self):
        return f'{self.module.title} – {self.title}'


class LessonProgress(models.Model):
    class Status(models.TextChoices):
        NOT_STARTED = 'not_started', 'Not Started'
        VIEWED = 'viewed', 'Viewed / Studied'
        QUIZ_ATTEMPTED = 'quiz_attempted', 'Quiz Attempted'
        NEEDS_REVIEW = 'needs_review', 'Needs Review'
        PASSED = 'passed', 'Passed'
        SKIPPED = 'skipped', 'Skipped Ahead'
        COMPLETED = 'completed', 'Completed (Mastered)'

    class MasteryState(models.TextChoices):
        NOT_STARTED = 'not_started', 'Not Started'
        ATTEMPTED = 'attempted', 'Attempted'
        FAMILIAR = 'familiar', 'Familiar'
        MASTERED = 'mastered', 'Mastered'

    enrollment = models.ForeignKey(
        Enrollment, on_delete=models.CASCADE, related_name='lesson_progresses',
    )
    lesson = models.ForeignKey(
        Lesson, on_delete=models.CASCADE, related_name='user_progresses',
    )
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.NOT_STARTED, db_index=True,
    )
    mastery_state = models.CharField(
        max_length=15, choices=MasteryState.choices, default=MasteryState.NOT_STARTED, db_index=True,
    )
    viewed_at = models.DateTimeField(null=True, blank=True)
    best_quiz_score = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    attempts_count = models.PositiveIntegerField(default=0)
    skip_acknowledged = models.BooleanField(default=False)
    is_completed = models.BooleanField(default=False)
    completed_at = models.DateTimeField(null=True, blank=True)
    time_spent_minutes = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'lesson_progress'
        constraints = [
            models.UniqueConstraint(fields=['enrollment', 'lesson'], name='uniq_lesson_progress'),
        ]
        indexes = [
            models.Index(fields=['enrollment', 'is_completed']),
            models.Index(fields=['enrollment', 'mastery_state']),
        ]

    def __str__(self):
        return f'{self.enrollment.user.email} – {self.lesson.title} ({self.status})'


# ===========================================================================
# 7. Resource
# ===========================================================================

class Resource(models.Model):
    class ResourceType(models.TextChoices):
        NOTES = 'notes', 'Summary Notes'
        PDF = 'pdf', 'PDF Document'
        PPT = 'ppt', 'Presentation'
        MINDMAP = 'mindmap', 'Mind Map'
        VIDEO_SCRIPT = 'video_script', 'Video Script (JSON)'
        VIDEO = 'video', 'Video (MP4)'
        AUDIO = 'audio', 'Audio/Podcast (MP3)'
        IMAGE = 'image', 'Image (PNG)'
        REEL = 'reel', 'Short Reel'
        CODE_EXERCISE = 'code_exercise', 'Code Exercise'
        REMEDIATION = 'remediation', 'Remediation Notes'

    lesson = models.ForeignKey(Lesson, on_delete=models.CASCADE, related_name='resources')
    enrollment = models.ForeignKey(
        Enrollment, on_delete=models.CASCADE, related_name='resources', null=True, blank=True,
    )
    owner = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name='owned_resources', null=True, blank=True,
    )
    resource_type = models.CharField(max_length=15, choices=ResourceType.choices)
    title = models.CharField(max_length=255)
    content_text = models.TextField(blank=True, default='')
    content_json = models.JSONField(null=True, blank=True)
    file = models.FileField(upload_to='resources/%Y/%m/', blank=True, null=True)
    file_size_bytes = models.PositiveIntegerField(null=True, blank=True)
    duration_seconds = models.PositiveIntegerField(null=True, blank=True)
    is_generated = models.BooleanField(default=False)
    is_quarantined = models.BooleanField(default=False, db_index=True)
    generation_provider = models.CharField(max_length=50, blank=True, default='')
    generation_model = models.CharField(max_length=100, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'resources'
        indexes = [
            models.Index(fields=['lesson', 'resource_type']),
            models.Index(fields=['enrollment', 'resource_type']),
        ]

    def __str__(self):
        return f'{self.title} ({self.resource_type})'


# ===========================================================================
# 8. DocumentChunk (MySQL-backed RAG vector index with access metadata)
# ===========================================================================

class DocumentChunk(models.Model):
    """Stores chunked authoritative lesson text + Gemini embeddings in MySQL.

    Pre-filtering by ``course_id`` / ``lesson_id`` in SQL before cosine ranking
    guarantees strict user/enrollment access control with zero extra DB services.
    """

    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='document_chunks')
    enrollment = models.ForeignKey(
        Enrollment, on_delete=models.CASCADE, related_name='document_chunks', null=True, blank=True,
    )
    module = models.ForeignKey(
        Module, on_delete=models.CASCADE, related_name='document_chunks', null=True, blank=True,
    )
    lesson = models.ForeignKey(Lesson, on_delete=models.CASCADE, related_name='document_chunks')
    topic_name = models.CharField(max_length=255, db_index=True)
    chunk_index = models.PositiveIntegerField()
    content = models.TextField()
    content_hash = models.CharField(max_length=64, db_index=True)
    embedding_model = models.CharField(max_length=100)
    embedding = models.JSONField(default=list)
    metadata = models.JSONField(default=dict, blank=True)
    is_quarantined = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'document_chunks'
        ordering = ['lesson_id', 'chunk_index']
        constraints = [
            models.UniqueConstraint(
                fields=['lesson', 'chunk_index', 'embedding_model'],
                name='uniq_chunk_lesson_idx_model',
            ),
        ]
        indexes = [
            models.Index(fields=['course', 'lesson']),
            models.Index(fields=['enrollment', 'course', 'lesson']),
            models.Index(fields=['lesson', 'content_hash']),
        ]

    def __str__(self):
        return f'Chunk({self.lesson_id}#{self.chunk_index})'


# ===========================================================================
# 9. DiagnosticSession (server-side authoritative pre-assessment)
# ===========================================================================

class DiagnosticSession(models.Model):
    """Persists generated diagnostic questions & answer keys server-side.

    Learners only receive question text, topic, options, and difficulty_hint;
    correct_answer_index stays strictly on the server until after grading.
    """

    class Status(models.TextChoices):
        OPEN = 'open', 'Open'
        SUBMITTED = 'submitted', 'Submitted'
        EXPIRED = 'expired', 'Expired'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='diagnostic_sessions')
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='diagnostic_sessions')
    questions_data = models.JSONField(default=list)
    question_count_reasoning = models.TextField(blank=True, default='')
    scoring_metadata = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.OPEN, db_index=True)
    expires_at = models.DateTimeField(db_index=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'diagnostic_sessions'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', 'course', 'status']),
        ]

    def __str__(self):
        return f'DiagnosticSession({self.id})'


# ===========================================================================
# 10. Question, QuizAttempt, QuizAnswer
# ===========================================================================

class Question(models.Model):
    class Difficulty(models.TextChoices):
        EASY = 'easy', 'Easy'
        INTERMEDIATE = 'intermediate', 'Intermediate'
        DIFFICULT = 'difficult', 'Difficult'

    class QuestionType(models.TextChoices):
        DIAGNOSTIC = 'diagnostic', 'Diagnostic Assessment'
        TOPIC_QUIZ = 'topic_quiz', 'Topic Quiz'
        REMEDIATION = 'remediation', 'Remediation Practice'
        FINAL_QUIZ = 'final_quiz', 'Final Quiz'
        CODE_PROBLEM = 'code_problem', 'Code Problem'

    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='questions')
    enrollment = models.ForeignKey(
        Enrollment, on_delete=models.CASCADE, related_name='questions', null=True, blank=True,
    )
    module = models.ForeignKey(
        Module, on_delete=models.CASCADE, related_name='questions', null=True, blank=True,
    )
    lesson = models.ForeignKey(
        Lesson, on_delete=models.CASCADE, related_name='questions', null=True, blank=True,
    )
    primary_concept = models.ForeignKey(
        'Concept', on_delete=models.SET_NULL, related_name='questions', null=True, blank=True,
    )
    concept_slug = models.CharField(max_length=120, blank=True, default='', db_index=True)
    question_type = models.CharField(max_length=15, choices=QuestionType.choices)
    difficulty = models.CharField(max_length=15, choices=Difficulty.choices)
    question_text = models.TextField()
    options = models.JSONField(help_text='List of option strings')
    correct_answer_index = models.PositiveSmallIntegerField()
    explanation = models.TextField(blank=True, default='')
    is_generated = models.BooleanField(default=False)
    is_quarantined = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'questions'
        indexes = [
            models.Index(fields=['course', 'question_type']),
            models.Index(fields=['enrollment', 'lesson', 'question_type']),
            models.Index(fields=['module', 'question_type']),
            models.Index(fields=['lesson', 'question_type']),
        ]

    def __str__(self):
        return f'[{self.question_type}] {self.question_text[:60]}'


class QuizSession(models.Model):
    """Server-authoritative quiz attempt session preventing replay & cross-lesson bypass (IND-02)."""

    class SessionType(models.TextChoices):
        TOPIC_QUIZ = 'topic_quiz', 'Topic Quiz'
        REMEDIATION_PRACTICE = 'remediation_practice', 'Remediation Practice'

    class Status(models.TextChoices):
        OPEN = 'open', 'Open'
        SUBMITTED = 'submitted', 'Submitted'
        EXPIRED = 'expired', 'Expired'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='quiz_sessions')
    enrollment = models.ForeignKey(Enrollment, on_delete=models.CASCADE, related_name='quiz_sessions')
    module = models.ForeignKey(Module, on_delete=models.CASCADE, related_name='quiz_sessions', null=True, blank=True)
    lesson = models.ForeignKey(Lesson, on_delete=models.CASCADE, related_name='quiz_sessions', null=True, blank=True)
    remediation_record = models.ForeignKey(
        'RemediationRecord', on_delete=models.CASCADE, related_name='quiz_sessions', null=True, blank=True,
    )
    session_type = models.CharField(max_length=24, choices=SessionType.choices, default=SessionType.TOPIC_QUIZ)
    question_ids = models.JSONField(default=list)
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.OPEN, db_index=True)
    expires_at = models.DateTimeField(db_index=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'quiz_sessions'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', 'enrollment', 'status']),
            models.Index(fields=['enrollment', 'lesson', 'session_type']),
        ]

    def __str__(self):
        return f'QuizSession({self.id}, {self.session_type}, {self.status})'


class QuizAttempt(models.Model):
    class AttemptType(models.TextChoices):
        DIAGNOSTIC = 'diagnostic', 'Diagnostic Assessment'
        TOPIC_QUIZ = 'topic_quiz', 'Topic Quiz'
        FINAL_QUIZ = 'final_quiz', 'Final Quiz'

    enrollment = models.ForeignKey(
        Enrollment, on_delete=models.CASCADE, related_name='quiz_attempts',
    )
    quiz_session = models.OneToOneField(
        QuizSession, on_delete=models.SET_NULL, related_name='attempt', null=True, blank=True,
    )
    module = models.ForeignKey(
        Module, on_delete=models.CASCADE, related_name='quiz_attempts', null=True, blank=True,
    )
    lesson = models.ForeignKey(
        Lesson, on_delete=models.CASCADE, related_name='quiz_attempts', null=True, blank=True,
    )
    attempt_type = models.CharField(max_length=15, choices=AttemptType.choices)
    score_percent = models.DecimalField(max_digits=5, decimal_places=2, default=0.00)
    passed = models.BooleanField(default=False)
    pass_threshold = models.PositiveSmallIntegerField(default=80)
    diagnosis_confidence = models.CharField(max_length=12, blank=True, default='')
    total_questions = models.PositiveSmallIntegerField(default=0)
    correct_answers = models.PositiveSmallIntegerField(default=0)
    time_taken_seconds = models.PositiveIntegerField(null=True, blank=True)
    weak_areas = models.JSONField(default=list, blank=True)
    started_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'quiz_attempts'
        indexes = [
            models.Index(fields=['enrollment', 'attempt_type']),
        ]

    def __str__(self):
        return f'{self.enrollment} – {self.attempt_type} ({self.score_percent}%)'


class QuizAnswer(models.Model):
    attempt = models.ForeignKey(
        QuizAttempt, on_delete=models.CASCADE, related_name='answers',
    )
    question = models.ForeignKey(
        Question, on_delete=models.CASCADE, related_name='user_answers',
    )
    selected_option_index = models.SmallIntegerField(null=True, blank=True)
    is_correct = models.BooleanField(default=False)
    response_time_seconds = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        db_table = 'quiz_answers'
        constraints = [
            models.UniqueConstraint(fields=['attempt', 'question'], name='uniq_quiz_answer_attempt_q'),
        ]

    def __str__(self):
        return f'Q{self.question_id} → {"✓" if self.is_correct else "✗"}'


# ===========================================================================
# 11. Coding Lab
# ===========================================================================

class CodingProblem(models.Model):
    class Language(models.TextChoices):
        PYTHON = 'python', 'Python'

    class Difficulty(models.TextChoices):
        EASY = 'easy', 'Easy'
        INTERMEDIATE = 'intermediate', 'Intermediate'
        DIFFICULT = 'difficult', 'Difficult'

    class VerificationStatus(models.TextChoices):
        DRAFT = 'draft', 'Draft'
        UNVERIFIED = 'unverified', 'Unverified Practice'
        STATIC_CHECKED = 'static_checked', 'Static Checked'
        ORACLE_VERIFIED = 'oracle_verified', 'Oracle Verified'
        VERIFIED = 'verified', 'Sandbox Verified'
        INVALID = 'invalid', 'Invalid'

    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='coding_problems')
    enrollment = models.ForeignKey(
        Enrollment, on_delete=models.CASCADE, related_name='coding_problems', null=True, blank=True,
    )
    module = models.ForeignKey(
        Module, on_delete=models.CASCADE, related_name='coding_problems', null=True, blank=True,
    )
    lesson = models.ForeignKey(
        Lesson, on_delete=models.CASCADE, related_name='coding_problems', null=True, blank=True,
    )
    primary_concept = models.ForeignKey(
        'Concept', on_delete=models.SET_NULL, related_name='coding_problems', null=True, blank=True,
    )
    concept_slug = models.CharField(max_length=120, blank=True, default='', db_index=True)
    title = models.CharField(max_length=255)
    problem_statement = models.TextField()
    starter_code = models.TextField(blank=True, default='')
    reference_solution = models.TextField(blank=True, default='')
    explanation = models.TextField(blank=True, default='')
    examples = models.JSONField(default=list, blank=True)
    oracle_key = models.CharField(max_length=64, blank=True, default='', db_index=True)
    floating_point_tolerance = models.FloatField(default=1e-4)
    language = models.CharField(max_length=20, choices=Language.choices, default=Language.PYTHON)
    difficulty = models.CharField(max_length=15, choices=Difficulty.choices, default=Difficulty.INTERMEDIATE)
    constraints = models.JSONField(default=dict, blank=True)
    hints = models.JSONField(default=list, blank=True)
    is_generated = models.BooleanField(default=False)
    is_quarantined = models.BooleanField(default=False, db_index=True)
    is_verified = models.BooleanField(default=False)
    verification_status = models.CharField(
        max_length=16,
        choices=VerificationStatus.choices,
        default=VerificationStatus.UNVERIFIED,
        db_index=True,
    )
    verification_notes = models.TextField(blank=True, default='')
    generation_provider = models.CharField(max_length=50, blank=True, default='')
    generation_model = models.CharField(max_length=100, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'coding_problems'
        indexes = [
            models.Index(fields=['course', 'language']),
            models.Index(fields=['lesson', '-created_at']),
        ]

    def __str__(self):
        return f'{self.title} ({self.language})'


class CodingTestCase(models.Model):
    problem = models.ForeignKey(CodingProblem, on_delete=models.CASCADE, related_name='test_cases')
    input_data = models.TextField(blank=True, default='')
    expected_output = models.TextField(blank=True, default='')
    explanation = models.TextField(blank=True, default='')
    is_hidden = models.BooleanField(default=False)
    weight = models.DecimalField(max_digits=5, decimal_places=2, default=1.00)
    order = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'coding_test_cases'
        ordering = ['order', 'id']
        indexes = [
            models.Index(fields=['problem', 'is_hidden']),
        ]

    def __str__(self):
        visibility = 'hidden' if self.is_hidden else 'visible'
        return f'{self.problem_id} test#{self.order} ({visibility})'


class CodeSubmission(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        RUNNING = 'running', 'Running'
        COMPLETED = 'completed', 'Completed'
        FAILED = 'failed', 'Failed'
        DISABLED = 'disabled', 'Runner Disabled'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='code_submissions')
    enrollment = models.ForeignKey(
        Enrollment, on_delete=models.CASCADE, related_name='code_submissions',
    )
    problem = models.ForeignKey(
        CodingProblem, on_delete=models.CASCADE, related_name='submissions',
    )
    language = models.CharField(
        max_length=20, choices=CodingProblem.Language.choices, default=CodingProblem.Language.PYTHON,
    )
    source_code = models.TextField()
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.PENDING)
    score_percent = models.DecimalField(max_digits=5, decimal_places=2, default=0.00)
    passed_tests = models.PositiveSmallIntegerField(default=0)
    total_tests = models.PositiveSmallIntegerField(default=0)
    feedback = models.JSONField(default=dict, blank=True)
    error_message = models.TextField(blank=True, default='')
    submitted_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'code_submissions'
        indexes = [
            models.Index(fields=['user', '-submitted_at']),
            models.Index(fields=['problem', '-submitted_at']),
            models.Index(fields=['enrollment', '-submitted_at']),
        ]

    def __str__(self):
        return f'{self.user.email} -> {self.problem_id} ({self.status})'


class CodeExecutionTask(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        PROCESSING = 'processing', 'Processing'
        COMPLETED = 'completed', 'Completed'
        FAILED = 'failed', 'Failed'
        DISABLED = 'disabled', 'Runner Disabled'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    submission = models.OneToOneField(
        CodeSubmission, on_delete=models.CASCADE, related_name='execution_task',
    )
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.PENDING)
    progress_message = models.TextField(blank=True, default='')
    result_data = models.JSONField(default=dict, blank=True)
    error_message = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'code_execution_tasks'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.submission_id} ({self.status})'


# ===========================================================================
# 12. ModuleProgress, LearningRoadmap, PersonalizedSyllabus
# ===========================================================================

class ModuleProgress(models.Model):
    class Status(models.TextChoices):
        LOCKED = 'locked', 'Locked'
        IN_PROGRESS = 'in_progress', 'In Progress'
        NEEDS_REVIEW = 'needs_review', 'Needs Review'
        COMPLETED = 'completed', 'Completed'

    enrollment = models.ForeignKey(
        Enrollment, on_delete=models.CASCADE, related_name='module_progresses',
    )
    module = models.ForeignKey(
        Module, on_delete=models.CASCADE, related_name='user_progresses',
    )
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.LOCKED)
    progress_percent = models.DecimalField(max_digits=5, decimal_places=2, default=0.00)
    best_score_percent = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    mastered_topics_count = models.PositiveIntegerField(default=0)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    time_spent_minutes = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'module_progress'
        constraints = [
            models.UniqueConstraint(fields=['enrollment', 'module'], name='uniq_module_progress'),
            models.CheckConstraint(
                condition=Q(progress_percent__gte=0) & Q(progress_percent__lte=100),
                name='chk_module_progress_range',
            ),
        ]

    def __str__(self):
        return f'{self.enrollment} – {self.module.title} ({self.status})'


class LearningRoadmap(models.Model):
    """DEPRECATED (Phase B): Retained non-destructively for historical reads.

    Active adaptive paths use PersonalizedSyllabus + CourseConcept + ConceptPrerequisite.
    """
    enrollment = models.ForeignKey(
        Enrollment, on_delete=models.CASCADE, related_name='roadmaps',
    )
    version = models.PositiveIntegerField(default=1)
    roadmap_data = models.JSONField(default=dict)
    generated_by_model = models.CharField(max_length=100, default='gemini-2.5-flash')
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'learning_roadmaps'
        indexes = [
            models.Index(fields=['enrollment', 'is_active']),
        ]
        ordering = ['-version']

    def __str__(self):
        return f'{self.enrollment} – v{self.version}'


class PersonalizedSyllabus(models.Model):
    enrollment = models.OneToOneField(
        Enrollment, on_delete=models.CASCADE, related_name='syllabus',
    )
    syllabus_data = models.JSONField(default=dict)
    generated_by_model = models.CharField(max_length=100, default='gemini-2.5-flash')
    review_status = models.CharField(max_length=20, default='approved')
    prompt_version = models.CharField(max_length=20, default='2.0.0')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'personalized_syllabi'
        verbose_name_plural = 'Personalized syllabi'

    def __str__(self):
        return f'Syllabus for {self.enrollment}'

    @property
    def total_modules(self) -> int:
        return len(self.syllabus_data.get('modules', []))

    @property
    def total_topics(self) -> int:
        return sum(len(m.get('topics', [])) for m in self.syllabus_data.get('modules', []))


# ===========================================================================
# 13. UserAchievement & ActivityLog
# ===========================================================================

class UserAchievement(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='achievements')
    achievement = models.ForeignKey(
        Achievement, on_delete=models.CASCADE, related_name='user_achievements',
    )
    earned_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'user_achievements'
        constraints = [
            models.UniqueConstraint(fields=['user', 'achievement'], name='uniq_user_achievement'),
        ]

    def __str__(self):
        return f'{self.user.email} – {self.achievement.name}'


class ActivityLog(models.Model):
    class ActivityType(models.TextChoices):
        ACCOUNT_CREATED = 'account_created', 'Account Created'
        LOGOUT = 'logout', 'Logged Out'
        PROFILE_UPDATED = 'profile_updated', 'Profile Updated'
        PREFERENCES_UPDATED = 'preferences_updated', 'Preferences Updated'
        MODULE_COMPLETED = 'module_completed', 'Module Completed'
        COURSE_STARTED = 'course_started', 'Course Started'
        ASSESSMENT_PASSED = 'assessment_passed', 'Assessment Passed'
        QUIZ_COMPLETED = 'quiz_completed', 'Quiz Completed'
        QUIZ_FAILED = 'quiz_failed', 'Quiz Needs Review'
        LESSON_VIEWED = 'lesson_viewed', 'Lesson Studied'
        TOPIC_SKIPPED = 'topic_skipped', 'Topic Skipped Ahead'
        REMEDIATION_GENERATED = 'remediation_generated', 'Remediation Generated'
        STUDY_SESSION = 'study_session', 'Study Session'
        ACHIEVEMENT_EARNED = 'achievement_earned', 'Achievement Earned'
        COURSE_COMPLETED = 'course_completed', 'Course Completed'
        PODCAST_GENERATED = 'podcast_generated', 'Podcast Generated'
        VIDEO_GENERATED = 'video_generated', 'Video Generated'
        MINDMAP_GENERATED = 'mindmap_generated', 'Mind Map Generated'
        CODING_SUBMITTED = 'coding_submitted', 'Coding Submitted'

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='activity_logs')
    activity_type = models.CharField(max_length=30, choices=ActivityType.choices, db_index=True)
    title = models.CharField(max_length=255, default='')
    description = models.TextField(blank=True, default='')
    metadata = models.JSONField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = 'activity_logs'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', '-created_at']),
        ]

    def __str__(self):
        return f'{self.user.email} – {self.title or self.activity_type}'


# ===========================================================================
# 13b. StudySession (real active study duration tracking — PQA-10)
# ===========================================================================

class StudySession(models.Model):
    """Tracks bounded active study heartbeats per learner & enrollment."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='study_sessions')
    enrollment = models.ForeignKey(Enrollment, on_delete=models.CASCADE, related_name='study_sessions')
    lesson = models.ForeignKey(Lesson, on_delete=models.SET_NULL, related_name='study_sessions', null=True, blank=True)
    started_at = models.DateTimeField(auto_now_add=True)
    last_heartbeat_at = models.DateTimeField(auto_now_add=True)
    duration_seconds = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = 'study_sessions'
        indexes = [
            models.Index(fields=['user', '-last_heartbeat_at']),
            models.Index(fields=['enrollment', '-last_heartbeat_at']),
        ]

    def __str__(self):
        return f'StudySession({self.user_id}, enr={self.enrollment_id}, {self.duration_seconds}s)'


# ===========================================================================
# 14. Background Tasks (with explicit owner FKs for authorization)
# ===========================================================================

class VideoTask(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        PROCESSING = 'processing', 'Processing'
        COMPLETED = 'completed', 'Completed'
        FAILED = 'failed', 'Failed'
        CANCELLED = 'cancelled', 'Cancelled'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name='video_tasks', null=True, blank=True,
    )
    lesson = models.ForeignKey(
        Lesson, on_delete=models.SET_NULL, related_name='video_tasks', null=True, blank=True,
    )
    topic = models.CharField(max_length=255)
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.PENDING, db_index=True)
    progress_message = models.TextField(blank=True, default='')
    script_data = models.JSONField(null=True, blank=True)
    video_file = models.FileField(upload_to='videos/', blank=True, null=True)
    duration_seconds = models.PositiveIntegerField(null=True, blank=True)
    celery_task_id = models.CharField(max_length=255, blank=True, default='')
    idempotency_key = models.CharField(max_length=128, blank=True, default='', db_index=True)
    error_message = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'video_tasks'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['owner', '-created_at']),
        ]

    def __str__(self):
        return f'{self.topic} ({self.status})'


class CoursePlanningTask(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        PROCESSING = 'processing', 'Processing'
        COMPLETED = 'completed', 'Completed'
        FAILED = 'failed', 'Failed'
        CANCELLED = 'cancelled', 'Cancelled'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name='course_planning_tasks', null=True, blank=True,
    )
    course_title = models.CharField(max_length=255)
    course_description = models.TextField()
    category = models.CharField(max_length=50, choices=Course.CATEGORY_CHOICES, default='other')
    difficulty_level = models.CharField(
        max_length=20, choices=Course.DIFFICULTY_CHOICES, default='beginner',
    )
    estimated_duration = models.PositiveIntegerField(default=60)
    thumbnail = models.URLField(blank=True, default='')
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.PENDING, db_index=True)
    progress_message = models.TextField(blank=True, default='')
    result_data = models.JSONField(null=True, blank=True)
    created_courses = models.JSONField(null=True, blank=True)
    celery_task_id = models.CharField(max_length=255, blank=True, default='')
    idempotency_key = models.CharField(max_length=128, blank=True, default='', db_index=True)
    error_message = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'course_planning_tasks'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['owner', '-created_at']),
        ]

    def __str__(self):
        return f'{self.course_title} ({self.status})'


# ===========================================================================
# 15. ChatHistory (scoped by enrollment & topic, stores RAG citations)
# ===========================================================================

class ChatHistory(models.Model):
    class Role(models.TextChoices):
        USER = 'user', 'User'
        ASSISTANT = 'assistant', 'Assistant'

    enrollment = models.ForeignKey(
        Enrollment, on_delete=models.CASCADE, related_name='chat_messages',
    )
    role = models.CharField(max_length=10, choices=Role.choices)
    content = models.TextField()
    topic_name = models.CharField(max_length=255, blank=True, default='', db_index=True)
    tutor_mode = models.CharField(max_length=16, blank=True, default='explain')
    rewritten_query = models.TextField(blank=True, default='')
    citations = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'chat_history'
        ordering = ['created_at']
        indexes = [
            models.Index(fields=['enrollment', 'topic_name', 'created_at']),
        ]

    def __str__(self):
        return f'{self.enrollment.user.email} - {self.role} - {self.created_at}'


# ===========================================================================
# 16. TokenUsage (centralized AI observability from LangChain callbacks)
# ===========================================================================

class TokenUsage(models.Model):
    class ActivityType(models.TextChoices):
        QUIZ = 'quiz', 'Quiz Generation'
        VIDEO_GENERATION = 'video_generation', 'Video Generation'
        MINDMAP = 'mindmap', 'Mind Map Generation'
        CHAT = 'chat', 'Chat / Q&A'
        CODING = 'coding', 'Coding Problem'
        SAMPLE_CODE = 'sample_code', 'Sample Code'
        NOTES = 'notes', 'Notes Generation'
        PODCAST = 'podcast', 'Podcast Generation'
        ASSESSMENT = 'assessment', 'Assessment'
        SYLLABUS = 'syllabus', 'Syllabus Generation'
        COURSE_PLANNING = 'course_planning', 'Course Planning'
        REMEDIATION = 'remediation', 'Remediation Content'
        DYNAMIC_SCRIPT = 'dynamic_script', 'Dynamic Script'
        CONTENT_REVIEW = 'content_review', 'Content Review'
        EMBEDDING = 'embedding', 'RAG Embeddings'
        TTS = 'tts', 'Speech Synthesis (TTS)'

    class Status(models.TextChoices):
        SUCCESS = 'success', 'Success'
        ERROR = 'error', 'Error'

    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name='token_usages', null=True, blank=True,
    )
    activity_type = models.CharField(max_length=25, choices=ActivityType.choices, db_index=True)
    provider = models.CharField(max_length=40, default='google_gemini', db_index=True)
    model_name = models.CharField(max_length=100, blank=True, default='')
    prompt_version = models.CharField(max_length=20, blank=True, default='')
    input_tokens = models.PositiveIntegerField(default=0)
    output_tokens = models.PositiveIntegerField(default=0)
    latency_ms = models.PositiveIntegerField(default=0)
    retry_count = models.PositiveSmallIntegerField(default=0)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.SUCCESS)
    error_type = models.CharField(max_length=100, blank=True, default='')
    is_estimated = models.BooleanField(
        default=False,
        help_text='False when reported directly by provider usage_metadata; True only for fallback estimates.',
    )
    metadata = models.JSONField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = 'token_usage'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', 'activity_type']),
            models.Index(fields=['activity_type', '-created_at']),
            models.Index(fields=['provider', 'model_name']),
        ]

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens

    def __str__(self):
        user_label = self.user.email if self.user else 'system'
        return f'{user_label} – {self.provider}/{self.model_name} – {self.activity_type} – {self.total_tokens}'


class AIQuotaReservation(models.Model):
    """Atomic pre-call token reservation preventing concurrent daily quota TOCTOU overshoot (SEC-08)."""

    class Status(models.TextChoices):
        RESERVED = 'reserved', 'Reserved'
        SETTLED = 'settled', 'Settled'
        RELEASED = 'released', 'Released'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='quota_reservations')
    estimated_tokens = models.PositiveIntegerField(default=0)
    actual_tokens = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.RESERVED, db_index=True)
    expires_at = models.DateTimeField(db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    settled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'ai_quota_reservations'
        indexes = [
            models.Index(fields=['user', 'status', 'expires_at']),
        ]

    def __str__(self):
        return f'QuotaReservation({self.user_id}, {self.status}, est={self.estimated_tokens})'


# ===========================================================================
# 17. Concept Knowledge Graph & Learner Mastery Engine (Phase B: PQA-16)
# ===========================================================================

class Concept(models.Model):
    """Canonical educational concept with stable slug preventing LLM-driven duplicates."""

    class Difficulty(models.TextChoices):
        BEGINNER = 'beginner', 'Beginner'
        INTERMEDIATE = 'intermediate', 'Intermediate'
        ADVANCED = 'advanced', 'Advanced'

    slug = models.SlugField(max_length=120, unique=True, db_index=True)
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, default='')
    domain = models.CharField(max_length=50, default='other', db_index=True)
    difficulty = models.CharField(
        max_length=15, choices=Difficulty.choices, default=Difficulty.BEGINNER,
    )
    learning_objective = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'concepts'
        ordering = ['domain', 'title']

    def __str__(self):
        return f'{self.title} ({self.slug})'


class ConceptAlias(models.Model):
    """Maps variant AI-generated concept names onto one canonical Concept."""

    alias_normalized = models.CharField(max_length=200, unique=True, db_index=True)
    concept = models.ForeignKey(Concept, on_delete=models.CASCADE, related_name='aliases')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'concept_aliases'

    def __str__(self):
        return f'{self.alias_normalized} -> {self.concept.slug}'


class CourseConcept(models.Model):
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='course_concepts')
    concept = models.ForeignKey(Concept, on_delete=models.CASCADE, related_name='course_links')
    order = models.PositiveIntegerField(default=1)
    is_core = models.BooleanField(default=True)

    class Meta:
        db_table = 'course_concepts'
        ordering = ['order', 'id']
        constraints = [
            models.UniqueConstraint(fields=['course', 'concept'], name='uniq_course_concept'),
        ]


class LessonConcept(models.Model):
    lesson = models.ForeignKey(Lesson, on_delete=models.CASCADE, related_name='lesson_concepts')
    concept = models.ForeignKey(Concept, on_delete=models.CASCADE, related_name='lesson_links')
    coverage_weight = models.DecimalField(max_digits=4, decimal_places=2, default=1.00)

    class Meta:
        db_table = 'lesson_concepts'
        constraints = [
            models.UniqueConstraint(fields=['lesson', 'concept'], name='uniq_lesson_concept'),
        ]


class ConceptPrerequisite(models.Model):
    """Directed edge (prerequisite -> concept) enforced acyclic in concept_service."""

    concept = models.ForeignKey(Concept, on_delete=models.CASCADE, related_name='prerequisite_edges')
    prerequisite = models.ForeignKey(Concept, on_delete=models.CASCADE, related_name='unlocks_edges')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'concept_prerequisites'
        constraints = [
            models.UniqueConstraint(fields=['concept', 'prerequisite'], name='uniq_concept_prereq'),
            models.CheckConstraint(
                condition=~Q(concept=F('prerequisite')),
                name='chk_no_self_prerequisite',
            ),
        ]

    def __str__(self):
        return f'{self.prerequisite.slug} -> {self.concept.slug}'


class LearnerConceptMastery(models.Model):
    """Deterministic, server-authoritative mastery estimate per (user, concept).

    NOTE: Heuristic scoring rules — NOT psychometrically/IRT calibrated.
    """

    class State(models.TextChoices):
        NOT_ASSESSED = 'not_assessed', 'Not Assessed'
        ATTEMPTED = 'attempted', 'Attempted'
        DEVELOPING = 'developing', 'Developing'
        PROFICIENT = 'proficient', 'Proficient'
        MASTERED = 'mastered', 'Mastered'
        NEEDS_REINFORCEMENT = 'needs_reinforcement', 'Needs Reinforcement'

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='concept_masteries')
    concept = models.ForeignKey(Concept, on_delete=models.CASCADE, related_name='learner_masteries')
    state = models.CharField(
        max_length=24, choices=State.choices, default=State.NOT_ASSESSED, db_index=True,
    )
    mastery_score = models.DecimalField(max_digits=5, decimal_places=2, default=0.00)
    confidence = models.DecimalField(max_digits=4, decimal_places=2, default=0.00)
    evidence_count = models.PositiveIntegerField(default=0)
    correct_count = models.PositiveIntegerField(default=0)
    incorrect_count = models.PositiveIntegerField(default=0)
    uncertain_count = models.PositiveIntegerField(default=0)
    contradiction_flag = models.BooleanField(default=False)
    misconception_counts = models.JSONField(default=dict, blank=True)
    interval_days = models.PositiveIntegerField(default=1)
    next_review_at = models.DateTimeField(null=True, blank=True, db_index=True)
    last_assessed_at = models.DateTimeField(null=True, blank=True)
    explanation_summary = models.TextField(blank=True, default='')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'learner_concept_mastery'
        constraints = [
            models.UniqueConstraint(fields=['user', 'concept'], name='uniq_learner_concept_mastery'),
            models.CheckConstraint(
                condition=Q(mastery_score__gte=0) & Q(mastery_score__lte=100),
                name='chk_concept_mastery_score_range',
            ),
            models.CheckConstraint(
                condition=Q(confidence__gte=0) & Q(confidence__lte=1),
                name='chk_concept_confidence_range',
            ),
        ]
        indexes = [
            models.Index(fields=['user', 'state']),
            models.Index(fields=['user', 'next_review_at']),
        ]

    def __str__(self):
        return f'{self.user_id}:{self.concept.slug}={self.state} ({self.mastery_score}%)'


class MasteryEvidence(models.Model):
    """Immutable append-only ledger backing every deterministic mastery calculation."""

    class SourceType(models.TextChoices):
        DIAGNOSTIC = 'diagnostic', 'Diagnostic Assessment'
        TOPIC_QUIZ = 'topic_quiz', 'Topic Quiz'
        FOLLOW_UP_PRACTICE = 'follow_up_practice', 'Follow-Up Practice'
        REMEDIATION_CHECK = 'remediation_check', 'Remediation Check'

    class Outcome(models.TextChoices):
        CORRECT = 'correct', 'Correct'
        INCORRECT = 'incorrect', 'Incorrect'
        UNCERTAIN = 'uncertain', 'Uncertain / IDK'
        UNANSWERED = 'unanswered', 'Unanswered'

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='mastery_evidence')
    concept = models.ForeignKey(Concept, on_delete=models.CASCADE, related_name='evidence_items')
    enrollment = models.ForeignKey(
        Enrollment, on_delete=models.CASCADE, related_name='mastery_evidence', null=True, blank=True,
    )
    lesson = models.ForeignKey(
        Lesson, on_delete=models.SET_NULL, related_name='mastery_evidence', null=True, blank=True,
    )
    quiz_attempt = models.ForeignKey(
        QuizAttempt, on_delete=models.SET_NULL, related_name='mastery_evidence', null=True, blank=True,
    )
    question = models.ForeignKey(
        Question, on_delete=models.SET_NULL, related_name='mastery_evidence', null=True, blank=True,
    )
    source_type = models.CharField(max_length=24, choices=SourceType.choices, db_index=True)
    difficulty = models.CharField(max_length=15, choices=Concept.Difficulty.choices, default=Concept.Difficulty.BEGINNER)
    outcome = models.CharField(max_length=15, choices=Outcome.choices)
    quality_weight = models.DecimalField(max_digits=4, decimal_places=2, default=1.00)
    idempotency_key = models.CharField(max_length=160, unique=True, null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    recorded_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = 'mastery_evidence'
        ordering = ['-recorded_at']
        indexes = [
            models.Index(fields=['user', 'concept', '-recorded_at']),
            models.Index(fields=['enrollment', '-recorded_at']),
        ]


class RemediationRecord(models.Model):
    """Structured, deduplicated, persisted remediation plan linked to mastery evidence."""

    class Status(models.TextChoices):
        OPEN = 'open', 'Open'
        PRACTICING = 'practicing', 'Practicing'
        RESOLVED = 'resolved', 'Resolved'

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='remediation_records')
    enrollment = models.ForeignKey(Enrollment, on_delete=models.CASCADE, related_name='remediation_records')
    lesson = models.ForeignKey(Lesson, on_delete=models.CASCADE, related_name='remediation_records')
    concept = models.ForeignKey(Concept, on_delete=models.SET_NULL, related_name='remediation_records', null=True, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.OPEN, db_index=True)
    evidence_summary = models.TextField(blank=True, default='')
    weak_areas = models.JSONField(default=list, blank=True)
    likely_misconception = models.TextField(blank=True, default='')
    uncertainty_note = models.TextField(blank=True, default='')
    alternative_explanation = models.TextField(blank=True, default='')
    worked_example = models.TextField(blank=True, default='')
    follow_up_question_ids = models.JSONField(default=list, blank=True)
    attempt_count = models.PositiveIntegerField(default=0)
    dedup_hash = models.CharField(max_length=64, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'remediation_records'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['enrollment', 'lesson', 'status']),
            models.Index(fields=['user', 'dedup_hash']),
        ]


# ===========================================================================
# 18. Shared Multimedia Job Lifecycle (Phase C: PQA-04, PQA-05)
# ===========================================================================

class MultimediaJob(models.Model):
    """Unified durable state machine for educational video and podcast generation."""

    class JobType(models.TextChoices):
        VIDEO = 'video', 'Educational Video'
        PODCAST = 'podcast', 'Educational Podcast'

    class Status(models.TextChoices):
        QUEUED = 'queued', 'Queued'
        PLANNING = 'planning', 'Planning'
        VALIDATING = 'validating', 'Validating'
        SYNTHESIZING_AUDIO = 'synthesizing_audio', 'Synthesizing Audio'
        RENDERING = 'rendering', 'Rendering Media'
        FINAL_VALIDATION = 'final_validation', 'Final Validation'
        COMPLETED = 'completed', 'Completed'
        FAILED = 'failed', 'Failed'
        CANCELLED = 'cancelled', 'Cancelled'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    job_type = models.CharField(max_length=16, choices=JobType.choices, db_index=True)
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name='multimedia_jobs')
    enrollment = models.ForeignKey(
        Enrollment, on_delete=models.SET_NULL, related_name='multimedia_jobs', null=True, blank=True,
    )
    lesson = models.ForeignKey(
        Lesson, on_delete=models.SET_NULL, related_name='multimedia_jobs', null=True, blank=True,
    )
    resource = models.ForeignKey(
        Resource, on_delete=models.SET_NULL, related_name='multimedia_jobs', null=True, blank=True,
    )
    topic = models.CharField(max_length=255)
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.QUEUED, db_index=True)
    execution_backend = models.CharField(max_length=24, default='celery')
    progress_percent = models.PositiveSmallIntegerField(default=0)
    progress_message = models.TextField(blank=True, default='Queued.')
    current_stage = models.CharField(max_length=32, blank=True, default='queued')
    stages_completed = models.JSONField(default=list, blank=True)
    idempotency_key = models.CharField(max_length=128, blank=True, default='', db_index=True)
    celery_task_id = models.CharField(max_length=255, blank=True, default='')
    request_params = models.JSONField(default=dict, blank=True)
    artifact_file = models.FileField(upload_to='multimedia/%Y/%m/', blank=True, null=True)
    captions_file = models.FileField(upload_to='multimedia/%Y/%m/', blank=True, null=True)
    storyboard_data = models.JSONField(null=True, blank=True)
    transcript_data = models.JSONField(null=True, blank=True)
    chapters_data = models.JSONField(null=True, blank=True)
    quality_report = models.JSONField(null=True, blank=True)
    duration_seconds = models.PositiveIntegerField(null=True, blank=True)
    retry_count = models.PositiveSmallIntegerField(default=0)
    cancel_requested = models.BooleanField(default=False)
    error_message = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'multimedia_jobs'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['owner', 'job_type', '-created_at']),
            models.Index(fields=['lesson', 'job_type', '-created_at']),
            models.Index(fields=['owner', 'idempotency_key']),
        ]

    def __str__(self):
        return f'{self.job_type}:{self.id} ({self.status} {self.progress_percent}%)'
