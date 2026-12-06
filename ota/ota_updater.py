import argparse
from typing import Optional
import logging
import os
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import zipfile

from config import (
    INSTALL_BACKUP_DIR_PREFIX,
    MAIN_EXE_BASENAME,
    OTA_HELPER_CAPTION,
    OTA_STAGING_DIR_PREFIX,
)


logger = logging.getLogger("nizi_pos_connector.ota_updater")


def _configure_logger(log_file: Optional[str]):
    if not log_file:
        return
    try:
        os.makedirs(os.path.dirname(log_file), exist_ok=True)
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s  %(levelname)-7s  %(name)s  %(message)s",
            datefmt="%H:%M:%S",
            handlers=[logging.FileHandler(log_file, encoding="utf-8"), logging.StreamHandler(sys.stdout)],
        )
    except Exception:
        pass


def _show_error_box(text: str, caption: str = OTA_HELPER_CAPTION):
    """
    Show a platform-appropriate error message box (best-effort).
    """
    if sys.platform.startswith("win"):
        try:
            import ctypes

            ctypes.windll.user32.MessageBoxW(None, text, caption, 0x10)
        except Exception:
            pass
    elif sys.platform.startswith("darwin"):
        try:
            clean_text = text.replace('"', '\\"')
            clean_caption = caption.replace('"', '\\"')
            subprocess.run(
                ["osascript", "-e", f'display alert "{clean_caption}" message "{clean_text}" as critical'],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except Exception:
            pass


def _preserve_installed_entry(entry: str, updater_exe_name_lower: str, is_mac_bundle: bool) -> bool:
    if is_mac_bundle:
        return False
    lower = entry.lower()
    if lower == updater_exe_name_lower:
        return True
    if sys.platform.startswith("win") and lower.startswith("unins"):
        return True
    return False


def _safe_delete_entry(path: str):
    if os.path.isfile(path) or os.path.islink(path):
        os.unlink(path)
    else:
        shutil.rmtree(path, ignore_errors=True)


def _resolve_main_exe_path(base_dir: str) -> Optional[str]:
    name = (MAIN_EXE_BASENAME or "").strip()
    if not name:
        return None
    if sys.platform.startswith("win"):
        candidate = f"{name}.exe"
        candidate_path = os.path.join(base_dir, candidate)
        if os.path.isfile(candidate_path):
            return candidate_path
    elif sys.platform.startswith("linux"):
        candidate = name
        candidate_path = os.path.join(base_dir, candidate)
        if os.path.isfile(candidate_path):
            return candidate_path
    elif sys.platform.startswith("darwin"):
        candidates = [
            name,
            os.path.join(f"{name}.app", "Contents", "MacOS", name),
            os.path.join("Contents", "MacOS", name),
        ]
        for cand in candidates:
            candidate_path = os.path.join(base_dir, cand)
            if os.path.isfile(candidate_path):
                return candidate_path
    return None


def _restart_app(exe_path: str, target_dir: str, console_user: Optional[str] = None):
    """Restart the application across platforms (dropping root when elevated)."""
    if sys.platform.startswith("darwin"):
        app_idx = exe_path.find(".app")
        bundle_path = exe_path[:app_idx + 4] if app_idx != -1 else target_dir
        if console_user and console_user != "loginwindow" and os.geteuid() == 0:
            subprocess.Popen(["sudo", "-u", console_user, "open", "-n", bundle_path])
            return
        subprocess.Popen(["open", "-n", bundle_path])
        return
    if os.name == "posix" and hasattr(os, "geteuid") and os.geteuid() == 0:
        pkexec_uid = os.environ.get("PKEXEC_UID")
        if pkexec_uid and pkexec_uid.isdigit():
            try:
                import pwd

                pw = pwd.getpwuid(int(pkexec_uid))

                def _drop_privs():
                    os.setgid(pw.pw_gid)
                    os.setuid(pw.pw_uid)

                subprocess.Popen([exe_path], cwd=target_dir, preexec_fn=_drop_privs)
                return
            except Exception as e:
                logger.warning("Failed to drop root privileges on Linux relaunch: %s", e)
    subprocess.Popen([exe_path], cwd=target_dir)


def _get_console_user() -> Optional[str]:
    """Return active macOS GUI username, if any."""
    if not sys.platform.startswith("darwin"):
        return None
    try:
        res = subprocess.run(["stat", "-f", "%Su", "/dev/console"], capture_output=True, text=True)
        user = (res.stdout or "").strip()
        if res.returncode == 0 and user and user != "loginwindow":
            return user
    except Exception:
        pass
    return None


def _is_dir_writable(path: str) -> bool:
    """Probe real write access to a directory (reliable across Windows ACLs and POSIX)."""
    if not os.path.isdir(path):
        return False
    probe = os.path.join(path, f".ota_write_probe_{os.getpid()}")
    try:
        with open(probe, "w", encoding="utf-8") as f:
            f.write("")
        os.unlink(probe)
        return True
    except OSError:
        try:
            if os.path.exists(probe):
                os.unlink(probe)
        except OSError:
            pass
        return False


def _is_macos_bundle_writable(target_dir: str) -> bool:
    """Return True if target .app and its Contents directory are writable."""
    if not _is_dir_writable(target_dir):
        return False
    contents = os.path.join(target_dir, "Contents")
    if os.path.isdir(contents) and not _is_dir_writable(contents):
        return False
    return True


def _is_install_dir_writable(target_dir: str) -> bool:
    """Return True if the installed application folder can be modified by current user."""
    if _is_macos_app_bundle(target_dir):
        return _is_macos_bundle_writable(target_dir)
    return _is_dir_writable(target_dir)


def _relaunch_elevated_windows(argv: list[str]) -> int:
    """Request UAC elevation on Windows via ShellExecuteExW and wait for completion."""
    import ctypes
    from ctypes import wintypes

    params = subprocess.list2cmdline(argv[1:])

    class SHELLEXECUTEINFOW(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("fMask", wintypes.ULONG),
            ("hwnd", wintypes.HWND),
            ("lpVerb", wintypes.LPCWSTR),
            ("lpFile", wintypes.LPCWSTR),
            ("lpParameters", wintypes.LPCWSTR),
            ("lpDirectory", wintypes.LPCWSTR),
            ("nShow", ctypes.c_int),
            ("hInstApp", wintypes.HINSTANCE),
            ("lpIDList", ctypes.c_void_p),
            ("lpClass", wintypes.LPCWSTR),
            ("hkeyClass", wintypes.HKEY),
            ("dwHotKey", wintypes.DWORD),
            ("hIconOrMonitor", wintypes.HANDLE),
            ("hProcess", wintypes.HANDLE),
        ]

    SEE_MASK_NOCLOSEPROCESS = 0x00000040
    sei = SHELLEXECUTEINFOW()
    sei.cbSize = ctypes.sizeof(SHELLEXECUTEINFOW)
    sei.fMask = SEE_MASK_NOCLOSEPROCESS
    sei.lpVerb = "runas"
    sei.lpFile = argv[0]
    sei.lpParameters = params
    sei.nShow = 1

    if not ctypes.windll.shell32.ShellExecuteExW(ctypes.byref(sei)):
        logger.error("Windows UAC elevation failed or was cancelled.")
        return 1
    if not sei.hProcess:
        return 0
    ctypes.windll.kernel32.WaitForSingleObject(sei.hProcess, 0xFFFFFFFF)
    exit_code = wintypes.DWORD(1)
    ctypes.windll.kernel32.GetExitCodeProcess(sei.hProcess, ctypes.byref(exit_code))
    ctypes.windll.kernel32.CloseHandle(sei.hProcess)
    return int(exit_code.value)


def _relaunch_elevated(argv: list[str]) -> int:
    """Re-run updater with OS-appropriate administrator privileges."""
    if sys.platform.startswith("darwin"):
        return _relaunch_elevated_macos(argv)
    if sys.platform.startswith("win"):
        return _relaunch_elevated_windows(argv)
    pkexec = shutil.which("pkexec")
    if pkexec:
        res = subprocess.run([pkexec] + argv)
        return res.returncode
    logger.error("No privilege elevation helper (pkexec) found on Linux.")
    return 1


def _relaunch_elevated_macos(argv: list[str]) -> int:
    """Prompt macOS administrator privileges via osascript and re-run updater."""
    quoted_cmd = " ".join(shlex.quote(arg) for arg in argv)
    # Escape backslashes and double quotes for AppleScript string literal
    applescript_cmd = quoted_cmd.replace("\\", "\\\\").replace('"', '\\"')
    res = subprocess.run(
        ["osascript", "-e", f'do shell script "{applescript_cmd}" with administrator privileges'],
        capture_output=True,
        text=True,
    )
    if res.returncode != 0:
        err = (res.stderr or "").strip() or "Administrator authorization failed or was cancelled."
        logger.error("macOS elevated OTA launch failed: %s", err)
    return res.returncode


def _terminate_posix_app_processes(
    target_dir: str,
    main_exe_name: str,
    updater_exe_name: str,
) -> None:
    """Terminate running target app / backend processes without killing this updater or parent."""
    my_pid = os.getpid()
    parent_pid = os.getppid()
    search_terms = [main_exe_name]
    if sys.platform.startswith("darwin"):
        search_terms.append("nizi-pos-backend")

    candidate_pids: set[int] = set()
    for term in search_terms:
        try:
            res = subprocess.run(["pgrep", "-f", term], capture_output=True, text=True)
            if res.returncode == 0:
                for tok in res.stdout.splitlines():
                    tok = tok.strip()
                    if tok.isdigit():
                        candidate_pids.add(int(tok))
        except Exception:
            pass

    if not candidate_pids:
        return

    updater_lower = updater_exe_name.lower()
    target_abs = os.path.abspath(target_dir)
    for pid in sorted(candidate_pids):
        if pid in (my_pid, parent_pid):
            continue
        try:
            ps_res = subprocess.run(
                ["ps", "-p", str(pid), "-o", "command="],
                capture_output=True,
                text=True,
            )
            cmd = (ps_res.stdout or "").strip()
            if not cmd:
                continue
            cmd_lower = cmd.lower()
            if updater_lower and updater_lower in cmd_lower:
                logger.info("Skipping updater process PID %s (%s)", pid, cmd)
                continue
            if target_abs in cmd or any(t in os.path.basename(cmd.split()[0]) for t in search_terms):
                os.kill(pid, getattr(signal, "SIGKILL", 9))
        except ProcessLookupError:
            pass
        except Exception as e:
            logger.warning("Failed to terminate PID %s: %s", pid, e)


def _finalize_macos_bundle(target_dir: str, console_user: Optional[str] = None) -> None:
    """Strip quarantine, ensure user ownership if elevated, and re-sign bundle seal."""
    try:
        subprocess.run(["xattr", "-cr", target_dir], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass
    if console_user and os.geteuid() == 0:
        try:
            subprocess.run(
                ["chown", "-R", f"{console_user}:admin", target_dir],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except Exception:
            pass
    codesign = shutil.which("codesign")
    if codesign:
        res = subprocess.run(
            [codesign, "--force", "--deep", "--sign", "-", target_dir],
            capture_output=True,
            text=True,
        )
        if res.returncode != 0:
            logger.warning("Ad-hoc codesign returned %s: %s", res.returncode, res.stderr.strip())


def _move_with_retry(src: str, dst: str, *, retries: int = 25, delay_s: float = 0.2):
    """
    Windows can temporarily lock files right as the app exits.
    This small retry loop makes the update more robust.
    """
    last_exc: Optional[Exception] = None
    for _ in range(retries):
        try:
            shutil.move(src, dst)
            return
        except PermissionError as e:
            last_exc = e
            time.sleep(delay_s)
        except Exception:
            raise
    if last_exc:
        raise last_exc


def _is_macos_app_bundle(path: Optional[str]) -> bool:
    return bool(path) and sys.platform.startswith("darwin") and path.rstrip(os.sep).endswith(".app")


def _extract_update_zip(update_zip: str, extract_root: str) -> None:
    """Validate archive members against Zip Slip and extract (preserving symlinks on macOS)."""
    extract_root_abs = os.path.abspath(extract_root)
    with zipfile.ZipFile(update_zip, "r") as zf:
        for member in zf.infolist():
            member_target = os.path.abspath(os.path.join(extract_root, member.filename))
            if not member_target.startswith(extract_root_abs + os.sep) and member_target != extract_root_abs:
                raise RuntimeError(f"Zip slip security violation: {member.filename} resolves outside destination")

        if sys.platform.startswith("darwin"):
            ditto_res = subprocess.run(
                ["ditto", "-x", "-k", update_zip, extract_root],
                capture_output=True,
                text=True,
            )
            if ditto_res.returncode != 0:
                raise RuntimeError(f"ditto extraction failed: {ditto_res.stderr.strip()}")
            # Verify no extracted symlink escapes extract_root
            for root_dir, dirnames, filenames in os.walk(extract_root_abs):
                for entry_name in dirnames + filenames:
                    entry_path = os.path.join(root_dir, entry_name)
                    if os.path.islink(entry_path):
                        resolved = os.path.realpath(entry_path)
                        if not resolved.startswith(extract_root_abs + os.sep) and resolved != extract_root_abs:
                            raise RuntimeError(f"Zip slip symlink violation: {entry_name} resolves outside destination")
        else:
            zf.extractall(extract_root)
            # Preserve POSIX file permissions (e.g. Linux +x executable binaries/shared libs)
            if os.name == "posix":
                for member in zf.infolist():
                    if member.is_dir():
                        continue
                    mode = (member.external_attr >> 16) & 0o777
                    if mode:
                        target = os.path.abspath(os.path.join(extract_root, member.filename))
                        if os.path.isfile(target):
                            os.chmod(target, mode)


def _copy_entry_preserving_symlinks(src: str, dst: str) -> None:
    if os.path.lexists(dst):
        _safe_delete_entry(dst)
    if os.path.islink(src):
        os.symlink(os.readlink(src), dst)
    elif os.path.isdir(src):
        shutil.copytree(src, dst, symlinks=True)
    else:
        shutil.copy2(src, dst)


def _find_app_root(extract_root: str, target_dir: Optional[str] = None) -> Optional[str]:
    if _is_macos_app_bundle(target_dir):
        contents_exe = os.path.join(extract_root, "Contents", "MacOS", MAIN_EXE_BASENAME)
        if os.path.isfile(contents_exe):
            return extract_root
        try:
            for name in os.listdir(extract_root):
                candidate = os.path.join(extract_root, name)
                if os.path.isdir(candidate) and os.path.isfile(
                    os.path.join(candidate, "Contents", "MacOS", MAIN_EXE_BASENAME)
                ):
                    return candidate
        except Exception:
            pass
        return None

    if _resolve_main_exe_path(extract_root):
        return extract_root

    try:
        for name in os.listdir(extract_root):
            candidate = os.path.join(extract_root, name)
            if os.path.isdir(candidate) and _resolve_main_exe_path(candidate):
                return candidate
    except Exception:
        pass

    return None


def _update_windows_registry_version(new_version: str):
    if not sys.platform.startswith("win"):
        return
    try:
        import winreg
        key_path = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\Nizi POS Connector_is1"
        try:
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE)
            winreg.SetValueEx(key, "DisplayVersion", 0, winreg.REG_SZ, new_version)
            winreg.CloseKey(key)
            logger.info(f"Updated HKCU registry DisplayVersion to {new_version}")
            return
        except FileNotFoundError:
            logger.info("Uninstall key not found in HKCU, trying HKLM...")

        try:
            key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key_path, 0, winreg.KEY_SET_VALUE)
            winreg.SetValueEx(key, "DisplayVersion", 0, winreg.REG_SZ, new_version)
            winreg.CloseKey(key)
            logger.info(f"Updated HKLM registry DisplayVersion to {new_version}")
        except FileNotFoundError:
            logger.warning("Uninstall key not found in HKLM either.")
        except PermissionError:
            logger.warning("Permission denied writing to HKLM registry.")
    except Exception as e:
        logger.error(f"Failed to update registry: {e}")


def main():
    parser = argparse.ArgumentParser(description="Nizi POS Connector OTA updater helper")
    parser.add_argument(
        "--target-dir", required=True, help=f"Installed folder containing {MAIN_EXE_BASENAME}"
    )
    parser.add_argument("--update-zip", required=True, help="Downloaded OTA zip file")
    parser.add_argument(
        "--main-exe", required=False, help=f"Path to {MAIN_EXE_BASENAME} inside target-dir"
    )
    parser.add_argument("--log-file", required=False, help="Updater log file path")
    parser.add_argument("--new-version", required=False, help="New version of the application")
    parser.add_argument("--elevated", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()

    _configure_logger(args.log_file)

    target_dir = os.path.abspath(args.target_dir)
    update_zip = os.path.abspath(args.update_zip)
    main_exe_arg = args.main_exe
    updater_exe_name = os.path.basename(sys.executable)
    updater_exe_name_lower = updater_exe_name.lower()
    is_mac_bundle = _is_macos_app_bundle(target_dir)

    if not os.path.isdir(target_dir):
        _show_error_box(f"Updater cannot find target folder:\n{target_dir}")
        return 2
    if not os.path.exists(update_zip):
        _show_error_box(f"Updater cannot find update zip:\n{update_zip}")
        return 2

    if not args.elevated and not _is_install_dir_writable(target_dir):
        logger.info("Target install directory requires administrator privileges; requesting elevation...")
        elevated_argv = [
            sys.executable,
            "--target-dir",
            target_dir,
            "--update-zip",
            update_zip,
            "--elevated",
        ]
        if main_exe_arg:
            elevated_argv.extend(["--main-exe", main_exe_arg])
        if args.log_file:
            elevated_argv.extend(["--log-file", args.log_file])
        if args.new_version:
            elevated_argv.extend(["--new-version", args.new_version])
        rc = _relaunch_elevated(elevated_argv)
        if rc != 0:
            _show_error_box("Administrator permission is required to update Nizi POS Connector.")
        return rc

    # Forcibly terminate any running instances of the main app to release file locks
    logger.info(f"Terminating any running instances of {MAIN_EXE_BASENAME}...")
    if sys.platform.startswith("win"):
        try:
            exe_names = [MAIN_EXE_BASENAME]
            if not MAIN_EXE_BASENAME.lower().endswith(".exe"):
                exe_names.append(f"{MAIN_EXE_BASENAME}.exe")
            for name in exe_names:
                subprocess.run(["taskkill", "/F", "/IM", name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            # Give Windows a moment to release locks
            time.sleep(0.5)
        except Exception as e:
            logger.warning(f"Failed to run taskkill: {e}")
    else:
        try:
            _terminate_posix_app_processes(
                target_dir,
                MAIN_EXE_BASENAME.replace(".exe", ""),
                updater_exe_name,
            )
            time.sleep(0.5)
        except Exception as e:
            logger.warning(f"Failed to terminate app processes: {e}")

    # If the log file is inside the target folder, we must avoid moving it during
    # backup on Windows (moving/renaming a file that's open causes WinError 32).
    log_file_abs = os.path.abspath(args.log_file) if args.log_file else None
    console_user = _get_console_user() if is_mac_bundle else None

    backup_dir = None
    staging_dir = None

    try:
        staging_dir = tempfile.mkdtemp(prefix=OTA_STAGING_DIR_PREFIX)
        extract_root = os.path.join(staging_dir, "extract")
        os.makedirs(extract_root, exist_ok=True)

        logger.info(f"Extracting update zip: {update_zip}")
        _extract_update_zip(update_zip, extract_root)

        app_root = _find_app_root(extract_root, target_dir=target_dir)
        if not app_root:
            raise RuntimeError(f"Could not locate {MAIN_EXE_BASENAME} inside the update ZIP.")

        new_main_exe = _resolve_main_exe_path(app_root)
        if not new_main_exe or not os.path.exists(new_main_exe):
            raise RuntimeError(f"Update ZIP does not contain {MAIN_EXE_BASENAME}.")

        main_exe_path = (
            os.path.abspath(main_exe_arg)
            if main_exe_arg
            else (_resolve_main_exe_path(target_dir) or os.path.join(target_dir, MAIN_EXE_BASENAME))
        )

        # Stage backup in system temp so parent directory (/Applications, /opt, Program Files) need not be writable.
        backup_dir = tempfile.mkdtemp(prefix=INSTALL_BACKUP_DIR_PREFIX)

        logger.info(f"Backing up old install to: {backup_dir}")
        for entry in os.listdir(target_dir):
            if _preserve_installed_entry(entry, updater_exe_name_lower, is_mac_bundle):
                continue
            src = os.path.join(target_dir, entry)
            if log_file_abs and os.path.abspath(src).lower() == log_file_abs.lower():
                logger.info("Skipping backup of open log file: ota.log")
                continue
            dst = os.path.join(backup_dir, entry)
            _move_with_retry(src, dst)

        # Copy the new app contents into target_dir.
        logger.info(f"Installing new files into: {target_dir}")
        for entry in os.listdir(app_root):
            if _preserve_installed_entry(entry, updater_exe_name_lower, is_mac_bundle):
                # Safety: never overwrite the running updater or Inno Setup uninstaller.
                continue

            src = os.path.join(app_root, entry)
            dst = os.path.join(target_dir, entry)
            _copy_entry_preserving_symlinks(src, dst)

        if is_mac_bundle:
            # Preserve existing ota-updater inside Contents/MacOS when excluded from OTA ZIP.
            new_updater = os.path.join(target_dir, "Contents", "MacOS", updater_exe_name)
            old_updater = os.path.join(backup_dir, "Contents", "MacOS", updater_exe_name)
            if not os.path.exists(new_updater) and os.path.exists(old_updater):
                os.makedirs(os.path.dirname(new_updater), exist_ok=True)
                shutil.copy2(old_updater, new_updater)
                os.chmod(new_updater, 0o755)
            _finalize_macos_bundle(target_dir, console_user=console_user)

        if not os.path.exists(main_exe_path):
            raise RuntimeError(
                f"Update failed validation: {MAIN_EXE_BASENAME} not found after install."
            )
        if os.name == "posix" and os.path.isfile(main_exe_path):
            os.chmod(main_exe_path, 0o755)

        # Cleanup backup after success.
        try:
            shutil.rmtree(backup_dir, ignore_errors=True)
            backup_dir = None
        except Exception:
            pass

        # Update Windows Registry with the new version if provided
        if args.new_version:
            _update_windows_registry_version(args.new_version)

        # Restart new version.
        logger.info("Restarting updated app...")
        _restart_app(main_exe_path, target_dir, console_user=console_user)
        return 0
    except Exception as e:
        logger.exception("OTA update failed")
        _show_error_box(str(e))

        # Restore previous install if we already moved files.
        if backup_dir and os.path.isdir(backup_dir):
            try:
                # Remove partially installed new files (keep updater and uninstaller).
                for entry in os.listdir(target_dir):
                    if _preserve_installed_entry(entry, updater_exe_name_lower, is_mac_bundle):
                        continue
                    dst = os.path.join(target_dir, entry)
                    _safe_delete_entry(dst)

                # Move backup back.
                for entry in os.listdir(backup_dir):
                    src = os.path.join(backup_dir, entry)
                    dst = os.path.join(target_dir, entry)
                    _move_with_retry(src, dst)

                # Try to launch the current (restored) version.
                if is_mac_bundle:
                    _finalize_macos_bundle(target_dir, console_user=console_user)
                restored_main = _resolve_main_exe_path(target_dir) or os.path.join(target_dir, MAIN_EXE_BASENAME)
                if os.path.exists(restored_main):
                    _restart_app(restored_main, target_dir, console_user=console_user)
            except Exception:
                pass
            finally:
                try:
                    shutil.rmtree(backup_dir, ignore_errors=True)
                except Exception:
                    pass

        return 1
    finally:
        if staging_dir and os.path.isdir(staging_dir):
            try:
                shutil.rmtree(staging_dir, ignore_errors=True)
            except Exception:
                pass


if __name__ == "__main__":
    raise SystemExit(main())

