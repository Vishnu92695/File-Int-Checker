import os
from django.contrib import messages
from django.db.models import Q, Count
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST

from .forms import CheckUploadForm, RebaselineForm, TrackedFileForm
from .models import IntegrityCheck, TrackedFile
from .utils import (
    SUPPORTED_ALGORITHMS,
    format_size,
    hash_django_filefield,
    hash_fileobj,
    hash_path,
    normalize_algorithm,
    safe_stat_size,
)


def _record_check(tracked: TrackedFile, *, result: str, observed_hash: str = "",
                  observed_size=None, source: str, message: str = "") -> IntegrityCheck:
    check = IntegrityCheck.objects.create(
        tracked_file=tracked,
        result=result,
        expected_hash=tracked.baseline_hash,
        observed_hash=observed_hash or "",
        observed_size=observed_size,
        source=source,
        message=message or "",
    )
    # update tracked file snapshot
    tracked.last_hash = observed_hash or ""
    tracked.last_checked_size = observed_size
    tracked.last_checked_at = timezone.now()
    tracked.last_error = message if result in (IntegrityCheck.Result.ERROR, IntegrityCheck.Result.MISSING) else ""
    if result == IntegrityCheck.Result.UNCHANGED:
        tracked.status = TrackedFile.Status.UNCHANGED
    elif result == IntegrityCheck.Result.CHANGED:
        tracked.status = TrackedFile.Status.CHANGED
    elif result == IntegrityCheck.Result.MISSING:
        tracked.status = TrackedFile.Status.MISSING
    elif result == IntegrityCheck.Result.ERROR:
        # keep previous status but record error; use changed-like attention if never checked
        if tracked.status == TrackedFile.Status.NEVER_CHECKED:
            tracked.status = TrackedFile.Status.NEVER_CHECKED
    tracked.save(update_fields=[
        "last_hash", "last_checked_size", "last_checked_at", "last_error", "status", "updated_at"
    ])
    return check


def _evaluate(tracked: TrackedFile, observed_hash: str, observed_size: int, source: str) -> IntegrityCheck:
    if observed_hash.lower() == (tracked.baseline_hash or "").lower():
        return _record_check(
            tracked,
            result=IntegrityCheck.Result.UNCHANGED,
            observed_hash=observed_hash,
            observed_size=observed_size,
            source=source,
            message="Hash matches the baseline.",
        )
    return _record_check(
        tracked,
        result=IntegrityCheck.Result.CHANGED,
        observed_hash=observed_hash,
        observed_size=observed_size,
        source=source,
        message="Hash does NOT match the baseline.",
    )


def index(request: HttpRequest) -> HttpResponse:
    q = (request.GET.get("q") or "").strip()
    status = (request.GET.get("status") or "").strip()
    files = TrackedFile.objects.all()
    if q:
        files = files.filter(
            Q(name__icontains=q)
            | Q(original_filename__icontains=q)
            | Q(source_path__icontains=q)
            | Q(notes__icontains=q)
        )
    if status:
        files = files.filter(status=status)

    counts = {
        "total": TrackedFile.objects.count(),
        "unchanged": TrackedFile.objects.filter(status=TrackedFile.Status.UNCHANGED).count(),
        "changed": TrackedFile.objects.filter(status=TrackedFile.Status.CHANGED).count(),
        "missing": TrackedFile.objects.filter(status=TrackedFile.Status.MISSING).count(),
        "never": TrackedFile.objects.filter(status=TrackedFile.Status.NEVER_CHECKED).count(),
    }
    recent_checks = IntegrityCheck.objects.select_related("tracked_file")[:10]
    return render(
        request,
        "checker/index.html",
        {
            "files": files,
            "q": q,
            "status_filter": status,
            "counts": counts,
            "recent_checks": recent_checks,
            "status_choices": TrackedFile.Status.choices,
        },
    )


@require_http_methods(["GET", "POST"])
def add_file(request: HttpRequest) -> HttpResponse:
    if request.method == "POST":
        form = TrackedFileForm(request.POST, request.FILES)
        if form.is_valid():
            tracked: TrackedFile = form.save(commit=False)
            upload = form.cleaned_data.get("upload")
            compute_now = form.cleaned_data.get("compute_now")
            manual = form.cleaned_data.get("manual_baseline_hash")
            algo = tracked.algorithm

            try:
                if compute_now:
                    if upload:
                        # compute from the uploaded file
                        # Need to read from the uploaded file stream
                        upload.seek(0)
                        result = hash_fileobj(upload, algo)
                        upload.seek(0)  # reset so Django can save the file to storage
                        tracked.baseline_hash = result.hexdigest
                        tracked.size_bytes = result.size_bytes
                        tracked.original_filename = upload.name or ""
                        tracked.stored_file = upload
                    else:
                        # compute from source path
                        source_path = tracked.source_path
                        if not os.path.isabs(source_path):
                            form.add_error("source_path", "Source path must be an absolute path.")
                            return render(request, "checker/add_file.html", {"form": form})
                        if not os.path.exists(source_path):
                            form.add_error("source_path", "File not found at the specified path.")
                            return render(request, "checker/add_file.html", {"form": form})
                        if not os.path.isfile(source_path):
                            form.add_error("source_path", "Source path is not a regular file.")
                            return render(request, "checker/add_file.html", {"form": form})
                        result = hash_path(source_path, algo)
                        tracked.baseline_hash = result.hexdigest
                        tracked.size_bytes = result.size_bytes
                        tracked.original_filename = os.path.basename(source_path)
                else:
                    tracked.baseline_hash = manual
                    tracked.size_bytes = 0
                    if upload:
                        tracked.stored_file = upload
                        tracked.original_filename = upload.name or ""
                        tracked.size_bytes = upload.size or 0

                tracked.status = TrackedFile.Status.NEVER_CHECKED
                tracked.save()
                messages.success(
                    request,
                    f"'{tracked.name}' was added. Baseline {tracked.algorithm.upper()} hash: {tracked.baseline_hash}",
                )
                return redirect("checker:detail", pk=tracked.pk)
            except OSError as exc:
                form.add_error(None, f"Could not read file: {exc}")
            except ValueError as exc:
                form.add_error(None, str(exc))
    else:
        form = TrackedFileForm()
    return render(request, "checker/add_file.html", {"form": form, "algorithms": SUPPORTED_ALGORITHMS})


def detail(request: HttpRequest, pk: int) -> HttpResponse:
    tracked = get_object_or_404(TrackedFile, pk=pk)
    checks = tracked.checks.all()[:50]
    check_upload_form = CheckUploadForm()
    rebaseline_form = RebaselineForm()
    source_exists = None
    source_size = None
    if tracked.has_source_path:
        source_exists = os.path.exists(tracked.source_path)
        if source_exists:
            source_size = safe_stat_size(tracked.source_path)
    return render(
        request,
        "checker/detail.html",
        {
            "tracked": tracked,
            "checks": checks,
            "check_upload_form": check_upload_form,
            "rebaseline_form": rebaseline_form,
            "source_exists": source_exists,
            "source_size": source_size,
            "source_size_display": format_size(source_size) if source_size is not None else None,
        },
    )


@require_POST
def check_file(request: HttpRequest, pk: int) -> HttpResponse:
    tracked = get_object_or_404(TrackedFile, pk=pk)
    action = request.POST.get("action", "auto")

    try:
        if action == "upload":
            form = CheckUploadForm(request.POST, request.FILES)
            if not form.is_valid():
                messages.error(request, "Please choose a file to upload for verification.")
                return redirect("checker:detail", pk=pk)
            upload = form.cleaned_data["file"]
            upload.seek(0)
            result = hash_fileobj(upload, tracked.algorithm)
            check = _evaluate(tracked, result.hexdigest, result.size_bytes, source=f"upload:{upload.name}")
        elif action == "stored":
            if not tracked.has_stored_file:
                messages.error(request, "No stored baseline copy is available for this entry.")
                return redirect("checker:detail", pk=pk)
            result = hash_django_filefield(tracked.stored_file, tracked.algorithm)
            check = _evaluate(tracked, result.hexdigest, result.size_bytes, source="stored-copy")
        else:
            # auto: prefer source path, then stored file
            if tracked.has_source_path:
                path = tracked.source_path
                if not os.path.exists(path):
                    check = _record_check(
                        tracked,
                        result=IntegrityCheck.Result.MISSING,
                        observed_hash="",
                        observed_size=None,
                        source=f"path:{path}",
                        message="Source file was not found at the monitored path.",
                    )
                else:
                    result = hash_path(path, tracked.algorithm)
                    check = _evaluate(tracked, result.hexdigest, result.size_bytes, source=f"path:{path}")
            elif tracked.has_stored_file:
                result = hash_django_filefield(tracked.stored_file, tracked.algorithm)
                check = _evaluate(tracked, result.hexdigest, result.size_bytes, source="stored-copy")
            else:
                messages.error(request, "No source path or stored file is available to check. Upload a file to verify.")
                return redirect("checker:detail", pk=pk)

        if check.result == IntegrityCheck.Result.UNCHANGED:
            messages.success(request, f"UNCHANGED — hash matches ({check.observed_hash[:16]}…).")
        elif check.result == IntegrityCheck.Result.CHANGED:
            messages.warning(
                request,
                f"CHANGED — hash mismatch. Expected {check.expected_hash[:16]}…, got {check.observed_hash[:16]}….",
            )
        elif check.result == IntegrityCheck.Result.MISSING:
            messages.error(request, f"MISSING — {check.message}")
        else:
            messages.error(request, f"Check error: {check.message}")
    except OSError as exc:
        _record_check(
            tracked,
            result=IntegrityCheck.Result.ERROR,
            source=action,
            message=f"OS error while reading file: {exc}",
        )
        messages.error(request, f"Could not read file: {exc}")
    except Exception as exc:
        _record_check(
            tracked,
            result=IntegrityCheck.Result.ERROR,
            source=action,
            message=f"Unexpected error: {exc}",
        )
        messages.error(request, f"Check failed: {exc}")

    return redirect("checker:detail", pk=pk)


@require_POST
def rebaseline(request: HttpRequest, pk: int) -> HttpResponse:
    tracked = get_object_or_404(TrackedFile, pk=pk)
    form = RebaselineForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Please confirm the rebaseline action.")
        return redirect("checker:detail", pk=pk)

    try:
        source = None
        result = None
        if form.cleaned_data.get("use_source_path") and tracked.has_source_path and os.path.exists(tracked.source_path):
            result = hash_path(tracked.source_path, tracked.algorithm)
            source = f"path:{tracked.source_path}"
            if tracked.original_filename == "" or tracked.original_filename is None:
                tracked.original_filename = os.path.basename(tracked.source_path)
        elif tracked.has_stored_file:
            result = hash_django_filefield(tracked.stored_file, tracked.algorithm)
            source = "stored-copy"
        else:
            messages.error(request, "No source path or stored file available to compute a new baseline.")
            return redirect("checker:detail", pk=pk)

        old = tracked.baseline_hash
        tracked.baseline_hash = result.hexdigest
        tracked.size_bytes = result.size_bytes
        tracked.last_hash = result.hexdigest
        tracked.last_checked_size = result.size_bytes
        tracked.last_checked_at = timezone.now()
        tracked.status = TrackedFile.Status.UNCHANGED
        tracked.last_error = ""
        tracked.save()
        IntegrityCheck.objects.create(
            tracked_file=tracked,
            result=IntegrityCheck.Result.UNCHANGED,
            expected_hash=result.hexdigest,
            observed_hash=result.hexdigest,
            observed_size=result.size_bytes,
            source=f"rebaseline:{source}",
            message=f"Baseline reset. Previous baseline: {old}",
        )
        messages.success(request, f"Baseline updated. New {tracked.algorithm.upper()} hash: {tracked.baseline_hash}")
    except Exception as exc:
        messages.error(request, f"Could not rebaseline: {exc}")

    return redirect("checker:detail", pk=pk)


@require_POST
def delete_file(request: HttpRequest, pk: int) -> HttpResponse:
    tracked = get_object_or_404(TrackedFile, pk=pk)
    name = tracked.name
    # delete stored file from disk too
    if tracked.stored_file:
        tracked.stored_file.delete(save=False)
    tracked.delete()
    messages.success(request, f"'{name}' was deleted.")
    return redirect("checker:index")


@require_POST
def check_all(request: HttpRequest) -> HttpResponse:
    files = TrackedFile.objects.all()
    checked = 0
    changed = 0
    missing = 0
    errors = 0
    skipped = 0
    for tracked in files:
        try:
            if tracked.has_source_path:
                if not os.path.exists(tracked.source_path):
                    _record_check(
                        tracked, result=IntegrityCheck.Result.MISSING, source=f"path:{tracked.source_path}",
                        message="Source file was not found at the monitored path.",
                    )
                    missing += 1
                    checked += 1
                    continue
                result = hash_path(tracked.source_path, tracked.algorithm)
                check = _evaluate(tracked, result.hexdigest, result.size_bytes, source=f"path:{tracked.source_path}")
            elif tracked.has_stored_file:
                result = hash_django_filefield(tracked.stored_file, tracked.algorithm)
                check = _evaluate(tracked, result.hexdigest, result.size_bytes, source="stored-copy")
            else:
                skipped += 1
                continue

            checked += 1
            if check.result == IntegrityCheck.Result.CHANGED:
                changed += 1
        except Exception as exc:
            _record_check(tracked, result=IntegrityCheck.Result.ERROR, source="bulk", message=str(exc))
            errors += 1
            checked += 1

    summary = f"Checked {checked} file(s): {changed} changed, {missing} missing, {errors} errors, {skipped} skipped (no source)."
    if changed or missing or errors:
        messages.warning(request, summary)
    else:
        messages.success(request, summary)
    return redirect("checker:index")
