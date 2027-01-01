from rest_framework.permissions import SAFE_METHODS, BasePermission

from user.models import Profile

from .models import Proposal


def is_manager(user) -> bool:
    profile = getattr(user, "profile", None)
    return bool(profile and profile.role == Profile.Role.MANAGER)


class IsManager(BasePermission):
    message = "Only a manager can do this."

    def has_permission(self, request, view):
        return is_manager(request.user)


class CanCreateProposal(BasePermission):
    message = "Only a salesperson can create proposals."

    def has_permission(self, request, view):
        return request.method in SAFE_METHODS or not is_manager(request.user)


class IsOwnerOrReadOnly(BasePermission):
    message = "Only the proposal's owner can do this."

    def has_object_permission(self, request, view, obj: Proposal):
        return request.method in SAFE_METHODS or obj.owner_id == request.user.id
