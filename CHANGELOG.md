# Changelog

All notable changes to the Nizi POS Connector ecosystem (Desktop Application and Chrome Web Extension) are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and security controls are mapped to ISO/IEC 27001:2022, ISO/IEC 25010:2023, and OWASP ASVS v4.0.3 standards.

---

## [2.2.0 / 1.6.0] - 2026-11-16

### Security Remediations (VAPT Audit Baseline)
- **Directory Isolation & Access Control Lists (NIZI-005 / CWE-732 / ISO 27001 A.12.1.2):**
  - Enforced administrative privilege elevation in Windows installer (`PrivilegesRequired=admin`), preventing unprivileged execution or fallback.
  - Locked deployment path strictly to 64-bit Program Files (`C:\Program Files\NiziPOSConnector`).
  - Configured discretionary access control lists (`users-readexec`) across the application directory and runtime binaries, preventing unprivileged standard user accounts or user-space processes from modifying or planting DLLs.
  - Isolated sensitive credential stores (Windows DPAPI keys) and mutable logs to `%LOCALAPPDATA%\Yarsa Tech\Nizi POS Connector`.
- **Diagnostic Attack Surface Elimination & Pre-Serial Protocol Gatekeeping (NIZI-004 / CWE-20 / OWASP ASVS V5):**
  - Excised the interactive "Raw Command" card and JavaScript transmission routine (`sendRaw()`) from the diagnostic dashboard.
  - Enforced synchronous pre-serial validation on `/api/command` and WebSocket connections prior to hardware UART transmission.
  - Rejection of control characters (`\r`, `\n`, `\x00-\x1f`, `\x7f`) with `HTTP 400 Bad Request`.
  - Enforced strict operational verb allowlists (`SAFE_TRANSACTION_VERBS`: `QR`, `WAIT`, `PASS`, `FAIL`, `INFO`, `TEXT`, `WARN`, `IDLE`, `WAKE`), immediately rejecting unmapped verbs (such as audit probe `ZZZTEST`) with `HTTP 400 Bad Request`.
  - Isolated administrative verbs (`FORMAT`, `RESET`, `BLE_CHG_PIN`, `START_RTIMAGE`) from network API invocation.
- **Centralized Session-Bound Payment State Machine & Zero-Fallback Verification (NIZI-009 / CWE-345 / ISO 27001 A.14.1.3):**
  - Implemented centralized active session lifecycle management (`activeSession`) in `NiziPosCore` as the sole authorization gatekeeper for hardware UART commands.
  - Extracted candidate transaction identifiers from EMVCo Tag 62 (subtags 01 and 05), Tag 54 amounts, and Tag 53 currencies upon QR code generation.
  - Completely removed unvalidated substring matching (`indexOf("SUCCESS")`, `indexOf("PAID")`) and loose fallback checks across all payment adapters.
  - Enforced multi-factor session binding requiring active session presence, non-expired TTL (15 minutes), and candidate transaction identifier verification before dispatching payment completion frames.
  - Deterministic hardware display amount binding: display amounts are bound to `activeSession.amount`, preventing reliance on inconsistent completion payloads.
  - Enforced anti-replay terminal locking: terminal state locks upon reaching `TERMINAL_PAID` or `TERMINAL_FAILED`, rejecting duplicate or replayed completion frames.
  - Atomic session invalidation: QR replacement immediately clears active session state and resets debounce counters.
- **Site Adapter Settlement Hardening:**
  - Standardized discrete terminal response code extraction across Fonepay (`code === "RES000"` / `status === "SUCCESS"`), NepalPay, Revenue FCGO, and Sutra platforms (`chk-coll-status`), routing structured IDs and amounts to `NiziPosCore`.

### Added
- Automated VAPT security verification test suite (`tests/test_vapt_security.py`) covering diagnostic UI element removal, API authentication enforcement, protocol sanitization, administrative verb isolation, and an end-to-end multi-scenario Node.js state machine simulation.
- Packaging and uninstallation integrity test suite (`tests/test_install_uninstall_integrity.py`) validating single-instance mutex handling, administrative installer boundaries, and complete uninstaller deletion directives.
- Dynamic extension packaging pipeline injecting git release tags during build while maintaining repository source files (`manifest.json`, `package.json`) anchored at baseline `0.1.0`.

### Changed
- Configured `AppMutex=NiziPOSConnectorMutex` and `CloseApplications=yes` in `win_setup.iss` to synchronize with `main.py` mutex and ensure running connector instances are terminated gracefully prior to installation or uninstallation.
- Configured uninstaller directives (`[UninstallDelete]`) to completely remove application binaries, local caches (`%LOCALAPPDATA%`), and roaming credentials (`%APPDATA%`).
- Configured in-place upgrade directives (`[InstallDelete]`) to purge stale files before extracting updated binaries.
- Suppressed compiler warnings (`UsedUserAreasWarning=no`) for intentional per-user credential cleanup routines during uninstallation.

### Removed
- Removed raw command diagnostic dashboard input interface.
- Removed vulnerable global fallback variables and unanchored event listeners in the extension core.
- Removed raw substring matching across payment gateway message brokers.
