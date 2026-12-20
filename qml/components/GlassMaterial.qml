// SPDX-License-Identifier: AGPL-3.0-or-later
// Glass material/shader binding for shell surfaces; selects blur/optics paths from settings/capabilities.
// REL: qml/components/GlassOptics.qml, qml/components/shaders/liquid-glass.frag(.qsb) – uniforms/effects.
// GOTCHA: Shader/material changes affect many surfaces; keep fallbacks for unsupported/backdrop cases.
pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Window
import "../theme"
import "GlassNesting.js" as GlassNesting

Item {
    id: root
    property real radius: 20
    property real topLeftRadius: radius
    property real topRightRadius: radius
    property real bottomLeftRadius: radius
    property real bottomRightRadius: radius
    property real shadow: 0
    readonly property real pad: shadow > 0 ? Theme.glassShadowPad : 0
    property bool hovered: false
    property bool pressed: false
    readonly property bool software: GraphicsInfo.api === GraphicsInfo.Software
    readonly property var hostWindow: Window.window
    property var hostPage: null
    property var hostSlide: null
    readonly property bool parked: (!!hostPage && hostPage.pageParked === true)
        || (!!hostSlide && hostSlide.dormant === true && !hostSlide.warmupActive)
    readonly property bool active: allowed && Theme.liquidGlass && visible && !parked && width > 0 && height > 0 && !!hostWindow && hostWindow.visible
    // Glass-on-glass nesting (Liquid Glass 2.0, gap G1): every ancestor stratum
    // carrying a glass surface below this one attenuates its rim and grain
    // instead of compounding them.
    readonly property bool isGlassFill: true
    property bool allowed: true
    property bool visualHidden: false
    property bool skipWhenNested: false
    property color tintColor: Theme.panel
    property int nestLevel: 0
    readonly property bool shaderActive: root.active && (!root.skipWhenNested || root.nestLevel === 0)
    readonly property real nest: Math.min(1, nestLevel * 0.5)
    property int nestWalks: 0
    property bool nestQueued: false
    property bool ready: false
    readonly property real baseRim: .45 * (Theme.glass.rim ?? 1)
    objectName: "glassMaterial"

    function syncHostContainers() {
        const stop = root.hostWindow ? root.hostWindow.contentItem : null;
        const hosts = GlassNesting.findParkingHosts(root, stop);
        if (hosts.page !== hostPage) hostPage = hosts.page;
        if (hosts.slide !== hostSlide) hostSlide = hosts.slide;
        if (root.skipWhenNested) {
            const level = GlassNesting.nestLevel(root, stop);
            if (level !== nestLevel) nestLevel = level;
        }
    }
    function updateNest() {
        nestQueued = false;
        if (!root.active) return;
        nestWalks++;
        const stop = root.hostWindow ? root.hostWindow.contentItem : null;
        const level = GlassNesting.nestLevel(root, stop);
        if (level !== nestLevel) nestLevel = level;
    }
    function scheduleNestUpdate() {
        if (!root.active) return;
        if (root.skipWhenNested) {
            updateNest();
            return;
        }
        if (nestQueued) return;
        nestQueued = true;
        Qt.callLater(updateNest);
    }
    // Defer nest/host walks until completion so mid-construction parent assignment
    // does not force LiquidButton.targetFill before its palette/selected bindings finalize.
    onActiveChanged: if (ready) scheduleNestUpdate()
    onParentChanged: if (ready) { syncHostContainers(); scheduleNestUpdate(); }
    onHostWindowChanged: if (ready) { syncHostContainers(); scheduleNestUpdate(); }
    Component.onCompleted: { ready = true; syncHostContainers(); if (root.active) updateNest(); }

    Loader {
        anchors.centerIn: parent
        width: root.width + root.pad * 2
        height: root.height + root.pad * 2
        active: root.shaderActive
        visible: active && !root.visualHidden
        sourceComponent: root.software ? fallback : optical
    }
    Component {
        id: fallback
        Rectangle {
            anchors.centerIn: parent
            width: root.width
            height: root.height
            radius: root.radius
            color: Qt.rgba(0, 0, 0, 0); border.width: 1; border.color: "#60ffffff"
            topLeftRadius: root.topLeftRadius < 0 ? root.radius : root.topLeftRadius
            topRightRadius: root.topRightRadius < 0 ? root.radius : root.topRightRadius
            bottomLeftRadius: root.bottomLeftRadius < 0 ? root.radius : root.bottomLeftRadius
            bottomRightRadius: root.bottomRightRadius < 0 ? root.radius : root.bottomRightRadius
        }
    }
    Component {
        id: optical
        GlassOptics {
            anchors.fill: parent
            panelOpacity: Theme.panelOpacity
            grain: Theme.glass.grain ?? 0.004
            topLeftRadius: root.topLeftRadius < 0 ? root.radius : root.topLeftRadius
            topRightRadius: root.topRightRadius < 0 ? root.radius : root.topRightRadius
            bottomLeftRadius: root.bottomLeftRadius < 0 ? root.radius : root.bottomLeftRadius
            bottomRightRadius: root.bottomRightRadius < 0 ? root.radius : root.bottomRightRadius
            glassPad: root.pad
            shadowAmt: root.shadow * (1 - 0.6 * root.nest)
            tintColor: root.tintColor; tintAmount: 0.35 * 0.5 * (1 - 0.5 * root.nest)
            rim: root.baseRim; nest: root.nest
            bezel: Math.max(3, Math.min(14, Math.min(root.width, root.height) * .28)) * (Theme.glass.edgeWidth ?? 1)
        }
    }
}
