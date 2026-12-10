from django.db import models
from django.utils import timezone


class TrackedFile(models.Model):
    class Algorithm(models.TextChoices):
        SHA256 = "sha256", "SHA-256"
        SHA512 = "sha512", "SHA-512"
        SHA1 = "sha1", "SHA-1"
        MD5 = "md5", "MD5"
        BLAKE2B = "blake2b", "BLAKE2b"

    class Status(models.TextChoices):
        NEVER_CHECKED = "never", "Never checked"
        UNCHANGED = "unchanged", "Unchanged"
        CHANGED = "changed", "Changed"
        MISSING = "missing", "Missing"

    name = models.CharField(max_length=255, help_text="A friendly name for this file.")
    algorithm = models.CharField(
        max_length=20, choices=Algorithm.choices, default=Algorithm.SHA256
    )
    source_path = models.CharField(
        max_length=1024,
        blank=True,
        help_text="Optional absolute path to a file on disk to monitor.",
    )
    stored_file = models.FileField(upload_to="tracked_files/", blank=True, null=True)
    original_filename = models.CharField(max_length=255, blank=True)
    size_bytes = models.BigIntegerField(default=0)
    baseline_hash = models.CharField(max_length=128)
    last_hash = models.CharField(max_length=128, blank=True)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.NEVER_CHECKED
    )
    last_checked_at = models.DateTimeField(null=True, blank=True)
    last_checked_size = models.BigIntegerField(null=True, blank=True)
    last_error = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self):
        return f"{self.name} ({self.algorithm})"

    @property
    def has_source_path(self):
        return bool(self.source_path and self.source_path.strip())

    @property
    def has_stored_file(self):
        return bool(self.stored_file)

    @property
    def last_checked_display(self):
        if not self.last_checked_at:
            return "Never"
        return timezone.localtime(self.last_checked_at).strftime("%Y-%m-%d %H:%M:%S")

    @property
    def size_display(self):
        size = self.size_bytes or 0
        for unit in ["B", "KB", "MB", "GB", "TB"]:
            if size < 1024 or unit == "TB":
                if unit == "B":
                    return f"{size} {unit}"
                return f"{size:.2f} {unit}"
            size = size / 1024
        return f"{size:.2f} TB"


class IntegrityCheck(models.Model):
    """A recorded integrity check for a tracked file."""

    class Result(models.TextChoices):
        UNCHANGED = "unchanged", "Unchanged"
        CHANGED = "changed", "Changed"
        MISSING = "missing", "Missing"
        ERROR = "error", "Error"

    tracked_file = models.ForeignKey(
        TrackedFile, on_delete=models.CASCADE, related_name="checks"
    )
    checked_at = models.DateTimeField(auto_now_add=True)
    result = models.CharField(max_length=20, choices=Result.choices)
    expected_hash = models.CharField(max_length=128)
    observed_hash = models.CharField(max_length=128, blank=True)
    observed_size = models.BigIntegerField(null=True, blank=True)
    source = models.CharField(
        max_length=50,
        help_text="Where the comparison came from (disk path, stored copy, uploaded file).",
    )
    message = models.TextField(blank=True)

    class Meta:
        ordering = ["-checked_at"]

    def __str__(self):
        return f"{self.tracked_file.name} - {self.result} @ {self.checked_at:%Y-%m-%d %H:%M}"
