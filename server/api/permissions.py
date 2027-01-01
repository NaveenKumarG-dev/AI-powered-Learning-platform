"""Centralized RBAC & strict multi-tenant object-level permission classes (IND-01)."""

from rest_framework import permissions


def _is_staff(user) -> bool:
    return bool(user and user.is_authenticated and (user.is_staff or user.is_superuser))


class IsAdminOrReadOnly(permissions.BasePermission):
    """Allow authenticated read access; restrict mutations to staff/superusers."""

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if request.method in permissions.SAFE_METHODS:
            return True
        return _is_staff(request.user)


class IsAdminOrPublicReadCatalog(permissions.BasePermission):
    """Allow public GET on catalog browsing; restrict mutations to staff/creator."""

    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        return bool(request.user and request.user.is_authenticated)

    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        if not request.user or not request.user.is_authenticated:
            return False
        if _is_staff(request.user):
            return True
        creator_id = getattr(obj, 'created_by_id', None)
        return creator_id is not None and creator_id == request.user.id


class IsAdminOrCourseOwner(permissions.BasePermission):
    """Strict isolation for Module/Lesson/Resource objects.

    - Quarantined legacy records (``is_quarantined=True``): staff-only for ALL methods.
    - Private enrollment/owner records: strictly owning learner or staff for ALL methods
      (unenrolled users and other learners enrolled in the same catalog course are denied).
    - Public catalog template records (``enrollment_id is None`` and not generated/quarantined):
      readable by authenticated users; writable only by course creator or staff.
    """

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated)

    def _course_owner_id(self, obj):
        if hasattr(obj, 'created_by_id'):
            return obj.created_by_id
        if hasattr(obj, 'course') and obj.course is not None:
            return getattr(obj.course, 'created_by_id', None)
        if hasattr(obj, 'module') and obj.module is not None:
            return getattr(obj.module.course, 'created_by_id', None)
        if hasattr(obj, 'lesson') and obj.lesson is not None:
            return getattr(obj.lesson.module.course, 'created_by_id', None)
        return None

    def _enrollment_user_id(self, obj):
        enr = getattr(obj, 'enrollment', None)
        if enr is not None:
            return enr.user_id
        if hasattr(obj, 'module') and obj.module is not None and obj.module.enrollment_id:
            return obj.module.enrollment.user_id
        if hasattr(obj, 'lesson') and obj.lesson is not None:
            if obj.lesson.enrollment_id:
                return obj.lesson.enrollment.user_id
            if obj.lesson.module.enrollment_id:
                return obj.lesson.module.enrollment.user_id
        return None

    def has_object_permission(self, request, view, obj):
        if _is_staff(request.user):
            return True
        if getattr(obj, 'is_quarantined', False):
            return False

        # Direct owner FK (e.g., Resource.owner)
        direct_owner_id = getattr(obj, 'owner_id', None)
        if direct_owner_id is not None:
            return direct_owner_id == request.user.id

        # Private enrollment-scoped content: strictly that learner only (read & write).
        enr_user_id = self._enrollment_user_id(obj)
        if enr_user_id is not None:
            return enr_user_id == request.user.id

        # Non-enrollment catalog template content
        if request.method in permissions.SAFE_METHODS:
            if getattr(obj, 'is_generated', False):
                owner_id = self._course_owner_id(obj)
                return owner_id is not None and owner_id == request.user.id
            return True

        owner_id = self._course_owner_id(obj)
        return owner_id is not None and owner_id == request.user.id


class IsOwnerOrAdmin(permissions.BasePermission):
    """Restrict access strictly to the owning user or staff/superusers."""

    def has_object_permission(self, request, view, obj):
        if not request.user or not request.user.is_authenticated:
            return False
        if request.user.is_staff or request.user.is_superuser:
            return True
        if hasattr(obj, 'user_id'):
            return obj.user_id == request.user.id
        if hasattr(obj, 'owner_id'):
            return obj.owner_id == request.user.id
        if hasattr(obj, 'enrollment'):
            return obj.enrollment.user_id == request.user.id
        if hasattr(obj, 'attempt'):
            return obj.attempt.enrollment.user_id == request.user.id
        return False


class IsStaffOnly(permissions.BasePermission):
    """Allow access strictly to staff or superusers."""

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and (request.user.is_staff or request.user.is_superuser)
        )
