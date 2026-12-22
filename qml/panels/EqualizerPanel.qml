pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../services"
import "../theme"

// Serpantinum equalizer panel port: staged band editing with the lightning
// sweep, preset chips, a dimming Dynamic EQ overlay, and the audio view with
// balance, channel flags, dynamic range and the channel test tone.
GlassPanel {
    id: root
    implicitWidth: 620
    implicitHeight: bodyCol.implicitHeight + 40
    focus: true
    Keys.onEscapePressed: ShellState.closePanels()

    property bool presented: false
    property int pageIndex: 0
    property real introHeader: 1
    property real introSliders: 1
    property real introPresets: 1
    property Translate headerShift: Translate { y: 12 * (1 - root.introHeader) }
    property Translate presetsShift: Translate { y: 18 * (1 - root.introPresets) }
    property real introBalance: 1
    property real introFlags: 1
    property real introDynamics: 1

    readonly property var eqData: EqualizerState.eqData
    readonly property bool dynamicOn: eqData ? eqData.dyneq === true : false
    property real dynamicDim: dynamicOn ? 1.0 : 0.0
    Behavior on dynamicDim { enabled: Theme.animations; NumberAnimation { duration: Motion.scaled(250); easing.type: Easing.OutCubic } }

    onPresentedChanged: {
        if (!presented)
            return;
        EqualizerState.refresh();
        playIntro();
    }
    Component.onCompleted: {
        if (presented) {
            EqualizerState.refresh();
            playIntro();
        }
    }

    function playIntro() {
        if (!Theme.animations) {
            introHeader = 1; introSliders = 1; introPresets = 1;
            introBalance = 1; introFlags = 1; introDynamics = 1;
            return;
        }
        introHeader = 0; introSliders = 0; introPresets = 0;
        if (pageIndex === 1) {
            introBalance = 0; introFlags = 0; introDynamics = 0;
            playAudioIntro();
        } else {
            introBalance = 1; introFlags = 1; introDynamics = 1;
        }
        introAnim.restart();
    }

    onPageIndexChanged: if (pageIndex === 1) playAudioIntro()

    function playAudioIntro() {
        if (!Theme.animations) {
            introBalance = 1; introFlags = 1; introDynamics = 1;
            return;
        }
        introBalance = 0; introFlags = 0; introDynamics = 0;
        audioIntroAnim.restart();
    }

    ParallelAnimation {
        id: introAnim
        running: false
        SequentialAnimation {
            PauseAnimation { duration: Motion.scaled(60) }
            NumberAnimation { target: root; property: "introHeader"; from: 0; to: 1.0; duration: Motion.scaled(710); easing.type: Easing.OutQuart }
        }
        SequentialAnimation {
            PauseAnimation { duration: Motion.scaled(180) }
            NumberAnimation { target: root; property: "introSliders"; from: 0; to: 1.0; duration: Motion.scaled(860); easing.type: Easing.OutExpo }
        }
        SequentialAnimation {
            PauseAnimation { duration: Motion.scaled(300) }
            NumberAnimation { target: root; property: "introPresets"; from: 0; to: 1.0; duration: Motion.scaled(810); easing.type: Easing.OutBack; easing.overshoot: 0.8 }
        }
    }

    SequentialAnimation {
        id: audioIntroAnim
        running: false
        NumberAnimation { target: root; property: "introBalance"; from: 0; to: 1.0; duration: Motion.scaled(560); easing.type: Easing.OutQuart }
        PauseAnimation { duration: Motion.scaled(60) }
        NumberAnimation { target: root; property: "introFlags"; from: 0; to: 1.0; duration: Motion.scaled(560); easing.type: Easing.OutQuart }
        PauseAnimation { duration: Motion.scaled(60) }
        NumberAnimation { target: root; property: "introDynamics"; from: 0; to: 1.0; duration: Motion.scaled(560); easing.type: Easing.OutQuart }
    }

    ColumnLayout {
        id: bodyCol
        anchors.fill: parent
        anchors.margins: 20
        spacing: 12

        RowLayout {
            Layout.fillWidth: true
            ColumnLayout {
                Layout.fillWidth: true; spacing: 2
                LabelText { Layout.fillWidth: true; text: qsTr("Equalizer"); font.family: Theme.headingFamily; font.pixelSize: Theme.panelTitleSize; font.weight: Theme.headingWeight }
                LabelText {
                    Layout.fillWidth: true
                    visible: root.pageIndex === 0
                    text: root.eqData && root.eqData.preset ? root.eqData.preset : "Flat"
                    color: Theme.muted; font.pixelSize: 12; font.weight: Font.Medium
                }
            }
            IconButton { glyph: "×"; tooltip: qsTr("Close equalizer"); onClicked: ShellState.closePanels() }
        }

        // Toolbar (MusicBottomHeader port): tabs, test, dynamic and apply.
        RowLayout {
            Layout.fillWidth: true
            spacing: 10
            opacity: root.introHeader
            transform: root.headerShift

            SegmentSwitch {
                options: [qsTr("Equalizer"), qsTr("Audio")]
                currentIndex: root.pageIndex
                onActivated: index => {
                    if (index === root.pageIndex)
                        return;
                    // Switching views abandons staged band edits (upstream parity).
                    EqualizerState.revertPending();
                    root.pageIndex = index;
                }
            }
            Item { Layout.fillWidth: true }

            LiquidButton {
                visible: root.pageIndex === 1
                Layout.preferredHeight: 34
                text: EqualizerState.audioTestRunning ? qsTr("Stop") : qsTr("Test")
                selected: EqualizerState.audioTestRunning
                selectionColor: Theme.accent
                onClicked: EqualizerState.toggleTest()
            }

            // The Dynamic EQ control stays outside the view it dims, so it can
            // always be switched off (the old popup locked itself here).
            RowLayout {
                spacing: 6
                LabelText {
                    text: qsTr("Dynamic")
                    color: root.dynamicOn ? Theme.accent : Theme.muted
                    font.pixelSize: 13
                    font.weight: Font.Medium
                    Behavior on color { ColorMotion {} }
                }
                ExpressiveSwitch {
                    checked: root.dynamicOn
                    onToggled: {
                        const requested = checked;
                        checked = Qt.binding(() => root.dynamicOn);
                        EqualizerState.setFlag("dyneq", requested);
                    }
                }
            }

            LiquidButton {
                Layout.preferredHeight: 34
                readonly property bool dirty: root.eqData && (Math.abs(root.eqData.balance || 0) >= 0.005
                    || root.eqData.mono === true || root.eqData.swap === true
                    || String(root.eqData.dynamics || "off") !== "off")
                enabled: root.pageIndex === 0
                    ? (root.eqData && root.eqData.pending === true && !root.dynamicOn)
                    : dirty
                text: root.pageIndex === 0
                    ? (root.eqData && root.eqData.pending ? qsTr("Apply") : qsTr("Saved"))
                    : qsTr("Reset")
                selected: root.pageIndex === 0 && root.eqData && root.eqData.pending === true
                selectionColor: Theme.accent
                onClicked: root.pageIndex === 0 ? EqualizerState.commit() : EqualizerState.resetAudio()
            }
        }

        LabelText {
            Layout.fillWidth: true
            visible: EqualizerState.loadStatus.length > 0
            text: EqualizerState.loadStatus
            color: Theme.muted
            wrapMode: Text.Wrap
        }

        // Sliding pages (MusicEqView/MusicAudioView crossfade port).
        Item {
            id: pager
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.preferredHeight: Math.max(eqColumn.implicitHeight, audioColumn.implicitHeight) + 8
            clip: true

            Item {
                id: eqView
                y: 0
                width: pager.width
                height: pager.height
                x: root.pageIndex === 0 ? 0 : -pager.width - 24
                opacity: root.pageIndex === 0 ? 1.0 : 0.0
                visible: opacity > 0.0
                Behavior on x { enabled: Theme.animations; NumberAnimation { duration: Motion.scaled(400); easing.type: Easing.OutQuart } }
                Behavior on opacity { enabled: Theme.animations; NumberAnimation { duration: Motion.scaled(250); easing.type: Easing.OutCubic } }

                Flickable {
                    id: eqScroll
                    anchors.fill: parent
                    contentWidth: width
                    contentHeight: eqColumn.implicitHeight + 8
                    clip: true
                    boundsBehavior: Flickable.StopAtBounds
                    interactive: !root.dynamicOn && contentHeight > height
                    ScrollBar.vertical: ScrollBar { id: eqScrollBar; policy: eqScroll.contentHeight > eqScroll.height ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff }

                    ColumnLayout {
                        id: eqColumn
                        width: Math.max(0, eqScroll.width - (eqScrollBar.visible ? 12 : 0))
                        spacing: 14
                        enabled: !root.dynamicOn
                        opacity: 1.0 - 0.7 * root.dynamicDim

                        EqualizerBands {
                            id: bands
                            Layout.fillWidth: true
                            presented: root.presented
                            eqData: root.eqData
                            intro: root.introSliders
                            onBandMoved: (band, value) => EqualizerState.setBand(band, value)
                        }

                        EqualizerPresets {
                            id: presets
                            Layout.fillWidth: true
                            eqData: root.eqData
                            opacity: root.introPresets
                            transform: root.presetsShift
                            onPresetSelected: name => EqualizerState.applyPreset(name)
                        }
                    }
                }

                // Dynamic EQ veil: input-blocked, with the upstream message.
                Item {
                    anchors.fill: parent
                    z: 10
                    opacity: root.dynamicDim
                    visible: opacity > 0.01

                    MouseArea {
                        anchors.fill: parent
                        hoverEnabled: true
                        acceptedButtons: Qt.AllButtons
                        onWheel: wheel => wheel.accepted = true
                    }
                    LabelText {
                        anchors.centerIn: parent
                        width: parent.width
                        horizontalAlignment: Text.AlignHCenter
                        wrapMode: Text.WordWrap
                        text: qsTr("Adapting to your sound")
                        font.pixelSize: 18
                        font.bold: true
                    }
                }
            }

            Item {
                id: audioView
                y: 0
                width: pager.width
                height: pager.height
                x: root.pageIndex === 1 ? 0 : pager.width + 24
                opacity: root.pageIndex === 1 ? 1.0 : 0.0
                visible: opacity > 0.0
                Behavior on x { enabled: Theme.animations; NumberAnimation { duration: Motion.scaled(400); easing.type: Easing.OutQuart } }
                Behavior on opacity { enabled: Theme.animations; NumberAnimation { duration: Motion.scaled(250); easing.type: Easing.OutCubic } }

                Flickable {
                    id: audioScroll
                    anchors.fill: parent
                    contentWidth: width
                    contentHeight: audioColumn.implicitHeight + 8
                    clip: true
                    boundsBehavior: Flickable.StopAtBounds
                    interactive: contentHeight > height
                    ScrollBar.vertical: ScrollBar { id: audioScrollBar; policy: audioScroll.contentHeight > audioScroll.height ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff }

                    ColumnLayout {
                        id: audioColumn
                        width: Math.max(0, audioScroll.width - (audioScrollBar.visible ? 12 : 0))
                        spacing: 8

                        EqualizerAudioControls {
                            Layout.fillWidth: true
                            eqData: root.eqData
                            introBalance: root.introBalance
                            introFlags: root.introFlags
                            introDynamics: root.introDynamics
                        }
                    }
                }
            }
        }
    }
}
