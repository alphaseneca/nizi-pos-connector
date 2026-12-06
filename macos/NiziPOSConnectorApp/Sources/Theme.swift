import SwiftUI
import AppKit

enum BrandTheme {
    static let red = Color(red: 239.0 / 255.0, green: 68.0 / 255.0, blue: 68.0 / 255.0)       // #EF4444
    static let redDark = Color(red: 220.0 / 255.0, green: 38.0 / 255.0, blue: 38.0 / 255.0)    // #DC2626
    static let redSoft = Color(red: 239.0 / 255.0, green: 68.0 / 255.0, blue: 68.0 / 255.0).opacity(0.12)
    static let green = Color(red: 34.0 / 255.0, green: 197.0 / 255.0, blue: 94.0 / 255.0)      // #22C55E
    static let amber = Color(red: 245.0 / 255.0, green: 158.0 / 255.0, blue: 11.0 / 255.0)     // #F59E0B
    static let cardCorner: CGFloat = 12
    static let controlCorner: CGFloat = 8
    static let hairline = Color(nsColor: .separatorColor).opacity(0.6)
    static let spring = Animation.spring(response: 0.28, dampingFraction: 0.82)
}

struct BrandLogoBadge: View {
    var size: CGFloat = 28

    var body: some View {
        ZStack {
            RoundedRectangle(cornerRadius: size * 0.26, style: .continuous)
                .fill(
                    LinearGradient(
                        colors: [BrandTheme.red, BrandTheme.redDark],
                        startPoint: .topLeading,
                        endPoint: .bottomTrailing
                    )
                )
                .frame(width: size, height: size)
            Text("n")
                .font(.system(size: size * 0.62, weight: .heavy, design: .rounded))
                .foregroundStyle(.white)
                .offset(y: -0.5)
        }
        .shadow(color: BrandTheme.red.opacity(0.24), radius: 4, y: 1)
    }
}

struct GroupedSurfaceCard<Content: View>: View {
    let padding: CGFloat
    @ViewBuilder let content: Content

    init(padding: CGFloat = 12, @ViewBuilder content: () -> Content) {
        self.padding = padding
        self.content = content()
    }

    var body: some View {
        content
            .padding(padding)
            .background(
                RoundedRectangle(cornerRadius: BrandTheme.cardCorner, style: .continuous)
                    .fill(Color(nsColor: .controlBackgroundColor).opacity(0.75))
            )
            .overlay(
                RoundedRectangle(cornerRadius: BrandTheme.cardCorner, style: .continuous)
                    .strokeBorder(BrandTheme.hairline, lineWidth: 1)
            )
    }
}

struct TactilePrimaryButtonStyle: ButtonStyle {
    var destructive: Bool = false

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.system(size: 12.5, weight: .semibold))
            .foregroundStyle(.white)
            .padding(.horizontal, 14)
            .padding(.vertical, 8)
            .background(
                RoundedRectangle(cornerRadius: BrandTheme.controlCorner, style: .continuous)
                    .fill(destructive ? Color.red : BrandTheme.red)
                    .brightness(configuration.isPressed ? -0.06 : 0)
            )
            .scaleEffect(configuration.isPressed ? 0.96 : 1.0)
            .animation(.spring(response: 0.18, dampingFraction: 0.72), value: configuration.isPressed)
    }
}

struct TactileSecondaryButtonStyle: ButtonStyle {
    var tint: Color? = nil

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.system(size: 12.5, weight: .medium))
            .foregroundStyle(tint ?? .primary)
            .padding(.horizontal, 12)
            .padding(.vertical, 7)
            .background(
                RoundedRectangle(cornerRadius: BrandTheme.controlCorner, style: .continuous)
                    .fill(
                        tint != nil
                            ? tint!.opacity(configuration.isPressed ? 0.18 : 0.11)
                            : Color(nsColor: .controlBackgroundColor).opacity(configuration.isPressed ? 0.55 : 0.95)
                    )
            )
            .overlay(
                RoundedRectangle(cornerRadius: BrandTheme.controlCorner, style: .continuous)
                    .strokeBorder(
                        tint != nil ? tint!.opacity(0.28) : BrandTheme.hairline,
                        lineWidth: 1
                    )
            )
            .scaleEffect(configuration.isPressed ? 0.96 : 1.0)
            .animation(.spring(response: 0.18, dampingFraction: 0.72), value: configuration.isPressed)
    }
}

struct TactileTileButtonStyle: ButtonStyle {
    var iconColor: Color = .secondary

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.system(size: 12.5, weight: .semibold))
            .foregroundStyle(.primary)
            .frame(maxWidth: .infinity)
            .padding(.vertical, 10)
            .padding(.horizontal, 10)
            .background(
                RoundedRectangle(cornerRadius: 10, style: .continuous)
                    .fill(Color(nsColor: .controlBackgroundColor).opacity(configuration.isPressed ? 0.55 : 0.95))
            )
            .overlay(
                RoundedRectangle(cornerRadius: 10, style: .continuous)
                    .strokeBorder(BrandTheme.hairline, lineWidth: 1)
            )
            .scaleEffect(configuration.isPressed ? 0.96 : 1.0)
            .animation(.spring(response: 0.18, dampingFraction: 0.72), value: configuration.isPressed)
    }
}

struct StatusFeedbackPill: View {
    let message: String
    let isError: Bool

    var body: some View {
        HStack(spacing: 6) {
            Image(systemName: isError ? "exclamationmark.triangle.fill" : "checkmark.circle.fill")
                .font(.system(size: 11, weight: .semibold))
            Text(message)
                .font(.system(size: 11.5, weight: .medium))
                .lineLimit(2)
        }
        .foregroundStyle(isError ? BrandTheme.amber : BrandTheme.green)
        .padding(.horizontal, 10)
        .padding(.vertical, 6)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(
            RoundedRectangle(cornerRadius: 8, style: .continuous)
                .fill((isError ? BrandTheme.amber : BrandTheme.green).opacity(0.12))
        )
        .transition(.opacity.combined(with: .scale(scale: 0.97)))
    }
}
