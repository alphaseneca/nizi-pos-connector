# Changelog

All notable changes to the Nizi POS Connector ecosystem (Desktop Suite and Chrome Web Extension) are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html). Security controls are formally mapped against ISO/IEC 27001:2022, ISO/IEC 25010:2023, and OWASP ASVS v4.0.3 standards.

---

## [2.2.0] - Desktop Connector - 2026-11-16

### Security Remediations (Global IME Bank VAPT Audit Baseline)
- **Administrative Isolation & Filesystem Access Control List Enforcement (NIZI-005 / CWE-732 / ISO 27001 A.12.1.2):**
  - Enforced administrative privilege requirements in `win_setup.iss` (`PrivilegesRequired=admin`).
  - Restricted installation directory strictly to the system 64-bit Program Files root (`{commonpf}\NiziPOSConnector` / `ArchitecturesInstallIn64BitMode=x64compatible`).
  - Applied strict discretionary access control lists (`users-readexec`) across the `{app}` directory hierarchy and all bundled binary components, preventing standard user accounts or user-space processes from modifying or injecting DLLs (`python313.dll`, dependencies).
  - Maintained runtime segregation of DPAPI-encrypted API keys and mutable application logs under isolated user profile directories (`%LOCALAPPDATA%\Yarsa Tech\Nizi POS Connector`).
- **Dashboard Attack Surface Elimination & Pre-Serial Protocol Gatekeeping (NIZI-004 / CWE-20 / OWASP ASVS V5):**
  - Deprecated and permanently excised the interactive "Raw Command" testing card (`#rawCommand`) and JavaScript transmission routine (`sendRaw()`) from the diagnostic web interface (`static/index.html`, `static/app.js`).
  - Added synchronous pre-serial frame sanitization (`validate_serial_frame`) on `/api/command` and WebSocket `ws_send_command` handlers in `web_server.py`.
  - Rejection of control characters (`\r`, `\n`, `\x00-\x1f`, `\x7f`) with `HTTP 400 Bad Request` prior to UART hardware communication.
  - Enforcement of strict operational verb allowlists (`SAFE_TRANSACTION_VERBS`: `QR`, `WAIT`, `PASS`, `FAIL`, `INFO`, `TEXT`, `WARN`, `IDLE`, `WAKE`), immediately rejecting unmapped verbs (such as audit probe `ZZZTEST`) with `HTTP 400 Bad Request`.
  - Enforcement of administrative verb isolation (`FORMAT`, `RESET`, `BLE_CHG_PIN`, `START_RTIMAGE`), rejecting execution attempts across standard network API interfaces.

### Added
- Automated VAPT security verification test suite (`tests/test_vapt_security.py`) verifying diagnostic UI element purge, API authentication enforcement, protocol sanitization, and administrative verb isolation.
- Packaging and uninstallation integrity test suite (`tests/test_install_uninstall_integrity.py`) validating single-instance mutex handling, administrative installer boundaries, and complete uninstaller deletion directives.

### Changed
- Configured `AppMutex=NiziPOSConnectorMutex` and `CloseApplications=yes` in `win_setup.iss` to synchronize with `main.py` mutex and ensure running connector instances are terminated gracefully prior to installation or uninstallation.
- Suppressed compiler warnings (`UsedUserAreasWarning=no`) for intentional per-user credential cleanup routines during uninstallation (`[UninstallDelete]`).
- Pre-extraction cleanup directive (`[InstallDelete]`) configured to eliminate stale application files upon in-place upgrades.

### Fixed
- Cleared compiler directive syntax compatibility with Inno Setup 6.7.2 by omitting unsupported `PrivilegesRequiredOverridesAllowed=none`.

---

## [1.6.0] - Chrome Web Extension - 2026-11-16

### Security Remediations (Global IME Bank VAPT Audit Baseline)
- **Centralized Session-Bound Payment State Machine & Zero-Fallback Verification (NIZI-009 / CWE-345 / ISO 27001 A.14.1.3):**
  - Implemented centralized active session lifecycle management (`activeSession`) inside `NiziPosCore` (`core/content-core.js`), acting as the sole authorization gatekeeper for hardware UART serial commands.
  - Configured EMVCo Tag 62 (subtags 01 and 05) candidate transaction ID extraction, Tag 54 numerical amount extraction, and Tag 53 currency parsing during QR initialization.
  - Eliminated loose fallback verification (`currentSessionAmount == null -> return true`) across all payment adapters.
  - Enforced exact multi-factor correlation before dispatching payment completion frames: verification requires an armed, non-expired session (15-minute TTL) and matching transaction identifiers (`session.transactionIds`).
  - Deterministic hardware display amount binding: display amounts are sourced directly from validated QR session data (`activeSession.amount`), eliminating reliance on external WebSocket message payload anomalies.
  - Anti-replay terminal locking: once a transaction transitions into `TERMINAL_PAID` or `TERMINAL_FAILED`, subsequent replayed or duplicated DOM/WebSocket frames are rejected.
  - Atomic session invalidation: generating a new dynamic QR clears prior session state, active timers, and debounce state.
- **Site Adapter Hardening & Substring Match Elimination:**
  - `fonepay`: Replaced unvalidated substring matches (`indexOf("SUCCESS")`, `indexOf("PAID")`) with discrete terminal response code verification (`code === "RES000"` or `status === "SUCCESS"`), passing normalized trace identifiers and amounts to `NiziPosCore`.
  - `nepalpay`: Standardized EMV parsing and correlation, removing substring matches and routing discrete settlement codes to `NiziPosCore`.
  - `revenue.fcgo`: Hardened status extraction, routing verified treasury voucher identifiers to `NiziPosCore`.
  - `sutra.fcgo` & `sutrarajaswa.fcgo`: Integrated authoritative municipal collection status verification (`chk-coll-status`), binding transaction PRNs and amounts to the active state machine without unauthenticated status overrides.

### Added
- Node.js multi-scenario state machine integration simulation in `tests/test_vapt_security.py` covering genuine settlements, replay attempts, amount tampering, transaction ID mismatches, and rapid session transitions.
- Build packaging pipeline dynamically stamping git tag semver versions (`1.6.0`) during release archive compilation while maintaining repository source files (`manifest.json`, `package.json`) anchored at baseline `0.1.0`.

### Deprecated & Removed
- Removed vulnerable global fallback variables (`currentSessionAmount`, unanchored event listeners).
- Removed raw substring matching across payment gateway message brokers.

---

## [2.1.0] - Desktop Connector - 2026-10-15
- Initial release featuring Waitress WSGI integration, DPAPI key storage, and WebSerial bridge capabilities.
