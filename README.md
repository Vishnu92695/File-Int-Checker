# File Integrity Checker (Django)

A small Django web app that uses cryptographic hashes to detect when a file has changed.

## Features

- Register files to track and store a **baseline hash** (SHA-256, SHA-512, SHA-1, MD5, or BLAKE2b).
- Three ways to establish a baseline:
  - **Upload a file** (a baseline copy is stored).
  - **Point to a local source path** on the machine running the app (the file is monitored in place).
  - **Enter a known hash manually** (useful when you already have a published checksum).
- Run integrity checks:
  - **Auto check**: uses the source path (if set) or the stored copy.
  - **Verify by upload**: upload any file to compare it against the baseline (the upload is not saved).
  - **Check all**: bulk-check every tracked file from the dashboard.
- Clear status reporting: `Unchanged`, `Changed`, `Missing`, or `Never checked`.
- Check history per file (expected hash, observed hash, source, timestamp, message).
- **Rebaseline** action to accept a legitimate change as the new baseline.
- Admin interface for managing tracked files and check records.

## How it works

1. When a file is added, the app computes a cryptographic hash of its contents and stores it as the baseline.
2. On a check, the app computes the hash of the current file and compares it to the baseline.
3. If the hashes match, the file is unchanged. If they differ, the file has been modified (or a different file was compared). If a monitored path no longer exists, it is reported as missing.

Hashes are computed in streaming chunks, so large files do not need to be loaded fully into memory.

## Project structure

```
.
├── manage.py
├── requirements.txt
├── README.md
├── integrityproject/        # Django project (settings/urls)
└── checker/                 # Main app
    ├── models.py            # TrackedFile, IntegrityCheck
    ├── utils.py             # Hashing utilities
    ├── forms.py             # Add/check/rebaseline forms
    ├── views.py             # Dashboard and actions
    ├── urls.py
    ├── admin.py
    ├── templates/checker/   # UI templates
    └── migrations/
```

## Setup (Windows / PowerShell)

1. **Create and activate a virtual environment** (if not already present):

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

2. **Install dependencies**:

   ```powershell
   pip install -r requirements.txt
   ```

3. **Apply migrations**:

   ```powershell
   python manage.py migrate
   ```

4. **(Optional) Create an admin user**:

   ```powershell
   python manage.py createsuperuser
   ```

5. **Run the development server**:

   ```powershell
   python manage.py runserver
   ```

6. Open http://127.0.0.1:8000/ in your browser.

## Usage

1. Click **Add file** on the dashboard.
2. Enter a name, pick a hash algorithm (SHA-256 recommended), and provide either:
   - a file to upload, and/or
   - an absolute source path to monitor on disk.
3. Save. The baseline hash is computed and stored.
4. Use **Check now** (or **Check all files**) to verify integrity.
5. To verify a downloaded/received copy against a trusted baseline, open the file's detail page and use **Verify by uploading a file**.
6. If a change was intentional, use **Rebaseline** to accept the current version as the new baseline.

## Notes

- **Source path monitoring** works for files on the same machine as the Django server. Use an absolute path (e.g. `C:\path\to\file.txt`).
- Uploaded baseline copies are stored under `media/tracked_files/`.
- This project uses SQLite by default (`db.sqlite3`) for simplicity.
- For production, configure `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`, and a proper database/static/media setup per Django's deployment checklist.

## Running checks

The app includes Django's standard test/management entry points:

```powershell
python manage.py check
```

(Automated unit tests can be added under `checker/tests.py` as the project evolves.)
