import Observation

/// Navigation and help belong to one workspace window; project data lives in StudioStore.
@MainActor
@Observable
final class StudioWindowState {
    var selection: StudioSection = .overview {
        didSet {
            guard selection != oldValue else { return }
            StudioLog.sidebar.info("Selected sidebar item: \(self.selection.rawValue, privacy: .public)")
        }
    }
    var showHelp = false
}
