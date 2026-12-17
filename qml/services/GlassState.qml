// SPDX-License-Identifier: AGPL-3.0-or-later
// Role: GlassState.qml (shared layer, fan-in 4).
// Shared component/helper; keep API stable for wide QML reuse.
pragma Singleton
import QtQuick

QtObject {
    id: root
    property var popupRegions: []
    property var modalPopups: []
    function watchPopup(region, enabled) {
        if (enabled && !popupRegions.includes(region)) popupRegions = [...popupRegions, region];
        else if (!enabled && popupRegions.includes(region)) popupRegions = popupRegions.filter(item => item !== region);
    }
    function popupsFor(window) { return popupRegions.filter(region => region.hostWindow === window); }
    function watchModal(popup, window, enabled) {
        if (enabled && window) {
            const existing = modalPopups.find(entry => entry.popup === popup);
            if (existing && existing.window === window) return;
            modalPopups = [...modalPopups.filter(entry => entry.popup !== popup), {popup: popup, window: window}];
        } else if (modalPopups.some(entry => entry.popup === popup)) {
            modalPopups = modalPopups.filter(entry => entry.popup !== popup);
        }
    }
    function hasModalFor(window) { return !!window && modalPopups.some(entry => entry.window === window); }
}
