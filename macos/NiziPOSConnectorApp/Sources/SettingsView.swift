import SwiftUI
import AppKit

struct SettingsView: View {
    @ObservedObject var backend: BackendClient
    @Environment(\.dismiss) private var dismiss

    @State private var copied = false
    @State private var newOrigin = ""
    @State private var selectedOrigin: String?
    @State private var localCorsMode: String = "allowlist"
    @State private var localOrigins: [String] = []

    @State private var showCustomKeySheet = false
    @State private var showRegenerateAlert = false
    @State private var showRevertAlert = false
    @State private var showSaveConfirm = false

    var body: some View {
        VStack(spacing: 0) {
            // Top bar
            HStack(spacing: 10) {
                BrandLogoBadge(size: 24)
                Text("Settings")
                    .font(.system(size: 15, weight: .semibold))
                    .tracking(-0.2)
                Spacer()
                Button("Done") { dismiss() }
                    .keyboardShortcut(.cancelAction)
            }
            .padding(.horizontal, 20)
            .padding(.vertical, 14)

            Divider()

            Form {
                Section {
                    LabeledContent("Active Credential") {
                        HStack(spacing: 6) {
                            Circle()
                                .fill(backend.isCustomApiKey ? BrandTheme.green : BrandTheme.red)
                                .frame(width: 7, height: 7)
                            Text(backend.isCustomApiKey ? "Custom Merchant Key" : "Auto-Generated (256-bit)")
                                .font(.system(size: 11.5, weight: .semibold))
                        }
                        .padding(.horizontal, 9)
                        .padding(.vertical, 4)
                        .background(
                            Capsule().fill((backend.isCustomApiKey ? BrandTheme.green : BrandTheme.red).opacity(0.12))
                        )
                    }

                    HStack(spacing: 10) {
                        Button {
                            NSPasteboard.general.clearContents()
                            NSPasteboard.general.setString(backend.apiKey, forType: .string)
                            withAnimation(BrandTheme.spring) { copied = true }
                            Task {
                                try? await Task.sleep(nanoseconds: 1_800_000_000)
                                await MainActor.run {
                                    withAnimation(BrandTheme.spring) { copied = false }
                                }
                            }
                        } label: {
                            Label(copied ? "Copied" : "Copy Key", systemImage: copied ? "checkmark" : "doc.on.doc")
                                .frame(maxWidth: .infinity)
                        }
                        .buttonStyle(TactileSecondaryButtonStyle(tint: BrandTheme.red))

                        Button {
                            showRegenerateAlert = true
                        } label: {
                            Label("Regenerate Key", systemImage: "arrow.clockwise")
                        }
                        .buttonStyle(TactileSecondaryButtonStyle())
                    }
                } header: {
                    Text("API Authentication")
                } footer: {
                    Text("Authentication credential for connected applications and browser extensions.")
                        .font(.system(size: 11))
                        .foregroundStyle(.secondary)
                }

                Section {
                    VStack(alignment: .leading, spacing: 8) {
                        Text("Standard merchants use the auto-generated 256-bit token. Configure a custom key only if your third-party software requires a fixed pre-shared credential.")
                            .font(.system(size: 11.5))
                            .foregroundStyle(.secondary)

                        HStack(spacing: 8) {
                            Button {
                                showCustomKeySheet = true
                            } label: {
                                Label("Set Custom Key…", systemImage: "key.fill")
                            }
                            .buttonStyle(TactileSecondaryButtonStyle())

                            if backend.isCustomApiKey {
                                Button {
                                    showRevertAlert = true
                                } label: {
                                    Label("Revert to Auto Key", systemImage: "arrow.uturn.backward")
                                }
                                .buttonStyle(TactileSecondaryButtonStyle())
                            }
                        }
                    }
                } header: {
                    Text("Third-Party Integrations")
                }

                Section {
                    Picker("Origin Policy", selection: $localCorsMode) {
                        Text("Allowlist").tag("allowlist")
                        Text("Allow All").tag("allow_all")
                    }
                    .pickerStyle(.segmented)

                    if localCorsMode == "allowlist" {
                        VStack(alignment: .leading, spacing: 8) {
                            List(localOrigins, id: \.self, selection: $selectedOrigin) { origin in
                                Text(origin)
                                    .font(.system(size: 11.5, design: .monospaced))
                                    .padding(.vertical, 2)
                            }
                            .frame(height: 130)
                            .clipShape(RoundedRectangle(cornerRadius: 8, style: .continuous))
                            .overlay(
                                RoundedRectangle(cornerRadius: 8, style: .continuous)
                                    .strokeBorder(BrandTheme.hairline, lineWidth: 1)
                            )

                            HStack(spacing: 8) {
                                TextField("https://your-custom-pos.com", text: $newOrigin)
                                    .textFieldStyle(.roundedBorder)

                                Button("Add") {
                                    let cleaned = newOrigin.trimmingCharacters(in: .whitespacesAndNewlines)
                                        .trimmingCharacters(in: CharacterSet(charactersIn: "/"))
                                    guard !cleaned.isEmpty, !localOrigins.contains(cleaned) else { return }
                                    withAnimation(BrandTheme.spring) {
                                        localOrigins.append(cleaned)
                                        newOrigin = ""
                                    }
                                }
                                .buttonStyle(TactileSecondaryButtonStyle())

                                Button("Remove") {
                                    guard let sel = selectedOrigin else { return }
                                    withAnimation(BrandTheme.spring) {
                                        localOrigins.removeAll { $0 == sel }
                                        selectedOrigin = nil
                                    }
                                }
                                .buttonStyle(TactileSecondaryButtonStyle())
                                .disabled(selectedOrigin == nil)
                            }
                        }
                    }
                } header: {
                    Text("Web Access & CORS Policy")
                }
            }
            .formStyle(.grouped)

            Divider()

            HStack {
                Spacer()
                Button("Cancel") { dismiss() }
                    .buttonStyle(TactileSecondaryButtonStyle())
                Button("Save Changes") { showSaveConfirm = true }
                    .buttonStyle(TactilePrimaryButtonStyle())
            }
            .padding(.horizontal, 20)
            .padding(.vertical, 12)
        }
        .frame(width: 520, height: 610)
        .tint(BrandTheme.red)
        .onAppear {
            localCorsMode = backend.corsMode
            localOrigins = backend.corsAllowedOrigins
        }
        .sheet(isPresented: $showCustomKeySheet) {
            CustomApiKeySheet(backend: backend)
        }
        .alert("Regenerate API Key", isPresented: $showRegenerateAlert) {
            Button("Cancel", role: .cancel) {}
            Button("Regenerate", role: .destructive) {
                Task {
                    if let res = try? await backend.call("regenerate_api_key") {
                        backend.apiKey = res["api_key"] as? String ?? backend.apiKey
                        backend.isCustomApiKey = false
                    }
                }
            }
        } message: {
            Text("Invalidates the active API key immediately. Connected applications and browser extensions must be reconfigured.")
        }
        .alert("Revert to Auto-Generated Key", isPresented: $showRevertAlert) {
            Button("Cancel", role: .cancel) {}
            Button("Revert Key", role: .destructive) {
                Task {
                    if let res = try? await backend.call("regenerate_api_key") {
                        backend.apiKey = res["api_key"] as? String ?? backend.apiKey
                        backend.isCustomApiKey = false
                    }
                }
            }
        } message: {
            Text("Invalidates the active custom merchant key and restores a 256-bit auto-generated credential.")
        }
        .alert("Save Origin Policy", isPresented: $showSaveConfirm) {
            Button("Cancel", role: .cancel) {}
            Button("Save") {
                Task {
                    if let res = try? await backend.call("set_cors_settings", params: [
                        "mode": localCorsMode,
                        "origins": localOrigins,
                    ]) {
                        backend.corsMode = res["cors_mode"] as? String ?? localCorsMode
                        backend.corsAllowedOrigins = res["cors_allowed_origins"] as? [String] ?? localOrigins
                        dismiss()
                    }
                }
            }
        } message: {
            Text("Apply the updated CORS origin policy to incoming local HTTP and WebSocket requests.")
        }
    }
}

struct CustomApiKeySheet: View {
    @ObservedObject var backend: BackendClient
    @Environment(\.dismiss) private var dismiss

    @State private var keyText: String = ""
    @State private var errorMsg: String? = nil

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text("Custom API Key")
                .font(.system(size: 16, weight: .bold))
                .tracking(-0.2)

            Text("Configure a merchant-managed secret key for this connector terminal. Must be 16–32 characters with verified entropy, avoiding repetitive or sequential character patterns.")
                .font(.system(size: 12))
                .foregroundStyle(.secondary)

            VStack(alignment: .leading, spacing: 6) {
                HStack {
                    Text("Secret Key")
                        .font(.system(size: 11.5, weight: .semibold))
                        .foregroundStyle(.secondary)
                    Spacer()
                    Text("\(keyText.trimmingCharacters(in: .whitespacesAndNewlines).count) / 32")
                        .font(.system(size: 11, design: .monospaced))
                        .foregroundStyle(.secondary)
                }

                TextField("Enter custom key (16–32 characters)", text: $keyText)
                    .textFieldStyle(.roundedBorder)

                if let err = errorMsg {
                    Text(err)
                        .font(.system(size: 11.5, weight: .medium))
                        .foregroundStyle(BrandTheme.red)
                }
            }

            HStack {
                Spacer()
                Button("Cancel") { dismiss() }
                    .buttonStyle(TactileSecondaryButtonStyle())
                Button("Save Key") {
                    Task {
                        do {
                            let res = try await backend.call("set_custom_api_key", params: ["key": keyText])
                            backend.apiKey = res["api_key"] as? String ?? keyText
                            backend.isCustomApiKey = true
                            dismiss()
                        } catch {
                            errorMsg = error.localizedDescription
                        }
                    }
                }
                .buttonStyle(TactilePrimaryButtonStyle())
            }
        }
        .padding(22)
        .frame(width: 440)
        .tint(BrandTheme.red)
    }
}

struct ChangeBlePinSheet: View {
    @ObservedObject var backend: BackendClient
    @Environment(\.dismiss) private var dismiss

    @State private var oldPin: String = ""
    @State private var newPin: String = ""
    @State private var showOld: Bool = false
    @State private var showNew: Bool = false

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text("Change BLE PIN")
                .font(.system(size: 16, weight: .bold))
                .tracking(-0.2)

            Text("Enter the current PIN and the new 6-digit PIN.")
                .font(.system(size: 12))
                .foregroundStyle(.secondary)

            VStack(spacing: 10) {
                HStack {
                    Group {
                        if showOld {
                            TextField("Current PIN", text: $oldPin)
                        } else {
                            SecureField("Current PIN", text: $oldPin)
                        }
                    }
                    .textFieldStyle(.roundedBorder)
                    Button {
                        showOld.toggle()
                    } label: {
                        Image(systemName: showOld ? "eye.slash" : "eye")
                            .foregroundStyle(.secondary)
                    }
                    .buttonStyle(.plain)
                }

                HStack {
                    Group {
                        if showNew {
                            TextField("New PIN", text: $newPin)
                        } else {
                            SecureField("New PIN", text: $newPin)
                        }
                    }
                    .textFieldStyle(.roundedBorder)
                    Button {
                        showNew.toggle()
                    } label: {
                        Image(systemName: showNew ? "eye.slash" : "eye")
                            .foregroundStyle(.secondary)
                    }
                    .buttonStyle(.plain)
                }
            }

            HStack {
                Spacer()
                Button("Cancel") { dismiss() }
                    .buttonStyle(TactileSecondaryButtonStyle())
                Button("Change") {
                    let o = oldPin.trimmingCharacters(in: .whitespacesAndNewlines)
                    let n = newPin.trimmingCharacters(in: .whitespacesAndNewlines)
                    guard !o.isEmpty, !n.isEmpty else { return }
                    Task {
                        let res = try? await backend.call("change_ble_pin", params: ["old_pin": o, "new_pin": n])
                        let resp = (res?["response"] as? String ?? "").uppercased()
                        let isErr = ["ERROR", "FAIL", "WRONG", "INVALID"].contains { resp.contains($0) }
                        if (res?["success"] as? Bool) == true && !isErr {
                            backend.showFeedback("BLE PIN changed. Device is rebooting…", isError: false)
                        } else {
                            let err = (res?["response"] as? String) ?? (res?["error"] as? String) ?? "PIN change failed"
                            backend.showFeedback(err, isError: true)
                        }
                        dismiss()
                    }
                }
                .buttonStyle(TactilePrimaryButtonStyle())
            }
        }
        .padding(22)
        .frame(width: 390)
        .tint(BrandTheme.red)
    }
}

struct OtaUpdateSheet: View {
    @ObservedObject var backend: BackendClient

    var body: some View {
        if let ota = backend.otaUpdate {
            VStack(alignment: .leading, spacing: 14) {
                HStack(spacing: 10) {
                    BrandLogoBadge(size: 32)
                    VStack(alignment: .leading, spacing: 2) {
                        Text("Software Update Available")
                            .font(.system(size: 15, weight: .bold))
                        Text("Installed v\(ota.currentVersion) · Available v\(ota.latestVersion)")
                            .font(.system(size: 12, design: .monospaced))
                            .foregroundStyle(.secondary)
                    }
                }

                if backend.otaInstalling {
                    if backend.otaProgressTotal > 0 {
                        ProgressView(
                            value: Double(backend.otaProgressWritten),
                            total: Double(backend.otaProgressTotal)
                        )
                    } else {
                        ProgressView()
                    }
                    Text("Downloading and verifying release package…")
                        .font(.system(size: 12))
                        .foregroundStyle(.secondary)
                } else {
                    Text("Download and install the latest verified Nizi POS Connector release for macOS.")
                        .font(.system(size: 12.5))
                        .foregroundStyle(.secondary)
                }

                if let err = backend.otaError {
                    Text(err)
                        .font(.system(size: 11.5))
                        .foregroundStyle(BrandTheme.red)
                }

                HStack {
                    Spacer()
                    Button("Later") { backend.otaUpdate = nil }
                        .buttonStyle(TactileSecondaryButtonStyle())
                        .disabled(backend.otaInstalling)
                    Button("Update Now") {
                        Task { await backend.installOta() }
                    }
                    .buttonStyle(TactilePrimaryButtonStyle())
                    .disabled(backend.otaInstalling)
                }
            }
            .padding(22)
            .frame(width: 420)
            .tint(BrandTheme.red)
        }
    }
}
