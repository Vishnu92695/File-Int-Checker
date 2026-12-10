from django import forms
from .models import TrackedFile
from .utils import SUPPORTED_ALGORITHMS


class TrackedFileForm(forms.ModelForm):
    upload = forms.FileField(
        required=False,
        help_text="Upload a copy of the file to store as the baseline (recommended).",
    )
    compute_now = forms.BooleanField(
        required=False,
        initial=True,
        label="Compute baseline hash now",
        help_text="Uncheck only if you want to provide a known baseline hash manually.",
    )
    manual_baseline_hash = forms.CharField(
        required=False,
        max_length=128,
        label="Manual baseline hash",
        help_text="Optional. Provide a known hash (hex). Used when not computing from a file.",
        widget=forms.TextInput(attrs={"placeholder": "e.g. a3f1..."}),
    )

    class Meta:
        model = TrackedFile
        fields = ["name", "algorithm", "source_path", "notes"]
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "e.g. contracts.pdf"}),
            "source_path": forms.TextInput(
                attrs={"placeholder": "C:\\path\\to\\file  or  /path/to/file (optional)"}
            ),
            "notes": forms.Textarea(attrs={"rows": 3, "placeholder": "Optional notes..."}),
        }

    def clean_algorithm(self):
        algo = self.cleaned_data["algorithm"]
        if algo not in SUPPORTED_ALGORITHMS:
            raise forms.ValidationError("Unsupported algorithm.")
        return algo

    def clean_manual_baseline_hash(self):
        value = (self.cleaned_data.get("manual_baseline_hash") or "").strip().lower()
        if value and not all(c in "0123456789abcdef" for c in value):
            raise forms.ValidationError("Hash must be a hexadecimal value.")
        return value

    def clean(self):
        cleaned = super().clean()
        upload = cleaned.get("upload")
        source_path = (cleaned.get("source_path") or "").strip()
        compute_now = cleaned.get("compute_now")
        manual = cleaned.get("manual_baseline_hash")

        if compute_now:
            if not upload and not source_path:
                raise forms.ValidationError(
                    "To compute a baseline hash now, provide an uploaded file or a source path."
                )
        else:
            if not manual:
                raise forms.ValidationError(
                    "Provide a manual baseline hash, or enable 'Compute baseline hash now'."
                )
        # normalize source_path
        cleaned["source_path"] = source_path
        return cleaned


class CheckUploadForm(forms.Form):
    file = forms.FileField(label="File to verify", help_text="Upload the file you want to compare against the baseline.")


class RebaselineForm(forms.Form):
    use_source_path = forms.BooleanField(
        required=False,
        initial=True,
        label="Use source path if available",
    )
    confirm = forms.BooleanField(
        required=True,
        label="I understand this will replace the stored baseline hash.",
    )
