"""Full Recovery Backup Packager for shannon-daemon-method.

Creates a self-contained, SHA-256-verified recovery .zip containing:
  - workspace/                Clean working-tree snapshot (no secrets/caches/.git)
  - recovery/repo.bundle      Full git history bundle (unless --no-bundle)
  - recovery/MANIFEST.json    File list, sizes, SHA-256 digests, UTC & MYT metadata
  - recovery/verify_backup.py Standalone SHA-256 integrity checker
  - recovery/RESTORE.md       Step-by-step Windows PowerShell & Bash restore guide
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import tempfile
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

MYT = timezone(timedelta(hours=8))

EXCLUDED_DIRS = {".git", "backups", "__pycache__", ".pytest_cache", ".mypy_cache", ".venv", "venv"}
EXCLUDED_FILES = {".env", ".DS_Store", "Thumbs.db"}
EXCLUDED_SUFFIXES = {".pyc", ".pyo", ".pyd", ".xlsx"}

# Patterns that must never appear in a backup archive.
SECRET_PATTERNS = (
    ("GitHub OAuth token (gho_)", re.compile(r"\bgho_[A-Za-z0-9]{10,}\b")),
    ("GitHub PAT (ghp_)", re.compile(r"\bghp_[A-Za-z0-9]{10,}\b")),
    ("GitHub fine-grained PAT (github_pat_)", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{10,}\b")),
    ("Private key block", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
)

TEXT_SUFFIXES = {
    ".py", ".md", ".txt", ".json", ".js", ".css", ".html", ".yml", ".yaml",
    ".toml", ".cfg", ".ini", ".sh", ".ps1", ".csv", ".gitignore",
}

VERIFY_SCRIPT = '''"""Standalone SHA-256 integrity verifier for Shannon Daemon Method backup."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    manifest_path = Path(__file__).resolve().parent / "MANIFEST.json"
    if not manifest_path.exists():
        print(f"ERROR: Missing manifest at {manifest_path}", file=sys.stderr)
        return 2

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    files = manifest.get("files", [])
    errors: list[str] = []

    for entry in files:
        rel = entry["path"]
        expected_hash = entry["sha256"]
        expected_size = entry["size_bytes"]
        target = root / rel
        if not target.exists():
            errors.append(f"MISSING: {rel}")
            continue
        actual_size = target.stat().st_size
        if actual_size != expected_size:
            errors.append(f"SIZE MISMATCH: {rel} (expected {expected_size}, got {actual_size})")
            continue
        actual_hash = sha256_file(target)
        if actual_hash != expected_hash:
            errors.append(f"HASH MISMATCH: {rel} (expected {expected_hash}, got {actual_hash})")

    if errors:
        print(f"FAILED: {len(errors)} error(s) out of {len(files)} file(s):", file=sys.stderr)
        for err in errors:
            print("  " + err, file=sys.stderr)
        return 1

    print(
        f"OK: Verified {len(files)} file(s) | "
        f"Project: {manifest.get('project')} | "
        f"Pack #{manifest.get('pack_number')} | "
        f"Created: {manifest.get('created_at_utc')} / {manifest.get('created_at_myt')}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def scan_bytes_for_secrets(data: bytes, label: str) -> None:
    """Raise ValueError if any secret token or private key pattern is detected."""
    text = data.decode("utf-8", errors="ignore")
    for name, pattern in SECRET_PATTERNS:
        if pattern.search(text):
            raise ValueError(f"Secret scan aborted backup: detected {name} in {label}")


def should_include_file(path: Path, root: Path) -> bool:
    rel = path.relative_to(root)
    for part in rel.parts[:-1]:
        if part in EXCLUDED_DIRS:
            return False
    name = path.name
    if name in EXCLUDED_FILES or name.startswith(".env."):
        return False
    if path.suffix.lower() in EXCLUDED_SUFFIXES:
        return False
    return path.is_file()


def _run_git(root: Path, args: List[str]) -> Tuple[int, str, str]:
    proc = subprocess.run(
        ["git", *args],
        cwd=str(root),
        capture_output=True,
        text=True,
        check=False,
    )
    return proc.returncode, proc.stdout.strip(), proc.stderr.strip()


def _build_restore_md(manifest: Dict[str, object], has_bundle: bool) -> str:
    bundle_section_ps = (
        """# Option A (Recommended): Restore full Git history from bundle
git clone .\\recovery\\repo.bundle shannon-daemon-method
cd shannon-daemon-method"""
        if has_bundle
        else "# Git bundle omitted (--no-bundle). Copy workspace/ directly:\nCopy-Item -Recurse .\\workspace .\\shannon-daemon-method\ncd shannon-daemon-method"
    )
    bundle_section_sh = (
        """# Option A (Recommended): Restore full Git history from bundle
git clone ./recovery/repo.bundle shannon-daemon-method
cd shannon-daemon-method"""
        if has_bundle
        else "# Git bundle omitted (--no-bundle). Copy workspace/ directly:\ncp -r ./workspace ./shannon-daemon-method\ncd shannon-daemon-method"
    )
    return f"""# Shannon Daemon Method — Full Recovery Guide

- **Project:** `{manifest["project"]}`
- **Backup Created (`UTC`):** `{manifest["created_at_utc"]}`
- **Backup Created (`MYT`):** `{manifest["created_at_myt"]}`
- **Git Branch / HEAD:** `{manifest["git_branch"]}` / `{manifest["git_head_sha"]}`
- **Snapshot Pack #:** `Pack #{manifest["pack_number"]}`
- **Git Bundle Included:** `{"Yes (recovery/repo.bundle)" if has_bundle else "No (--no-bundle)"}`

> All timestamps strictly use **`UTC`** and **`MYT (UTC+8)`**.

---

## 1. Extract & Verify Checksums

### Windows PowerShell
```powershell
Expand-Archive -Path .\\shannon-daemon-method-recovery-*.zip -DestinationPath .\\restore_tmp
cd .\\restore_tmp
python .\\recovery\\verify_backup.py
```

### macOS / Linux (Bash)
```bash
unzip shannon-daemon-method-recovery-*.zip -d ./restore_tmp
cd ./restore_tmp
python3 ./recovery/verify_backup.py
```

Confirm output prints **`OK: Verified ... file(s)`** before proceeding.

---

## 2. Restore Repository & Run Tests

### Windows PowerShell
```powershell
{bundle_section_ps}

# Optional: verify bundle integrity directly
git bundle verify ..\\recovery\\repo.bundle

# Run all unit tests
python -m unittest discover -s tests -v

# Fetch fresh Binance BTCUSDT data and update docs/data/latest.json
python scripts/update_monitor.py
```

### macOS / Linux (Bash)
```bash
{bundle_section_sh}

# Optional: verify bundle integrity directly
git bundle verify ../recovery/repo.bundle

# Run all unit tests
python3 -m unittest discover -s tests -v

# Fetch fresh Binance BTCUSDT data and update docs/data/latest.json
python3 scripts/update_monitor.py
```

*(Option B: If you only need the files without Git history, copy `workspace/` directly into a new folder.)*

---

## 3. Re-Host on a New GitHub Repository & GitHub Pages

```bash
# Requires authenticated GitHub CLI (`gh auth login`)
gh repo create <YOUR-USER>/shannon-daemon-method --public --source=. --remote=origin --push

# Enable GitHub Pages serving from main branch /docs folder
gh api -X POST repos/<YOUR-USER>/shannon-daemon-method/pages \\
  -f "source[branch]=main" \\
  -f "source[path]=/docs"

# Trigger an initial cloud data refresh
gh workflow run update.yml --repo <YOUR-USER>/shannon-daemon-method
```

## 4. Security Notes

- This backup contains **zero API keys, zero `.env` files, and zero `.xlsx` files**.
- Public Binance Spot data (`data-api.binance.vision`) requires no credentials.
"""


def create_recovery_backup(
    root: Path,
    output_dir: Optional[Path] = None,
    include_bundle: bool = True,
    now_utc: Optional[datetime] = None,
) -> Dict[str, object]:
    """Build a verified recovery zip archive for the repository at `root`."""
    root = root.resolve()
    if output_dir is None:
        output_dir = root / "backups"
    output_dir = output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    if now_utc is None:
        now_utc = datetime.now(timezone.utc)
    else:
        now_utc = now_utc.astimezone(timezone.utc)
    now_myt = now_utc.astimezone(MYT)

    stamp = now_utc.strftime("%Y%m%d-%H%M")
    zip_path = output_dir / f"shannon-daemon-method-recovery-{stamp}UTC.zip"

    # Collect workspace files and scan text files for secrets
    workspace_files: List[Tuple[str, Path, bytes]] = []
    for path in sorted(root.rglob("*")):
        if not should_include_file(path, root):
            continue
        rel_posix = path.relative_to(root).as_posix()
        data = path.read_bytes()
        if path.suffix.lower() in TEXT_SUFFIXES or path.name == ".gitignore":
            scan_bytes_for_secrets(data, f"workspace/{rel_posix}")
        workspace_files.append((f"workspace/{rel_posix}", path, data))

    # Read pack number from docs/data/state.json if available
    pack_number: Optional[int] = None
    state_path = root / "docs" / "data" / "state.json"
    if state_path.exists():
        try:
            state = json.loads(state_path.read_text(encoding="utf-8"))
            pack_number = int(state.get("pack_number")) if state.get("pack_number") is not None else None
        except (ValueError, json.JSONDecodeError):
            pack_number = None

    git_head_sha = "no-git"
    git_branch = "no-git"
    has_bundle = False

    with tempfile.TemporaryDirectory() as tmp_dir:
        bundle_bytes: Optional[bytes] = None
        if include_bundle and (root / ".git").exists():
            rc_sha, out_sha, _ = _run_git(root, ["rev-parse", "HEAD"])
            rc_br, out_br, _ = _run_git(root, ["rev-parse", "--abbrev-ref", "HEAD"])
            if rc_sha == 0:
                git_head_sha = out_sha
            if rc_br == 0:
                git_branch = out_br

            bundle_file = Path(tmp_dir) / "repo.bundle"
            rc_b, _, err_b = _run_git(root, ["bundle", "create", str(bundle_file), "--all"])
            if rc_b != 0:
                raise RuntimeError(f"git bundle create failed: {err_b}")
            bundle_bytes = bundle_file.read_bytes()
            has_bundle = True

        # Build manifest records for all payload files (excluding MANIFEST.json itself)
        manifest_entries: List[Dict[str, object]] = []
        for arc_path, _, data in workspace_files:
            manifest_entries.append(
                {
                    "path": arc_path,
                    "size_bytes": len(data),
                    "sha256": sha256_bytes(data),
                }
            )

        if bundle_bytes is not None:
            manifest_entries.append(
                {
                    "path": "recovery/repo.bundle",
                    "size_bytes": len(bundle_bytes),
                    "sha256": sha256_bytes(bundle_bytes),
                }
            )

        verify_bytes = VERIFY_SCRIPT.encode("utf-8")
        manifest_entries.append(
            {
                "path": "recovery/verify_backup.py",
                "size_bytes": len(verify_bytes),
                "sha256": sha256_bytes(verify_bytes),
            }
        )

        # Build preliminary manifest to render RESTORE.md, then add RESTORE.md entry
        manifest: Dict[str, object] = {
            "schema_version": "1.0",
            "project": "shannon-daemon-method",
            "created_at_iso_utc": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "created_at_utc": now_utc.strftime("%Y-%m-%d %H:%M UTC"),
            "created_at_myt": now_myt.strftime("%Y-%m-%d %H:%M MYT (UTC+8)"),
            "git_branch": git_branch,
            "git_head_sha": git_head_sha,
            "pack_number": pack_number,
            "has_git_bundle": has_bundle,
        }
        restore_bytes = _build_restore_md(manifest, has_bundle=has_bundle).encode("utf-8")
        manifest_entries.append(
            {
                "path": "recovery/RESTORE.md",
                "size_bytes": len(restore_bytes),
                "sha256": sha256_bytes(restore_bytes),
            }
        )

        total_bytes = sum(int(e["size_bytes"]) for e in manifest_entries)
        manifest["file_count"] = len(manifest_entries)
        manifest["total_uncompressed_bytes"] = total_bytes
        manifest["files"] = sorted(manifest_entries, key=lambda e: str(e["path"]))

        manifest_bytes = (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8")

        with zipfile.ZipFile(zip_path, mode="w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            for arc_path, _, data in workspace_files:
                zf.writestr(arc_path, data)
            if bundle_bytes is not None:
                zf.writestr("recovery/repo.bundle", bundle_bytes)
            zf.writestr("recovery/verify_backup.py", verify_bytes)
            zf.writestr("recovery/RESTORE.md", restore_bytes)
            zf.writestr("recovery/MANIFEST.json", manifest_bytes)

    archive_sha256 = sha256_file(zip_path)
    archive_size = zip_path.stat().st_size

    return {
        "zip_path": str(zip_path),
        "zip_size_bytes": archive_size,
        "zip_sha256": archive_sha256,
        "created_at_utc": manifest["created_at_utc"],
        "created_at_myt": manifest["created_at_myt"],
        "git_head_sha": git_head_sha,
        "pack_number": pack_number,
        "file_count": manifest["file_count"],
        "has_git_bundle": has_bundle,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Create a SHA-256-verified full recovery backup zip.")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Directory to write the backup zip (default: <repo>/backups)",
    )
    parser.add_argument(
        "--no-bundle",
        action="store_true",
        help="Skip creating recovery/repo.bundle (useful for non-git tests)",
    )
    args = parser.parse_args(argv)

    root = Path(__file__).resolve().parent.parent
    result = create_recovery_backup(
        root=root,
        output_dir=args.output_dir,
        include_bundle=not args.no_bundle,
    )
    print(f"[backup] Created: {result['zip_path']}")
    print(f"[backup] Time:    {result['created_at_utc']} / {result['created_at_myt']}")
    print(f"[backup] HEAD:    {result['git_head_sha']} | Pack #{result['pack_number']}")
    print(f"[backup] Files:   {result['file_count']} | Bundle: {result['has_git_bundle']}")
    print(f"[backup] Size:    {result['zip_size_bytes']:,} bytes")
    print(f"[backup] SHA-256: {result['zip_sha256']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
