from api.models import Course, Lesson, Module, User


def create_user(email: str, password: str, *, is_staff: bool = False) -> User:
    return User.objects.create_user(
        email=email,
        full_name=email.split('@')[0],
        password=password,
        is_staff=is_staff,
    )


def create_course_tree(title: str, *, content: str = 'Sample content', creator=None):
    course = Course.objects.create(
        name=title,
        title=title,
        description=f'Learn {title} deeply.',
        category='ai_ml',
        difficulty_level='beginner',
        is_sub_topic=True,
        created_by=creator,
    )
    module = Module.objects.create(course=course, title=f'{title} Module 1', order=1)
    lesson = Lesson.objects.create(module=module, title=f'{title} Lesson 1', order=1, content=content)
    return course, module, lesson
