from django.contrib import admin
from .models import TrackedFile, IntegrityCheck


@admin.register(TrackedFile)
class TrackedFileAdmin(admin.ModelAdmin):
    list_display = ("name", "algorithm", "status", "size_bytes", "last_checked_at", "updated_at")
    list_filter = ("status", "algorithm")
    search_fields = ("name", "source_path", "original_filename", "notes", "baseline_hash")
    readonly_fields = ("baseline_hash", "last_hash", "last_checked_at", "last_checked_size", "created_at", "updated_at")


@admin.register(IntegrityCheck)
class IntegrityCheckAdmin(admin.ModelAdmin):
    list_display = ("tracked_file", "result", "source", "checked_at")
    list_filter = ("result", "source")
    search_fields = ("tracked_file__name", "expected_hash", "observed_hash", "message")
    readonly_fields = ("checked_at",)
