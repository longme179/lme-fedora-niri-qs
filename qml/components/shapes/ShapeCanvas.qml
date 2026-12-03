// SPDX-License-Identifier: GPL-3.0-only
// Copyright (C) 2025-2026 snowarch; inherited shape work by end-4.
// Modified for LME: theme, null guards, hidden/resize painting. See third_party/iNiR-NOTICE.
import QtQuick
import "../../theme"
import ".."
import "Polygons.js" as Polygons
import "shapes/cubic.js" as Cubic

Canvas {
    id: root
    property color color: Theme.accent
    // Outline pass. A filled plate cannot express "focused" on a surface whose
    // own fill is transparent — it just becomes a solid blob. Stroke lets the
    // same silhouette be drawn as a ring instead.
    property color strokeColor: "transparent"
    property real strokeWidth: 0
    property var roundedPolygon: null
    property bool polygonIsNormalized: true
    // Aspect-aware polygons can keep their own bounds and fit them to the
    // canvas. When their source aspect matches this canvas, scaling is uniform.
    property bool fitToCanvas: false

    // Internals: size
    property var bounds: roundedPolygon ? roundedPolygon.calculateBounds() : [0,0,1,1]
    implicitWidth: bounds[2] - bounds[0]
    implicitHeight: bounds[3] - bounds[1]

    // Internals: anim
    property var prevRoundedPolygon: null
    property double progress: 1
    property var morph: null
    readonly property var workCubic: new Cubic.MutableCubic([0, 0, 0, 0, 0, 0, 0, 0])
    readonly property var workBounds: [0, 0, 0, 0]
    // Material 3 Expressive fast spatial: the 1.67 overshoot is the whole point —
    // the shape springs past its target and settles. Honour reduced motion here
    // so every consumer inherits it instead of overriding the animation (and
    // losing the overshoot) just to get a duration gate.
    property Animation animation: MotionAnimation { large: true; duration: Theme.animationDuration * 2 }
    onRoundedPolygonChanged: {
        if (!root.roundedPolygon) { root.morph = null; requestPaint(); return; }
        const startPoly = root.prevRoundedPolygon ?? root.roundedPolygon;
        root.morph = Polygons.morphFor(startPoly, root.roundedPolygon);
        morphBehavior.enabled = false;
        root.progress = 0;
        morphBehavior.enabled = true;
        root.progress = 1;
        root.prevRoundedPolygon = root.roundedPolygon;
    }

    Behavior on progress {
        id: morphBehavior
        animation: root.animation
    }

    // A Canvas repaints its fill instantly, so a cookie face jumped between
    // hover/selected colours while every rectangular surface in the shell eased
    // into them. Match the shell.
    Behavior on color {
        enabled: Theme.animations
        animation: ColorMotion {}
    }

    onWidthChanged: requestPaint()
    onHeightChanged: requestPaint()
    onVisibleChanged: if (!visible) progress = 1
    onProgressChanged: requestPaint()
    onColorChanged: requestPaint()
    onStrokeColorChanged: requestPaint()
    onStrokeWidthChanged: requestPaint()
    onPaint: {
        var ctx = getContext("2d");
        ctx.fillStyle = root.color;
        ctx.clearRect(0, 0, width, height);
        if (!root.morph || !root.morph.morphMatch || root.morph.morphMatch.length === 0) return;

        ctx.save();
        let scaleX = 1;
        let scaleY = 1;
        const inset = root.strokeWidth / 2 + 1;
        const mutable = root.workCubic;
        if (root.fitToCanvas) {
            let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
            const cb = root.workBounds;
            root.morph.forEachCubic(root.progress, mutable, function (cubic) {
                cubic.calculateBounds(cb, true);
                if (cb[0] < minX) minX = cb[0];
                if (cb[1] < minY) minY = cb[1];
                if (cb[2] > maxX) maxX = cb[2];
                if (cb[3] > maxY) maxY = cb[3];
            });
            const boundsWidth = Math.max(0.0001, maxX - minX);
            const boundsHeight = Math.max(0.0001, maxY - minY);
            scaleX = Math.max(0.0001, root.width - inset * 2) / boundsWidth;
            scaleY = Math.max(0.0001, root.height - inset * 2) / boundsHeight;
            ctx.translate(inset, inset);
            ctx.scale(scaleX, scaleY);
            ctx.translate(-minX, -minY);
        } else {
            const size = Math.max(0.0001, Math.min(root.width, root.height) - inset * 2);
            const offsetX = root.width / 2 - size / 2;
            const offsetY = root.height / 2 - size / 2;
            ctx.translate(offsetX, offsetY);
            if (root.polygonIsNormalized) {
                ctx.scale(size, size);
                scaleX = scaleY = size;
            }
        }

        ctx.beginPath();
        let first = true;
        let firstX = 0, firstY = 0;
        const total = root.morph.morphMatch.length;
        let idx = 0;
        root.morph.forEachCubic(root.progress, mutable, function (cubic) {
            if (first) {
                firstX = cubic.anchor0X;
                firstY = cubic.anchor0Y;
                ctx.moveTo(firstX, firstY);
                first = false;
            }
            const isLast = (++idx === total);
            ctx.bezierCurveTo(
                cubic.control0X, cubic.control0Y,
                cubic.control1X, cubic.control1Y,
                isLast ? firstX : cubic.anchor1X, isLast ? firstY : cubic.anchor1Y
            );
        });
        ctx.closePath();
        ctx.fill();
        if (root.strokeWidth > 0 && root.strokeColor.a > 0) {
            // The path is drawn in polygon space, so the transform would scale the
            // pen too. Divide it back out to keep the ring an even device width.
            ctx.strokeStyle = root.strokeColor;
            ctx.lineWidth = root.strokeWidth / Math.max(0.0001, (scaleX + scaleY) / 2);
            ctx.stroke();
        }
        ctx.restore();
    }
}
