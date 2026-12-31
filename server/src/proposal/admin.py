from django.contrib import admin

from .models import Event, Proposal


class ReadOnlyAdmin(admin.ModelAdmin):
    """The app enforces the rules, so the admin only looks."""

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Proposal)
class ProposalAdmin(ReadOnlyAdmin):
    list_display = ("company_name", "client_name", "status", "owner", "created_at")
    list_filter = ("status",)


@admin.register(Event)
class EventAdmin(ReadOnlyAdmin):
    list_display = ("created_at", "proposal", "kind", "message", "reference", "actor")
    list_filter = ("kind",)
    search_fields = ("reference",)
