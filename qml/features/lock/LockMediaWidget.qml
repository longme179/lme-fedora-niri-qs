// SPDX-License-Identifier: AGPL-3.0-or-later
// Adapted from iNiR LockMediaWidget.qml @ edca6cc (GPL-3.0).
pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import QtQuick.Effects
import Qt5Compat.GraphicalEffects as GE
import "../../services"
import "../../theme"
import "../../components"

Rectangle {
    id: root

    required property var player
    required property string title
    required property string artist
    required property string artUrl

    readonly property bool hasPlayer: root.title.length > 0
    readonly property real duration: root.player && root.player.lengthSupported && Number.isFinite(root.player.length) ? Math.max(0, root.player.length) : 0
    readonly property bool progressAvailable: !!(root.player && root.player.positionSupported && root.duration > 0)
    readonly property real position: root.progressAvailable && Number.isFinite(root.player.position)
        ? Math.max(0, Math.min(root.duration, root.player.position)) : 0

    LockArtQuantizer { id: quantizer; artUrl: root.artUrl }
    readonly property color artDominantColor: quantizer.dominant

    // Named `ink` (not `onLayer0`): QML parses on<Prop> as a signal handler for sibling `layer0`.
    readonly property QtObject scheme: QtObject {
        function adapted(base: color, amount: real): color {
            const mixed = Theme.mix(base, root.artDominantColor, amount)
            return Qt.hsla(mixed.hslHue, mixed.hslSaturation, base.hslLightness, 1)
        }
        readonly property color layer0: adapted(Theme.panel, 0.5)
        readonly property color layer1: adapted(Theme.surfaceContainer, 0.5)
        readonly property color ink: adapted(Theme.text, 0.5)
        readonly property color subtext: adapted(Theme.muted, 0.5)
        readonly property color primary: Qt.hsla(root.artDominantColor.hslHue, Theme.accent.hslSaturation, Theme.accent.hslLightness, 1)
        readonly property color secondaryContainer: adapted(Theme.secondaryContainer, 0.3)
    }
    readonly property color cardColor: root.scheme.layer0

    visible: hasPlayer
    implicitWidth: 520
    implicitHeight: 150
    radius: 18
    color: "transparent"
    border.width: 1
    border.color: Theme.border
    // OpacityMask instead of MultiEffect mask: MultiEffect masking blanks the layer on WlSessionLockSurface.
    layer.enabled: true
    layer.effect: GE.OpacityMask {
        maskSource: Rectangle { width: root.width; height: root.height; radius: root.radius }
    }

    Rectangle {
        anchors.fill: parent
        visible: root.artUrl === ""
        color: root.scheme.layer0
    }

    Image {
        anchors.fill: parent
        source: root.artUrl
        sourceSize: Qt.size(128, 128)
        fillMode: Image.PreserveAspectCrop
        asynchronous: true
        cache: false
        visible: root.artUrl !== "" && status === Image.Ready
        opacity: 0.6
        layer.enabled: visible
        layer.effect: MultiEffect {
            blurEnabled: true
            blur: 0.4
            blurMax: 32
            saturation: 0.4
            autoPaddingEnabled: false
        }
    }
    Rectangle {
        anchors.fill: parent
        color: Theme.alpha("#000000", 0.25)
    }
    Rectangle {
        anchors.fill: parent; radius: root.radius; color: "transparent"
        border.width: 18; border.color: Theme.alpha("#000000", 0.05)
    }
    Rectangle {
        anchors.fill: parent; radius: root.radius; color: "transparent"
        border.width: 8; border.color: Theme.alpha("#000000", 0.10)
    }

    RowLayout {
        anchors.fill: parent
        anchors.margins: 14
        spacing: 14

        Rectangle {
            id: artThumb
            Layout.preferredWidth: 110
            Layout.preferredHeight: 110
            Layout.alignment: Qt.AlignVCenter
            radius: 12
            color: root.scheme.layer1
            layer.enabled: true
            layer.effect: GE.OpacityMask {
                maskSource: Rectangle { width: artThumb.width; height: artThumb.height; radius: artThumb.radius }
            }

            Image {
                id: art
                anchors.fill: parent
                source: root.artUrl
                sourceSize: Qt.size(220, 220)
                visible: root.artUrl !== "" && status === Image.Ready
                fillMode: Image.PreserveAspectCrop
                asynchronous: true
                cache: false
            }
            ShellText {
                anchors.centerIn: parent
                visible: !(root.artUrl !== "" && art.status === Image.Ready)
                text: "♫"; color: root.scheme.subtext
                font.family: Theme.fontFamily; font.pixelSize: Theme.counterSize
            }
        }

        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 3

            ShellText {
                Layout.fillWidth: true
                text: root.title
                elide: Text.ElideRight
                color: root.scheme.ink
                font.family: Theme.headingFamily; font.pixelSize: Theme.subheadingSize; font.weight: Theme.subtleEmphasisWeight
            }
            ShellText {
                Layout.fillWidth: true
                visible: text.length > 0
                text: root.artist
                elide: Text.ElideRight
                color: root.scheme.subtext
                font.family: Theme.fontFamily; font.pixelSize: Theme.labelSize
            }

            Item { Layout.fillHeight: true }

            Rectangle {
                Layout.fillWidth: true
                implicitHeight: 6
                radius: 3
                color: root.scheme.secondaryContainer
                Rectangle {
                    width: parent.width * (root.duration > 0 ? Math.min(1, root.position / root.duration) : 0)
                    height: parent.height
                    radius: 3
                    color: root.scheme.primary
                    visible: root.progressAvailable
                }
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 8

                ShellText {
                    // Fixed 44px slot so YouTube MPRIS timestamp drops do not shift the centered transport pills.
                    Layout.preferredWidth: 44; Layout.minimumWidth: 44; Layout.maximumWidth: 44
                    text: root.progressAvailable ? FocusTimer.format(Math.floor(root.position)) : ""
                    color: root.scheme.ink; font.family: Theme.monoFamily; font.pixelSize: Theme.microSize
                }
                Item { Layout.fillWidth: true }

                LiquidButton {
                    text: "⏮"; leftPadding: 20; rightPadding: 20
                    enabled: !!(root.player && root.player.canGoPrevious)
                    onClicked: if (root.player) root.player.previous()
                    palette.button: Theme.alpha(root.scheme.layer1, 0.3)
                    palette.buttonText: root.scheme.ink
                    Accessible.name: "Previous track"
                }
                LiquidButton {
                    text: root.player && root.player.isPlaying ? "⏸" : "▶"
                    leftPadding: 24; rightPadding: 24
                    enabled: !!(root.player && root.player.canTogglePlaying)
                    onClicked: if (root.player) root.player.togglePlaying()
                    palette.button: Theme.alpha(root.scheme.layer1, 0.3)
                    palette.buttonText: root.scheme.primary
                    Accessible.name: root.player && root.player.isPlaying ? "Pause" : "Play"
                }
                LiquidButton {
                    text: "⏭"; leftPadding: 20; rightPadding: 20
                    enabled: !!(root.player && root.player.canGoNext)
                    onClicked: if (root.player) root.player.next()
                    palette.button: Theme.alpha(root.scheme.layer1, 0.3)
                    palette.buttonText: root.scheme.ink
                    Accessible.name: "Next track"
                }

                Item { Layout.fillWidth: true }
                ShellText {
                    Layout.preferredWidth: 44; Layout.minimumWidth: 44; Layout.maximumWidth: 44
                    horizontalAlignment: Text.AlignRight
                    text: root.progressAvailable ? FocusTimer.format(Math.floor(root.duration)) : "—"
                    color: root.scheme.ink; font.family: Theme.monoFamily; font.pixelSize: Theme.microSize
                }
            }
        }
    }

    readonly property bool maskArmed: root.layer.enabled && root.layer.effect !== null
        && artThumb.layer.enabled && artThumb.layer.effect !== null

    // Calling positionChanged() advances Quickshell's local MPRIS clock without D-Bus polling.
    Timer {
        interval: 1000
        repeat: true
        running: root.visible && root.player !== null && root.player.isPlaying
        onTriggered: if (root.player) root.player.positionChanged()
    }
}
