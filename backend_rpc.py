"""
Headless JSON-RPC bridge over stdin/stdout for native desktop frontends (macOS SwiftUI).

Runs Waitress WSGI + DeviceManager auto-connect without spawning PyQt6 UI, and
exposes local-only pipe RPC for desktop controls (including administrative
serial verbs that remain blocked on the HTTP/WebSocket API).
"""

from __future__ import annotations

import hashlib
import io
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from typing import Any

from PIL import Image

from config import (
    APP_NAME,
    APP_VERSION,
    MAIN_EXE_BASENAME,
    OTA_HTTP_USER_AGENT,
    OTA_TEMP_DIR_NAME,
    UPDATER_EXE_BASENAME,
    config,
)
from device_manager import validate_serial_frame
from ota.firmware_api import build_update_url, extract_model_code, get_languages
from ota.update_manager import UpdateManager
from web_server import get_device_manager, start_server_thread

logger = logging.getLogger("nizi_pos_connector.backend_rpc")
_STDOUT_LOCK = threading.Lock()


def _emit(payload: dict[str, Any]) -> None:
    line = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
    with _STDOUT_LOCK:
        sys.stdout.write(line + "\n")
        sys.stdout.flush()


def _parse_get_idle(response: str) -> dict[str, str]:
    result: dict[str, str] = {}
    if not response:
        return result
    for part in response.split(","):
        if ":" in part:
            k, v = part.split(":", 1)
            result[k.strip().lower()] = v.strip()
        elif "=" in part:
            k, v = part.split("=", 1)
            result[k.strip().lower()] = v.strip()
    return result


def _snapshot_state(device) -> dict[str, Any]:
    update_info = getattr(device, "firmware_update_info", None)
    return {
        "app_name": APP_NAME,
        "app_version": APP_VERSION,
        "server_url": f"http://{config.server_host}:{config.server_port}",
        "connected": bool(device.connected),
        "port": device.port,
        "device_id": device.device_id,
        "firmware_id": device.firmware_id,
        "auto_connect": bool(getattr(device, "_auto_connect", True)),
        "firmware_update_info": update_info if isinstance(update_info, dict) else None,
        "api_key": config.api_key,
        "is_custom_api_key": config.is_custom_api_key,
        "cors_mode": config.cors_mode,
        "cors_allowed_origins": config.cors_allowed_origins,
        "log_file": str(config.config_dir / "app.log"),
    }


def _compress_jpeg_for_device(image_path: str, width: int, height: int) -> bytes:
    with open(image_path, "rb") as f:
        raw = f.read()
    img = Image.open(io.BytesIO(raw))
    if img.mode != "RGB":
        img = img.convert("RGB")
    img = img.resize((width, height), Image.Resampling.LANCZOS)

    quality = 95
    jpeg_data = b""
    while quality > 5:
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=quality, optimize=False)
        jpeg_data = buf.getvalue()
        if len(jpeg_data) <= 30 * 1024:
            break
        quality -= 5
    if len(jpeg_data) > 30 * 1024:
        raise ValueError("Compressed image exceeds 30KB device limit.")
    return jpeg_data


def _dispatch(device, method: str, params: dict[str, Any]) -> Any:
    if method == "get_state":
        return _snapshot_state(device)

    if method == "list_ports":
        return {"ports": device.get_available_ports()}

    if method == "connect":
        return device.connect(port=params.get("port"))

    if method == "disconnect":
        return device.disconnect()

    if method == "set_auto_connect":
        enabled = bool(params.get("enabled", True))
        device.enable_auto_connect(enabled)
        return {"success": True, "auto_connect": enabled}

    if method == "send_command":
        cmd = str(params.get("command") or "")
        allow_admin = bool(params.get("allow_admin", False))
        clean = validate_serial_frame(cmd, allow_admin=allow_admin)
        return device.send_command(clean)

    if method == "query_device_settings":
        out: dict[str, Any] = {}
        res_vol = device.get_volume()
        if res_vol.get("success") and "**" in (res_vol.get("response") or ""):
            try:
                out["volume"] = int(res_vol["response"].split("**")[1])
            except ValueError:
                pass

        res_bright = device.get_brightness()
        if res_bright.get("success") and "**" in (res_bright.get("response") or ""):
            try:
                out["brightness"] = int(res_bright["response"].split("**")[1])
            except ValueError:
                pass

        res_ble = device.is_ble_on()
        if res_ble.get("success") and res_ble.get("response") is not None:
            out["ble"] = res_ble["response"] == "TRUE"

        res_idle = device.get_idle()
        if res_idle.get("success") and res_idle.get("response"):
            parsed = _parse_get_idle(res_idle["response"])
            if parsed:
                out["idle"] = parsed

        res_pin = device.is_ble_pin_changed()
        if res_pin.get("success") and res_pin.get("response") is not None:
            out["ble_pin_changed"] = res_pin["response"] == "TRUE"
        return out

    if method == "set_volume":
        return device.set_volume(int(params["value"]))

    if method == "set_brightness":
        return device.set_brightness(int(params["value"]))

    if method == "set_timeout":
        return device.set_timeout(int(params["qr_ms"]), int(params["pf_ms"]))

    if method == "set_ble":
        return device.set_ble(bool(params["enabled"]))

    if method == "activate_buzzer":
        return device.activate_buzzer(1 if params.get("enabled") else 0)

    if method == "change_ble_pin":
        return device.change_ble_pin(str(params["old_pin"]), str(params["new_pin"]))

    if method == "reset_ble_pin":
        return device.reset_ble_pin()

    if method == "set_idle_mode":
        mode = str(params.get("mode") or "SLEEP_WAKE").upper()
        img1 = str(params.get("img1") or "IMG1")
        if mode == "SLEEP_WAKE":
            return device.set_idle_sleep_wake(img1, int(params["sleep_ms"]), int(params["wake_ms"]))
        if mode == "SINGLE":
            return device.set_idle_single(img1)
        if mode == "CYCLE":
            return device.set_idle_cycle(
                img1, int(params["time1_ms"]), str(params.get("img2") or "IMG2"), int(params["time2_ms"])
            )
        if mode == "SLEEP":
            return device.set_idle_sleep(img1, int(params["inactivity_ms"]))
        raise ValueError(f"Unsupported idle mode: {mode}")

    if method == "upload_image":
        jpeg = _compress_jpeg_for_device(
            str(params["path"]), int(params.get("width", 240)), int(params.get("height", 320))
        )
        return device.upload_image(jpeg)

    if method == "upload_wallpaper":
        jpeg = _compress_jpeg_for_device(
            str(params["path"]), int(params.get("width", 240)), int(params.get("height", 320))
        )
        return device.upload_wallpaper(jpeg, slot2=bool(params.get("slot2", False)))

    if method == "get_languages":
        return {"languages": get_languages()}

    if method == "build_language_url":
        lang = str(params["language"])
        model = getattr(device, "model", None) or extract_model_code(device.device_id) or "B31"
        url = build_update_url(model=model, port=device.port, language=lang)
        device.suspend_auto_connect(120)
        if device.connected:
            threading.Thread(target=device.disconnect, daemon=True).start()
        return {"url": url}

    if method == "suspend_and_disconnect":
        duration = int(params.get("duration", 120))
        device.suspend_auto_connect(duration)
        if device.connected:
            threading.Thread(target=device.disconnect, daemon=True).start()
        return {"success": True}

    if method == "regenerate_api_key":
        key = config.regenerate_api_key()
        return {"api_key": key, "is_custom_api_key": False}

    if method == "set_custom_api_key":
        key = config.set_custom_api_key(str(params["key"]))
        return {"api_key": key, "is_custom_api_key": True}

    if method == "set_cors_settings":
        mode = str(params["mode"])
        origins = [str(x) for x in (params.get("origins") or [])]
        config.set_cors_settings(mode, origins)
        return {"cors_mode": config.cors_mode, "cors_allowed_origins": config.cors_allowed_origins}

    if method == "read_logs":
        n = int(params.get("lines", 80))
        log_file = config.config_dir / "app.log"
        if not log_file.exists():
            return {"text": "Log file does not exist yet."}
        with open(log_file, "r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
        return {"text": "".join(lines[-n:])}

    if method == "check_ota":
        from ota.github import normalize_github_repo

        repo = normalize_github_repo(getattr(config, "github_repo", "") or "") or ""
        updater = UpdateManager(
            github_repo=repo,
            current_version=APP_VERSION,
            config_dir=config.config_dir,
        )
        updater._write_log(f"[startup_check] current_version={APP_VERSION!r} github_repo={repo!r}")
        info = updater._get_update_info()
        if not info:
            return {"update_available": False, "current_version": APP_VERSION}
        return {
            "update_available": True,
            "current_version": APP_VERSION,
            "latest_version": info.latest_version,
            "zip_url": info.zip_url,
            "sha256": info.sha256,
        }

    if method == "install_ota":
        import requests

        zip_url = str(params["zip_url"])
        expected_sha = str(params["sha256"])
        latest_version = str(params["latest_version"])
        staging_dir = tempfile.mkdtemp(prefix=f"{OTA_TEMP_DIR_NAME}_")
        zip_path = Path(staging_dir) / f"update_{latest_version}.zip"

        headers = {"User-Agent": OTA_HTTP_USER_AGENT}
        written = 0
        with requests.get(zip_url, headers=headers, stream=True, timeout=(10, 180)) as r:
            r.raise_for_status()
            total = int(r.headers.get("Content-Length") or 0)
            with open(zip_path, "wb") as f:
                for chunk in r.iter_content(chunk_size=65536):
                    if not chunk:
                        continue
                    f.write(chunk)
                    written += len(chunk)
                    _emit({"event": "ota_progress", "data": {"written": written, "total": total}})

        h = hashlib.sha256()
        with open(zip_path, "rb") as f:
            for block in iter(lambda: f.read(1024 * 1024), b""):
                h.update(block)
        if h.hexdigest().lower() != expected_sha.lower():
            shutil.rmtree(staging_dir, ignore_errors=True)
            raise RuntimeError("OTA download verification failed (SHA-256 mismatch).")

        installed_dir = Path(os.path.dirname(sys.executable))
        updater_exe = installed_dir / UPDATER_EXE_BASENAME
        main_exe = installed_dir / MAIN_EXE_BASENAME
        if not updater_exe.exists() or not main_exe.exists():
            shutil.rmtree(staging_dir, ignore_errors=True)
            raise RuntimeError("OTA updater or main executable not found inside app bundle.")

        target_dir = UpdateManager._resolve_ota_target_dir(installed_dir)
        subprocess.Popen(
            [
                str(updater_exe),
                "--target-dir",
                str(target_dir),
                "--update-zip",
                str(zip_path),
                "--main-exe",
                str(main_exe),
                "--log-file",
                str(config.config_dir / "ota.log"),
                "--new-version",
                latest_version,
            ],
            close_fds=True,
            cwd=str(installed_dir),
        )
        return {"launched": True}

    raise ValueError(f"Unknown RPC method: {method}")


def run_headless_rpc() -> int:
    """Start headless Waitress + DeviceManager and process stdin JSON-RPC until EOF."""
    logger.info("Starting headless RPC backend (%s v%s)...", APP_NAME, APP_VERSION)
    start_server_thread()
    device = get_device_manager()

    original_cb = device._on_status_change

    def _on_status(connected: bool, port: str | None) -> None:
        if original_cb:
            original_cb(connected, port)
        _emit({"event": "status_changed", "data": _snapshot_state(device)})

    device.set_status_callback(_on_status)
    device.start_auto_connect()

    _emit({"event": "ready", "data": _snapshot_state(device)})

    def _handle_line(raw_line: str) -> None:
        req = json.loads(raw_line)
        req_id = req.get("id")
        method = req.get("method", "")
        params = req.get("params") or {}
        try:
            result = _dispatch(device, method, params)
            _emit({"id": req_id, "ok": True, "result": result})
        except Exception as exc:
            logger.exception("RPC error in %s", method)
            _emit({"id": req_id, "ok": False, "error": str(exc)})

    for line in sys.stdin:
        text = line.strip()
        if not text:
            continue
        # Run potentially blocking serial/network RPCs in worker threads
        threading.Thread(target=_handle_line, args=(text,), daemon=True).start()

    logger.info("stdin closed; shutting down headless backend.")
    try:
        device.disconnect()
    except Exception:
        pass
    return 0
