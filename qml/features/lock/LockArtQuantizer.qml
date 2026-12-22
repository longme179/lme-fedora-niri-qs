// SPDX-License-Identifier: AGPL-3.0-or-later
pragma ComponentBehavior: Bound
import QtQuick
import "../../theme"

Item {
    id: root
    required property url artUrl
    readonly property color fallbackColor: Theme.mix(Theme.purple, Theme.primaryContainer, 0.7)
    property color sampledColor: fallbackColor
    property bool hasSample: false
    readonly property color dominant: hasSample ? sampledColor : fallbackColor

    Canvas {
        id: quantizer
        // Park off-screen inside the clipped card: a Qt Canvas with visible: false never paints.
        x: -width; y: -height
        width: 8; height: 8
        renderStrategy: Canvas.Immediate
        property bool artReady: false
        property string loadingUrl: ""

        function syncArt(): void {
            artReady = false
            if (loadingUrl.length > 0) {
                unloadImage(loadingUrl)
                loadingUrl = ""
            }
            const nextUrl = String(root.artUrl || "")
            if (nextUrl.length === 0) {
                root.hasSample = false
                return
            }
            loadingUrl = nextUrl
            loadImage(nextUrl)
        }

        onPaint: {
            if (!artReady || loadingUrl.length === 0)
                return
            const drawnUrl = loadingUrl
            if (!isImageLoaded(drawnUrl))
                return
            const ctx = getContext("2d")
            ctx.clearRect(0, 0, width, height)
            ctx.drawImage(drawnUrl, 0, 0, width, height)
            const data = ctx.getImageData(0, 0, width, height).data
            let r = 0, g = 0, b = 0
            const samples = width * height
            for (let i = 0; i < samples; i++) {
                r += data[i * 4]; g += data[i * 4 + 1]; b += data[i * 4 + 2]
            }
            root.sampledColor = Theme.mix(
                Qt.rgba(r / samples / 255, g / samples / 255, b / samples / 255, 1),
                Theme.primaryContainer, 0.7)
            root.hasSample = true
            unloadImage(drawnUrl)
            loadingUrl = ""
            artReady = false
        }
        Component.onCompleted: syncArt()
        onImageLoaded: {
            if (loadingUrl.length === 0)
                return
            if (isImageError(loadingUrl)) {
                root.hasSample = false
                unloadImage(loadingUrl)
                loadingUrl = ""
                artReady = false
                return
            }
            if (isImageLoaded(loadingUrl)) {
                artReady = true
                requestPaint()
            }
        }
        Connections {
            target: root
            function onArtUrlChanged() { quantizer.syncArt() }
        }
    }
}
