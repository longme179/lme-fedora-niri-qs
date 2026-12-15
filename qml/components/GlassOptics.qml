// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 Illia Miroshnichenko
// Adapted for LME simple glass; source and changes: third_party/Serpantinum-NOTICE.
import QtQuick
import "../theme"

ShaderEffect {
    id: root

    property real topLeftRadius: 0
    property real topRightRadius: 0
    property real bottomLeftRadius: 0
    property real bottomRightRadius: 0
    property color tintColor: Theme.panel
    property real tintAmount: 0.175
    property real bezel: Math.max(5, Math.min(26, Math.min(width, height) * 0.36))
    property real rim: 0.45
    property real glassPad: 0
    property real shadowAmt: 0
    property real nest: 0
    property real panelOpacity: 0.65
    property real grain: 0.004

    property vector2d itemSize: Qt.vector2d(width, height)
    property vector4d radii: Qt.vector4d(topLeftRadius, topRightRadius, bottomRightRadius, bottomLeftRadius)

    fragmentShader: Qt.resolvedUrl("shaders/liquid-glass.frag.qsb")
}
