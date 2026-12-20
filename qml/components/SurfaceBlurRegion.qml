// SPDX-License-Identifier: AGPL-3.0-or-later
// Role: SurfaceBlurRegion.qml (shared layer, fan-in 7).
// Shared component/helper; keep API stable for wide QML reuse.
pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Window
import Quickshell
import "../theme"
import "../services"
import "JellyGeometry.js" as Jelly

Region {
    id: root
    property Item surface: null
    readonly property Rectangle plate: (surface && "item" in surface ? surface.item : surface) as Rectangle
    property bool popup: false
    property real sourceOpacity: 1
    property real opacityThreshold: 0.35
    readonly property var hostWindow: surface ? surface.QsWindow.window : null
    readonly property var geometryItems: {
        const items = [];
        for (let item = surface; item; item = item.parent) items.push(item);
        return items;
    }
    property var transforms: []
    property var elasticities: []
    function trackTransforms() {
        const list = [], effects = [];
        for (const item of geometryItems) {
            for (const transform of item.transform) list.push(transform);
            for (const child of item.children) {
                const effect = child as PopupElasticity;
                if (effect && effect.surface === item) effects.push(effect);
            }
        }
        transforms = list;
        elasticities = effects;
    }
    onGeometryItemsChanged: trackTransforms()
    readonly property rect bounds: {
        // REL: bounds feed both glass paths — the liquid surfaces AND the Materials popup
        // blur (ShellState.popupBlurEnabled), which reuses these per-surface regions; the
        // retired full-screen contentItem region blurred the whole output behind the scrim
        // (the reopen-murk). Battery saver/reduced transparency keep both paths off.
        if ((!Theme.liquidGlass && !ShellState.popupBlurEnabled) || !surface || !hostWindow || !hostWindow.visible) return Qt.rect(0, 0, 0, 0);
        // Region.item does not watch ancestor transforms; follow the existing springs without a timer.
        let alpha = 1;
        for (const item of geometryItems) {
            if (!item.visible || item.opacity <= 0) return Qt.rect(0, 0, 0, 0);
            alpha *= item.opacity;
            void item.x; void item.y; void item.width; void item.height;
            void item.scale; void item.rotation; void item.transformOrigin;
        }
        // Math.min avoids squaring opacity when a Popup host forwards it onto QQuickPopupItem.
        if (Math.min(sourceOpacity, alpha) < opacityThreshold) return Qt.rect(0, 0, 0, 0);
        for (const transform of transforms) {
            if (transform.x !== undefined) void transform.x;
            if (transform.y !== undefined) void transform.y;
            if (transform.xScale !== undefined) void transform.xScale;
            if (transform.yScale !== undefined) void transform.yScale;
            if (transform.angle !== undefined) void transform.angle;
            if (transform.origin !== undefined) void transform.origin;
        }
        return surface.mapToItem(hostWindow.contentItem, 0, 0, surface.width, surface.height);
    }
    readonly property bool active: bounds.width > 0 && bounds.height > 0
    readonly property var warps: elasticities.filter(effect => effect && effect.rendering && !effect.software)
    readonly property var contour: {
        if (!active || !warps.length || !surface) return null;
        const radii = ["topRightRadius", "bottomRightRadius", "bottomLeftRadius", "topLeftRadius"].map(name => plate && plate[name] >= 0 ? plate[name] : plate ? plate.radius : Theme.radius);
        return Jelly.outlineFlat(surface.width, surface.height, radii);
    }
    readonly property var deformation: warps.map(effect => [effect.strain, effect.horizontal, effect.bounded, effect.surface.width, effect.surface.height])
    readonly property var renderWindow: surface ? surface.Window.window : null
    property var strips: []
    property var warpScratch: new Float64Array(192)
    property string lastMaskKey: ""
    property bool dirty: false
    function invalidate() {
        if (!active || !warps.length) { dirty = false; lastMaskKey = ""; if (strips.length) strips = []; }
        else { dirty = true; if (renderWindow) renderWindow.update(); }
    }
    function mapping(from, to) {
        const a = from.mapToItem(to, 0, 0), b = from.mapToItem(to, 1, 0), c = from.mapToItem(to, 0, 1);
        return [a.x, a.y, b.x - a.x, b.y - a.y, c.x - a.x, c.y - a.y];
    }
    function rebuild() {
        if (!dirty || !surface || !hostWindow || !contour) { dirty = false; return; }
        dirty = false;
        const matrices = [];
        let owner = surface;
        for (const effect of warps) { matrices.push(mapping(owner, effect.surface)); owner = effect.surface; }
        const finalMap = mapping(owner, hostWindow.contentItem);
        const key = Jelly.maskKey(matrices, deformation, finalMap, hostWindow.width, hostWindow.height);
        if (key === lastMaskKey) return;
        lastMaskKey = key;
        if (!warpScratch || warpScratch.length < contour.length) warpScratch = new Float64Array(contour.length);
        const count = Jelly.warpContourFlat(contour, matrices, deformation, finalMap, warpScratch);
        strips = Jelly.stripsFlat(warpScratch, count, hostWindow.width, hostWindow.height);
    }
    onBoundsChanged: invalidate()
    onContourChanged: { lastMaskKey = ""; invalidate(); }
    onDeformationChanged: invalidate()
    onRenderWindowChanged: invalidate()
    readonly property Connections frames: Connections {
        target: root.active && root.warps.length > 0 ? root.renderWindow : null
        // All springs have advanced here; publish one matching mask before this frame's sync.
        function onAfterAnimating() { root.rebuild(); }
    }
    property int bandCapacity: 0
    onStripsChanged: {
        if (strips.length > bandCapacity) bandCapacity = Math.ceil(strips.length / 16) * 16;
    }
    readonly property Instantiator bands: Instantiator {
        active: root.bandCapacity > 0
        // Retain a bounded Region pool across opens/closes instead of destroying/recreating every flight.
        model: root.bandCapacity
        delegate: Region {
            required property int index
            readonly property var band: root.active && root.warps.length > 0 ? root.strips[index] : null
            x: band ? band.x : 0; y: band ? band.y : 0
            width: band ? band.width : 0; height: band ? band.height : 0
        }
        onObjectAdded: (index, object) => root.regions.push(object)
        onObjectRemoved: (index, object) => { root.regions = root.regions.filter(region => region !== object); }
    }
    readonly property bool useStripRegions: warps.length > 0 && strips.length > 0
    readonly property real radiusScale: surface && active ? Math.min(bounds.width / Math.max(1, surface.width), bounds.height / Math.max(1, surface.height)) : 1
    x: Math.floor(bounds.x); y: Math.floor(bounds.y)
    width: active && !useStripRegions ? Math.ceil(bounds.x + bounds.width) - x : 0
    height: active && !useStripRegions ? Math.ceil(bounds.y + bounds.height) - y : 0
    radius: Math.round((plate ? plate.radius : Theme.radius) * radiusScale)
    function corner(name) {
        return plate && plate[name] >= 0 ? Math.round(plate[name] * radiusScale) : radius;
    }
    topLeftRadius: corner("topLeftRadius"); topRightRadius: corner("topRightRadius")
    bottomLeftRadius: corner("bottomLeftRadius"); bottomRightRadius: corner("bottomRightRadius")
    onActiveChanged: GlassState.watchPopup(root, popup && active)
    onPopupChanged: GlassState.watchPopup(root, popup && active)
    Component.onCompleted: { trackTransforms(); Qt.callLater(trackTransforms); GlassState.watchPopup(root, popup && active); }
    Component.onDestruction: GlassState.watchPopup(root, false)
}
