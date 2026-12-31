from django.contrib import admin

from .models import Profile

admin.site.site_title = "Koya Proposals Admin"
admin.site.site_header = "Koya Proposals Admin"
admin.site.index_title = "Koya Proposals Admin"


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("user__email", "user__first_name", "user__last_name", "role")
    list_filter = ("role",)
