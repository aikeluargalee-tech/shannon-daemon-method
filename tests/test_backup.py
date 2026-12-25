"""Unit tests for scripts/create_backup.py recovery backup packager."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from create_backup import create_recovery_backup, scan_bytes_for_secrets


class TestBackupPackager(unittest.TestCase):
    def test_secret_scanner_blocks_tokens(self) -> None:
        fake_oauth = ("gho_" + "A1b2C3d4E5f6G7h8").encode("utf-8")
        with self.assertRaises(ValueError):
            scan_bytes_for_secrets(fake_oauth, "test.txt")

        fake_pat = ("ghp_" + "9876543210abcdef").encode("utf-8")
        with self.assertRaises(ValueError):
            scan_bytes_for_secrets(fake_pat, "test.txt")

        fake_key = ("-----BEGIN " + "RSA PRIVATE KEY-----\nabc\n-----END " + "RSA PRIVATE KEY-----").encode("utf-8")
        with self.assertRaises(ValueError):
            scan_bytes_for_secrets(fake_key, "key.pem")

        # Benign text must pass
        scan_bytes_for_secrets(b"Shannon Daemon Method read-only public data", "clean.md")

    def test_create_and_verify_backup_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "ws"
            out = Path(tmp) / "out"
            extract = Path(tmp) / "extract"
            (ws / "docs" / "data").mkdir(parents=True)
            (ws / "README.md").write_text("# Sample Project\n", encoding="utf-8")
            (ws / "docs" / "data" / "state.json").write_text(
                json.dumps({"pack_number": 7}), encoding="utf-8"
            )
            # Excluded files should never be packaged
            (ws / ".env").write_text("SECRET=should_not_appear\n", encoding="utf-8")
            (ws / "notes.xlsx").write_bytes(b"fake-xlsx")

            info = create_recovery_backup(root=ws, output_dir=out, include_bundle=False)
            zip_path = Path(str(info["zip_path"]))
            self.assertTrue(zip_path.exists())
            self.assertEqual(info["pack_number"], 7)

            with zipfile.ZipFile(zip_path, "r") as zf:
                names = set(zf.namelist())
                self.assertIn("workspace/README.md", names)
                self.assertIn("workspace/docs/data/state.json", names)
                self.assertIn("recovery/MANIFEST.json", names)
                self.assertIn("recovery/RESTORE.md", names)
                self.assertIn("recovery/verify_backup.py", names)
                self.assertNotIn("workspace/.env", names)
                self.assertNotIn("workspace/notes.xlsx", names)
                zf.extractall(extract)

            manifest = json.loads((extract / "recovery" / "MANIFEST.json").read_text(encoding="utf-8"))
            self.assertIn("UTC", manifest["created_at_utc"])
            self.assertIn("MYT (UTC+8)", manifest["created_at_myt"])

            proc = subprocess.run(
                [sys.executable, str(extract / "recovery" / "verify_backup.py")],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr or proc.stdout)
            self.assertIn("OK: Verified", proc.stdout)

    def test_backup_aborts_if_workspace_contains_secret(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "ws"
            out = Path(tmp) / "out"
            ws.mkdir()
            # Construct pattern dynamically so this test file itself stays clean
            bad_token = "gho_" + "Z9y8X7w6V5u4T3s2"
            (ws / "leak.md").write_text(f"token: {bad_token}\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                create_recovery_backup(root=ws, output_dir=out, include_bundle=False)


if __name__ == "__main__":
    unittest.main()
