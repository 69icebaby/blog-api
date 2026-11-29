from rest_framework.permissions import SAFE_METHODS, BasePermission


class PostPermission(BasePermission):
    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return True
        if view.action == "destroy":
            return obj.author_id == request.user.id or request.user.is_staff
        return obj.author_id == request.user.id
