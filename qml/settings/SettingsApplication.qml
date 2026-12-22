// Role: SettingsApplication.qml (host layer) — standalone Settings window/bootstrap.
// REL: qml/settings/SettingsView.qml, settings.qml – host composition; scripts/settings.sh – launch entry.
pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import "../components"
import "../services"
import "../theme"

ShellRoot {
    id: root
    Loader { source: Qt.resolvedUrl("root:/qml/panels/FeatureBootstrap.qml") }
    property bool initialized: false
    property bool startupFailed: false
    property string requestedPage: Quickshell.env("LME_SETTINGS_PAGE") || "appearance"
    // Hidden-not-quit: a reopen within the linger window reuses the warm engine and backend
    // instead of paying the ~1 s cold start again.
    // Shown from the start: the window may appear before the backend is ready (the
    // startup-failure screen depends on it); close() only hides it.
    property bool shown: true
    property int lingerMs: Number(Quickshell.env("LME_SETTINGS_LINGER_MS") || 60000)
    function close() {
        shown = false;
        if (screenshotPath.length > 0 || lingerMs <= 0) Qt.quit();
        else linger.restart();
    }
    readonly property bool prepared: (FeatureCatalog.ready && Theme.ready && ShellState.backendReady) || startupFailed
    onPreparedChanged: if (prepared) { requestedPage = SettingsRegistry.page(requestedPage).key; initialized = true; }
    readonly property string screenshotPath: Quickshell.env("LME_SETTINGS_SCREENSHOT") || ""
    IpcHandler {
        target: "settings"
        function openPage(page: string): bool {
            if (page) root.requestedPage = FeatureCatalog.settled ? SettingsRegistry.page(page).key : page;
            if (view.item) (view.item as SettingsView).navigate(root.requestedPage);
            window.minimized = false;
            root.shown = true;
            linger.stop();
            return window.visible && !window.minimized;
        }
        function startupPending(): bool { return !root.startupFailed && (!root.initialized || view.status === Loader.Loading); }
    }
    Timer {
        id: startupDeadline
        interval: 15000; running: !root.initialized && !root.startupFailed
        onTriggered: {
            ShellState.statusMessage = "Settings could not finish loading. Check the shell log, then reopen Settings to retry.";
            ShellState.statusError = true;
            root.startupFailed = true;
        }
    }
    FloatingWindow {
        id: window
        visible: root.shown && view.status === Loader.Ready
        title: ShellState.shellName + " Settings" + (ShellState.demo ? " - Demo" : "")
        implicitWidth: 1100; implicitHeight: 780
        minimumSize: Qt.size(800, 600)
        color: "transparent"
        BackgroundEffect.blurRegion: window.visible && (ShellState.liquidBlurEnabled || ShellState.popupBlurEnabled) ? glassBlur : null
        Region { id: glassBlur; regions: [bodyBlur, ...GlassState.popupsFor(window)] }
        SurfaceBlurRegion { id: bodyBlur; surface: view; radius: 28 }
        // Keep native window-manager close consistent with Escape and the close button.
        onClosed: root.close()
        Loader {
            id: view
            anchors.fill: parent
            active: root.initialized
            // Synchronous on purpose: the window stays hidden until the view (and with it the
            // first settings page, built by PageHost) is complete, so this build lands on
            // nothing the user can see. Incubating the view instead opened a window with an
            // empty content pane for about a second, because the incubator paces itself to a
            // third of a frame while anything animates.
            asynchronous: false
            sourceComponent: SettingsView { page: root.requestedPage; active: root.shown; onCloseRequested: root.close() }
        }
        // The undo-first offer surface for the standalone Settings process: the
        // registry is per process, so a reset offered here settles here.
        UndoCard {
            opaqueGlass: true
            anchors.bottom: parent.bottom
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottomMargin: 24
            visible: UndoState.pending
        }
        Timer {
            id: linger
            interval: root.lingerMs
            onTriggered: if (!root.shown) Qt.quit()
        }
        Timer {
            interval: 1400; repeat: true; running: root.screenshotPath.length > 0
            onTriggered: {
                if (!ShellState.backendReady || view.status !== Loader.Ready) return;
                stop();
                view.grabToImage(result => {
                    if (!result.saveToFile(root.screenshotPath)) console.error("Settings screenshot could not be saved");
                    else console.log("Settings screenshot saved");
                    Qt.quit();
                });
            }
        }
    }
}
