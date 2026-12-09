// SPDX-License-Identifier: AGPL-3.0-or-later
// Role: FontShowcase.qml (shared layer) — live multi-role typography specimen for Settings -> Elements & fonts.
pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import "../theme"

Rectangle {
    id: root
    implicitHeight: layout.implicitHeight + 24
    radius: 18
    color: Theme.surfaceContainer
    border.width: 1
    border.color: Theme.outlineVariant

    ColumnLayout {
        id: layout
        anchors.fill: parent
        anchors.margins: 12
        spacing: 10

        // 1. Mini Top Bar specimen
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: Math.max(32, barRow.implicitHeight + 10)
            radius: Math.min(height / 2, 16)
            color: Theme.barFill
            border.width: 1
            border.color: Theme.barBorder
            RowLayout {
                id: barRow
                anchors.fill: parent
                anchors.leftMargin: 12
                anchors.rightMargin: 12
                spacing: 10
                LabelText {
                    text: "1  2  3"
                    font.family: Theme.barFamily
                    font.pixelSize: Theme.barFontSize
                    font.weight: Theme.barFontWeight
                    color: Theme.barText
                }
                LabelText {
                    text: "Bar · LME Shell"
                    Layout.fillWidth: true
                    elide: Text.ElideRight
                    font.family: Theme.barFamily
                    font.pixelSize: Theme.barFontSize
                    font.weight: Theme.barFontWeight
                    color: Theme.barText
                }
                LabelText {
                    text: "76% · 23:30"
                    font.family: Theme.barFamily
                    font.pixelSize: Theme.barFontSize
                    font.weight: Theme.barFontWeight
                    font.features: ({ "tnum": 1 })
                    color: Theme.barMuted
                }
            }
        }

        // 2. Heading + Body + Caption + Mono + Controls grid
        GridLayout {
            Layout.fillWidth: true
            columns: root.width >= 520 ? 2 : 1
            columnSpacing: 12
            rowSpacing: 10

            Rectangle {
                Layout.fillWidth: true
                implicitHeight: typeCol.implicitHeight + 20
                radius: 14
                color: Theme.surfaceContainerHigh
                ColumnLayout {
                    id: typeCol
                    anchors.fill: parent
                    anchors.margins: 10
                    spacing: 4
                    LabelText {
                        text: "Heading · Control center"
                        font.family: Theme.headingFamily
                        font.pixelSize: Theme.cardTitleSize
                        font.weight: Theme.headingWeight
                        Layout.fillWidth: true
                        elide: Text.ElideRight
                    }
                    LabelText {
                        text: "Body · Your desktop, within reach. Tiếng Việt có dấu."
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.bodySize
                        Layout.fillWidth: true
                        wrapMode: Text.Wrap
                    }
                    LabelText {
                        text: "Caption · Uncustomized roles inherit from Body."
                        color: Theme.muted
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.labelSize
                        Layout.fillWidth: true
                        wrapMode: Text.Wrap
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Layout.topMargin: 4
                        spacing: 8
                        LiquidButton { text: "Button" }
                        Rectangle {
                            Layout.fillWidth: true
                            implicitHeight: 32
                            radius: 10
                            color: Theme.surface
                            border.width: 1
                            border.color: Theme.outlineVariant
                            LabelText {
                                anchors.centerIn: parent
                                width: parent.width - 14
                                elide: Text.ElideRight
                                text: "25:00 · 50% · #9580ff"
                                font.family: Theme.monoFamily
                                font.pixelSize: Theme.labelSize
                                font.features: ({ "tnum": 1 })
                                color: Theme.cyan
                            }
                        }
                    }
                }
            }

            // 3. Mini Notification card specimen
            Rectangle {
                Layout.fillWidth: true
                Layout.fillHeight: true
                implicitHeight: notifCol.implicitHeight + 20
                radius: 14
                color: Theme.notificationFill
                border.width: 1
                border.color: Theme.notificationBorder
                ColumnLayout {
                    id: notifCol
                    anchors.fill: parent
                    anchors.margins: 10
                    spacing: 4
                    RowLayout {
                        Layout.fillWidth: true
                        LabelText {
                            text: "Notifications"
                            color: Theme.notificationAccent
                            font.pixelSize: Theme.notificationBodySize
                            font.weight: Font.Medium
                            Layout.fillWidth: true
                        }
                        LabelText {
                            text: "23:30"
                            color: Theme.notificationBody
                            font.family: Theme.monoFamily
                            font.pixelSize: Math.max(10, Theme.notificationBodySize - 2)
                        }
                    }
                    LabelText {
                        text: "Notification title"
                        color: Theme.notificationTitle
                        font.family: Theme.headingFamily
                        font.pixelSize: Theme.notificationTitleSize
                        font.weight: Font.Bold
                        Layout.fillWidth: true
                        elide: Text.ElideRight
                    }
                    LabelText {
                        text: "Notification body text updates live with your typography choices."
                        color: Theme.notificationBody
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.notificationBodySize
                        Layout.fillWidth: true
                        wrapMode: Text.Wrap
                    }
                }
            }
        }
    }
}
