"""Tests for headless JSON-RPC backend bridge used by native macOS SwiftUI UI."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend_rpc import _dispatch, _snapshot_state
from config import Config


class TestBackendRpc(unittest.TestCase):
    def setUp(self):
        self.mock_device = MagicMock()
        self.mock_device.connected = True
        self.mock_device.port = "/dev/cu.usbserial-10"
        self.mock_device.device_id = "NIZIPOS_B31"
        self.mock_device.firmware_id = "2.1.0"
        self.mock_device._auto_connect = True
        self.mock_device.firmware_update_info = None
        self.mock_device.send_command.return_value = {"success": True, "response": "OK"}

    def test_snapshot_state_structure(self):
        snap = _snapshot_state(self.mock_device)
        self.assertTrue(snap["connected"])
        self.assertEqual(snap["port"], "/dev/cu.usbserial-10")
        self.assertEqual(snap["device_id"], "NIZIPOS_B31")
        self.assertIn("api_key", snap)
        self.assertIn("cors_mode", snap)

    def test_send_command_validation_and_admin_guard(self):
        # Standard operational verb succeeds
        res = _dispatch(self.mock_device, "send_command", {"command": "IDLE", "allow_admin": False})
        self.assertTrue(res["success"])
        self.mock_device.send_command.assert_called_with("IDLE")

        # Admin verb blocked when allow_admin is False
        with self.assertRaises(ValueError):
            _dispatch(self.mock_device, "send_command", {"command": "FORMAT", "allow_admin": False})

        # Admin verb allowed when explicitly requested by local desktop UI
        res_admin = _dispatch(self.mock_device, "send_command", {"command": "RESET", "allow_admin": True})
        self.assertTrue(res_admin["success"])
        self.mock_device.send_command.assert_called_with("RESET")

    def test_auto_connect_and_cors_dispatch(self):
        res = _dispatch(self.mock_device, "set_auto_connect", {"enabled": False})
        self.assertFalse(res["auto_connect"])
        self.mock_device.enable_auto_connect.assert_called_with(False)

        with tempfile.TemporaryDirectory() as td:
            with patch("config.user_config_dir", return_value=td):
                temp_cfg = Config()
                with patch("backend_rpc.config", temp_cfg):
                    out = _dispatch(
                        self.mock_device,
                        "set_cors_settings",
                        {"mode": "allow_all", "origins": ["http://test.localhost:8005/"]},
                    )
                    self.assertEqual(out["cors_mode"], "allow_all")
                    self.assertEqual(out["cors_allowed_origins"], ["http://test.localhost:8005"])

    def test_darwin_launch_ota_updater_stages_outside_bundle(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            macos_dir = root / "NiziPOSConnector.app" / "Contents" / "MacOS"
            macos_dir.mkdir(parents=True)
            updater_exe = macos_dir / "ota-updater"
            main_exe = macos_dir / "NiziPOSConnector"
            updater_exe.write_text("#!/bin/sh\n", encoding="utf-8")
            main_exe.write_text("#!/bin/sh\n", encoding="utf-8")
            staging = root / "staging"
            staging.mkdir()
            zip_path = staging / "update.zip"
            zip_path.write_bytes(b"zip")

            from ota.update_manager import UpdateManager

            with patch("ota.update_manager.sys.platform", "darwin"), \
                 patch("ota.update_manager.subprocess.Popen") as mock_popen:
                UpdateManager.launch_ota_updater(
                    updater_exe=updater_exe,
                    main_exe=main_exe,
                    installed_dir=macos_dir,
                    staging_dir=staging,
                    zip_path=zip_path,
                    log_file=root / "ota.log",
                    new_version="2.2.0",
                )
                spawned_cmd = mock_popen.call_args[0][0]
                self.assertEqual(Path(spawned_cmd[0]), staging / "ota-updater")
                self.assertEqual(mock_popen.call_args[1]["cwd"], str(staging))
                self.assertEqual(spawned_cmd[spawned_cmd.index("--target-dir") + 1], str(root / "NiziPOSConnector.app"))


if __name__ == "__main__":
    unittest.main()
