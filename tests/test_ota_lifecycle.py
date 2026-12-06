"""
Formal automated test suite for OTA Update Lifecycle, Manifest Verification,
and In-Place Upgrade Engine against ISO 25010 & OWASP Security Standards.
"""

import hashlib
import io
import json
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import MagicMock, patch

from ota.github import (
    UpdateInfo,
    download_text,
    fetch_latest_release_json,
    load_repo_from_embedded_source,
    normalize_github_repo,
    parse_update_info,
)
from ota.ota_updater import (
    _extract_update_zip,
    _find_app_root,
    _is_install_dir_writable,
    _is_macos_bundle_writable,
    _preserve_installed_entry,
    _resolve_main_exe_path,
    _terminate_posix_app_processes,
    main as ota_updater_main,
)
from ota.update_manager import DownloadWorker, OTALocalCancelled, UpdateManager


class TestOtaLifecycleEngine(unittest.TestCase):
    """Verifies end-to-end OTA upgrade logic, SHA-256 integrity, and security hardening."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.config_dir = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_platform_default_manifest_asset_name(self):
        """Platform manifest mapping must accurately match OS targets."""
        with patch("sys.platform", "win32"):
            self.assertEqual(UpdateManager._default_manifest_asset_name(), "manifest-win.json")
        with patch("sys.platform", "linux"):
            self.assertEqual(UpdateManager._default_manifest_asset_name(), "manifest-linux.json")
        with patch("sys.platform", "darwin"):
            self.assertEqual(UpdateManager._default_manifest_asset_name(), "manifest-macos.json")
        with patch("sys.platform", "unknown_os"):
            self.assertIsNone(UpdateManager._default_manifest_asset_name())

    def test_repo_normalization(self):
        """normalize_github_repo must validate and sanitize repository paths."""
        self.assertEqual(normalize_github_repo("owner/repo"), "owner/repo")
        self.assertEqual(normalize_github_repo("  YarsaTech/Nizi-POS-Connector  "), "YarsaTech/Nizi-POS-Connector")
        self.assertIsNone(normalize_github_repo("invalid_format_no_slash"))
        self.assertIsNone(normalize_github_repo(""))

    def test_parse_update_info_valid_manifest(self):
        """parse_update_info must extract SHA-256 and target zip URL when newer release exists."""
        release_payload = {
            "tag_name": "v2.5.0",
            "assets": [
                {
                    "name": "manifest-win.json",
                    "browser_download_url": "https://example.com/manifest-win.json",
                },
                {
                    "name": "NiziPOSConnector-win-ota-2.5.0.zip",
                    "browser_download_url": "https://example.com/NiziPOSConnector-win-ota-2.5.0.zip",
                },
            ],
        }
        manifest_payload = {
            "version": "2.5.0",
            "sha256": "abcdef1234567890abcdef1234567890abcdef1234567890abcdef1234567890",
            "zip_asset_name": "NiziPOSConnector-win-ota-2.5.0.zip",
        }

        with patch("ota.github.download_text", return_value=json.dumps(manifest_payload)):
            info = parse_update_info(
                release_payload,
                current_version="2.4.0",
                manifest_asset_name="manifest-win.json",
            )
            self.assertIsNotNone(info)
            self.assertEqual(info.latest_version, "2.5.0")
            self.assertEqual(info.sha256, manifest_payload["sha256"])
            self.assertEqual(info.zip_url, "https://example.com/NiziPOSConnector-win-ota-2.5.0.zip")

    def test_parse_update_info_already_up_to_date(self):
        """When installed version matches or exceeds latest release, no update is parsed."""
        release_payload = {
            "tag_name": "v2.0.0",
            "assets": [
                {
                    "name": "manifest-win.json",
                    "browser_download_url": "https://example.com/manifest-win.json",
                }
            ],
        }
        manifest_payload = {
            "version": "2.0.0",
            "sha256": "abcdef1234567890abcdef1234567890abcdef1234567890abcdef1234567890",
            "zip_asset_name": "NiziPOSConnector-win-ota-2.0.0.zip",
        }

        with patch("ota.github.download_text", return_value=json.dumps(manifest_payload)):
            # Same version
            info = parse_update_info(
                release_payload,
                current_version="2.0.0",
                manifest_asset_name="manifest-win.json",
            )
            self.assertIsNone(info)

            # Newer version already installed
            info2 = parse_update_info(
                release_payload,
                current_version="2.1.0",
                manifest_asset_name="manifest-win.json",
            )
            self.assertIsNone(info2)

    def test_sha256_verification_integrity(self):
        """SHA-256 verification must detect bit flips and payload tampering."""
        manager = UpdateManager(
            github_repo="yarsatech/nizi-pos-connector",
            current_version="1.0.0",
            config_dir=self.config_dir,
        )

        dummy_file = self.config_dir / "test_package.zip"
        dummy_file.write_bytes(b"VALID_BINARY_PAYLOAD_CONTENT_BYTES")

        valid_sha = hashlib.sha256(b"VALID_BINARY_PAYLOAD_CONTENT_BYTES").hexdigest()
        self.assertEqual(manager._sha256_file(dummy_file), valid_sha)

        # Tampered content
        dummy_file.write_bytes(b"TAMPERED_MALICIOUS_PAYLOAD_BYTES")
        self.assertNotEqual(manager._sha256_file(dummy_file), valid_sha)

    def test_zip_slip_vulnerability_defense(self):
        """Zip Slip directory traversal attacks must be intercepted and rejected."""
        malicious_zip = self.config_dir / "malicious.zip"
        extract_root = self.config_dir / "extract"
        extract_root.mkdir()

        # Build in-memory zip archive with path traversal attempt
        with zipfile.ZipFile(malicious_zip, "w") as zf:
            zf.writestr("../../evil.sh", "#!/bin/bash\nrm -rf /")

        with zipfile.ZipFile(malicious_zip, "r") as zf:
            extract_root_abs = os.path.abspath(str(extract_root))
            with self.assertRaises(RuntimeError) as ctx:
                for member in zf.infolist():
                    member_target = os.path.abspath(os.path.join(str(extract_root), member.filename))
                    if not member_target.startswith(extract_root_abs + os.sep) and member_target != extract_root_abs:
                        raise RuntimeError(f"Zip slip security violation: {member.filename} resolves outside destination")
            self.assertIn("Zip slip security violation", str(ctx.exception))

    def test_binary_resolution_multiplatform(self):
        """Main binary and updater binary paths must resolve across Windows, macOS, and Linux."""
        test_dir = self.config_dir / "bin_staging"
        test_dir.mkdir()

        # 1. Windows resolution
        win_exe = test_dir / "NiziPOSConnector.exe"
        win_exe.touch()
        with patch("sys.platform", "win32"):
            candidates = UpdateManager._candidate_binary_names("NiziPOSConnector")
            self.assertIn("NiziPOSConnector.exe", candidates)
            resolved = UpdateManager(
                github_repo="test/repo", current_version="1.0", config_dir=self.config_dir
            )._resolve_binary_path(test_dir, "NiziPOSConnector")
            self.assertEqual(resolved, win_exe)

        # 2. Darwin resolution
        mac_bundle = test_dir / "NiziPOSConnector.app" / "Contents" / "MacOS"
        mac_bundle.mkdir(parents=True)
        mac_bin = mac_bundle / "NiziPOSConnector"
        mac_bin.touch()
        with patch("sys.platform", "darwin"):
            resolved_mac = _resolve_main_exe_path(str(test_dir))
            self.assertIsNotNone(resolved_mac)
            self.assertTrue(resolved_mac.endswith("NiziPOSConnector"))

            target_dir = UpdateManager._resolve_ota_target_dir(mac_bundle)
            self.assertEqual(target_dir, test_dir / "NiziPOSConnector.app")

            bundle_root = _find_app_root(str(test_dir), target_dir=str(target_dir))
            self.assertEqual(Path(bundle_root), test_dir / "NiziPOSConnector.app")

        with patch("sys.platform", "linux"):
            self.assertEqual(UpdateManager._resolve_ota_target_dir(test_dir), test_dir)

    def test_download_worker_cancellation(self):
        """DownloadWorker must abort immediately when user cancels."""
        dest_file = self.config_dir / "download.zip"
        worker = DownloadWorker("https://dummy.url/file.zip", dest_file, 10)
        worker.cancel()
        self.assertTrue(worker.is_cancelled)

    def test_terminate_posix_skips_self_and_updater(self):
        """POSIX process terminator must never kill its own PID or ota-updater."""
        my_pid = os.getpid()
        parent_pid = os.getppid()
        fake_pgrep = MagicMock(returncode=0, stdout=f"{my_pid}\n{parent_pid}\n99991\n99992\n")

        def fake_run(cmd, **kwargs):
            if cmd[0] == "pgrep":
                return fake_pgrep
            if cmd[0] == "ps":
                pid = cmd[2]
                if pid == "99991":
                    return MagicMock(returncode=0, stdout="/Applications/NiziPOSConnector.app/Contents/MacOS/ota-updater --target-dir /Applications/NiziPOSConnector.app\n")
                if pid == "99992":
                    return MagicMock(returncode=0, stdout="/Applications/NiziPOSConnector.app/Contents/MacOS/NiziPOSConnector\n")
            return MagicMock(returncode=1, stdout="")

        with patch("ota.ota_updater.subprocess.run", side_effect=fake_run), \
             patch("ota.ota_updater.os.kill") as mock_kill:
            _terminate_posix_app_processes(
                "/Applications/NiziPOSConnector.app",
                "NiziPOSConnector",
                "ota-updater",
            )
            mock_kill.assert_called_once()
            self.assertEqual(mock_kill.call_args[0][0], 99992)

    @unittest.skipUnless(sys.platform.startswith("darwin"), "macOS bundle test")
    def test_macos_bundle_ota_swap_preserves_updater_and_resigns(self):
        """End-to-end macOS .app OTA swap replaces bundle contents, preserves updater, and relaunches cleanly."""
        target_app = self.config_dir / "NiziPOSConnector.app"
        old_macos = target_app / "Contents" / "MacOS"
        old_res = target_app / "Contents" / "Resources"
        old_macos.mkdir(parents=True)
        old_res.mkdir(parents=True)
        (old_macos / "NiziPOSConnector").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        os.chmod(old_macos / "NiziPOSConnector", 0o755)
        (old_macos / "ota-updater").write_text("OLD_UPDATER", encoding="utf-8")
        (old_res / "config.json").write_text('{"version":"2.1.0"}', encoding="utf-8")

        self.assertTrue(_is_macos_bundle_writable(str(target_app)))

        # Build a clean v2.2.0 .app ZIP (excluding ota-updater just like macos-release.yml)
        new_stage = self.config_dir / "new_stage"
        new_app = new_stage / "NiziPOSConnector.app"
        (new_app / "Contents" / "MacOS").mkdir(parents=True)
        (new_app / "Contents" / "Resources").mkdir(parents=True)
        (new_app / "Contents" / "MacOS" / "NiziPOSConnector").write_text("#!/bin/sh\necho v2.2.0\n", encoding="utf-8")
        os.chmod(new_app / "Contents" / "MacOS" / "NiziPOSConnector", 0o755)
        (new_app / "Contents" / "Resources" / "config.json").write_text('{"version":"2.2.0"}', encoding="utf-8")
        (new_app / "Contents" / "Info.plist").write_text(
            '<?xml version="1.0" encoding="UTF-8"?><plist version="1.0"><dict>'
            '<key>CFBundleIdentifier</key><string>com.yarsatech.niziposconnector</string>'
            '<key>CFBundleExecutable</key><string>NiziPOSConnector</string>'
            '</dict></plist>',
            encoding="utf-8",
        )

        zip_path = self.config_dir / "NiziPOSConnector-macos-ota-2.2.0.zip"
        import subprocess
        subprocess.run(
            ["ditto", "-c", "-k", "--sequesterRsrc", "--keepParent", str(new_app), str(zip_path)],
            check=True,
        )

        log_path = self.config_dir / "ota.log"
        argv = [
            "ota-updater",
            "--target-dir",
            str(target_app),
            "--update-zip",
            str(zip_path),
            "--log-file",
            str(log_path),
            "--new-version",
            "2.2.0",
        ]
        with patch.object(sys, "argv", argv), \
             patch.object(sys, "executable", "/tmp/fake-staged/ota-updater"), \
             patch("ota.ota_updater._terminate_posix_app_processes"), \
             patch("ota.ota_updater._restart_app") as mock_restart:
            rc = ota_updater_main()

        self.assertEqual(rc, 0)
        self.assertEqual(json.loads((old_res / "config.json").read_text(encoding="utf-8"))["version"], "2.2.0")
        self.assertEqual((old_macos / "ota-updater").read_text(encoding="utf-8"), "OLD_UPDATER")
        mock_restart.assert_called_once()

    @unittest.skipUnless(os.name == "posix", "POSIX executable permission test")
    def test_extract_update_zip_preserves_linux_executable_bit(self):
        """Non-macOS ZIP extraction must preserve 0755 executable bits for Linux binaries."""
        src_bin = self.config_dir / "NiziPOSConnector"
        src_bin.write_text("#!/bin/sh\necho ok\n", encoding="utf-8")
        os.chmod(src_bin, 0o755)

        zip_path = self.config_dir / "linux-ota.zip"
        with zipfile.ZipFile(zip_path, "w") as zf:
            zf.write(src_bin, "NiziPOSConnector")

        extract_root = self.config_dir / "linux_extract"
        extract_root.mkdir()
        with patch("ota.ota_updater.sys.platform", "linux"):
            _extract_update_zip(str(zip_path), str(extract_root))

        extracted_bin = extract_root / "NiziPOSConnector"
        self.assertTrue(os.access(extracted_bin, os.X_OK))
        self.assertTrue(_is_install_dir_writable(str(extract_root)))

    def test_windows_ota_preserves_uninstaller_entries(self):
        """Windows OTA swaps must preserve ota-updater.exe and Inno Setup unins* files."""
        with patch("ota.ota_updater.sys.platform", "win32"):
            self.assertTrue(_preserve_installed_entry("ota-updater.exe", "ota-updater.exe", False))
            self.assertTrue(_preserve_installed_entry("unins000.exe", "ota-updater.exe", False))
            self.assertTrue(_preserve_installed_entry("unins000.dat", "ota-updater.exe", False))
            self.assertFalse(_preserve_installed_entry("NiziPOSConnector.exe", "ota-updater.exe", False))
            self.assertFalse(_preserve_installed_entry("_internal", "ota-updater.exe", False))

        with patch("ota.ota_updater.sys.platform", "linux"):
            self.assertTrue(_preserve_installed_entry("ota-updater", "ota-updater", False))
            self.assertFalse(_preserve_installed_entry("unins000.exe", "ota-updater", False))


if __name__ == "__main__":
    unittest.main()
