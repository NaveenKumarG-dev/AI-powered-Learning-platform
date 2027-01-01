"""Centralized RBAC & object-level permission classes."""

from rest_framework import permissions


class IsAdminOrReadOnly(permissions.BasePermission):
    """Allow authenticated read access; restrict mutations to staff/superusers."""

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if request.method in permissions.SAFE_METHODS:
            return True
        return bool(request.user.is_staff or request.user.is_superuser)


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
        if request.user.is_staff or request.user.is_superuser:
            return True
        creator_id = getattr(obj, 'created_by_id', None)
        return creator_id is not None and creator_id == request.user.id


class IsAdminOrCourseOwner(permissions.BasePermission):
    """Allow read for enrolled/public catalog viewers; write only by course creator or staff."""

    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return bool(request.user and request.user.is_authenticated)
        return bool(request.user and request.user.is_authenticated)

    def _course_owner_id(self, obj):
        if hasattr(obj, 'created_by_id'):
            return obj.created_by_id
        if hasattr(obj, 'course'):
            return getattr(obj.course, 'created_by_id', None)
        if hasattr(obj, 'module'):
            return getattr(obj.module.course, 'created_by_id', None)
        if hasattr(obj, 'lesson'):
            return getattr(obj.lesson.module.course, 'created_by_id', None)
        return None

    def has_object_permission(self, request, view, obj):
        if request.user.is_staff or request.user.is_superuser:
            return True
        if request.method in permissions.SAFE_METHODS:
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
