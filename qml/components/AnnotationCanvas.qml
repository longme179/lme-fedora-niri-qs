// Role: AnnotationCanvas.qml (shared layer, fan-in 1).
// Shared component/helper; keep API stable for wide QML reuse.
import QtQuick

Item {
    id: root
    required property string source
    property string tool: "pen"
    property color ink: "#ff9580"
    property int lineWidth: 4
    property var strokes: []
    property var redoStack: []
    property var draft: null
    property string exportPath: ""
    property bool exporting: false
    property bool ready: baseImage.status === Image.Ready
    signal exported(string path)
    signal exportFailed()

    onSourceChanged: {
        strokes = []; redoStack = []; draft = null;
        committedCanvas.requestPaint();
        draftCanvas.requestPaint();
    }
    onStrokesChanged: committedCanvas.requestPaint()

    function point(x, y) { return {x: Math.max(0, Math.min(width, x)), y: Math.max(0, Math.min(height, y))}; }
    // shortcut: 200 strokes / 4000 points each, increase when long-form drawing is needed.
    function begin(x, y) { if (!ready || strokes.length >= 200) return; draft = {tool: tool, color: ink.toString(), width: lineWidth, points: [point(x, y)]}; draftCanvas.requestPaint(); }
    function move(x, y) {
        if (!draft) return;
        const p = point(x, y);
        if (draft.tool === "pen") { if (draft.points.length < 4000) draft.points.push(p); }
        else draft.points[1] = p;
        draftCanvas.requestPaint();
    }
    function finish() { if (!draft) return; const finished = draft; draft = null; draftCanvas.requestPaint(); strokes = strokes.concat([finished]); redoStack = []; }
    function cancel() { draft = null; draftCanvas.requestPaint(); }
    function undo() { if (strokes.length) { redoStack = redoStack.concat([strokes[strokes.length - 1]]); strokes = strokes.slice(0, -1); } }
    function redo() { if (redoStack.length) { strokes = strokes.concat([redoStack[redoStack.length - 1]]); redoStack = redoStack.slice(0, -1); } }
    // Export only after the committed canvas has painted so the grabbed composite
    // cannot lag behind the latest strokes; exporting blocks re-entry during the grab.
    function exportTo(path) { if (!ready || exportPath || exporting) return; exportPath = path; committedCanvas.requestPaint(); }
    function finishExport() {
        if (!exportPath || exporting) return;
        exporting = true;
        const path = exportPath; exportPath = "";
        root.grabToImage(result => { exporting = false; if (result && result.saveToFile(path)) exported(path); else exportFailed(); }, Qt.size(width, height));
    }
    function paintStroke(ctx, stroke) {
        const pts = stroke.points;
        const a = pts[0], b = pts[pts.length - 1];
        ctx.save(); ctx.globalAlpha = 1; ctx.lineWidth = stroke.width; ctx.lineCap = "round"; ctx.lineJoin = "round";
        ctx.strokeStyle = stroke.color; ctx.fillStyle = stroke.color;
        if (stroke.tool === "redact" || stroke.tool === "highlight") {
            ctx.fillStyle = stroke.tool === "redact" ? "#000000" : stroke.color;
            ctx.globalAlpha = stroke.tool === "redact" ? 1 : .30;
            ctx.fillRect(Math.floor(Math.min(a.x, b.x)), Math.floor(Math.min(a.y, b.y)), Math.ceil(Math.abs(b.x - a.x)), Math.ceil(Math.abs(b.y - a.y)));
        } else if (stroke.tool === "rectangle") {
            ctx.strokeRect(Math.min(a.x, b.x), Math.min(a.y, b.y), Math.abs(b.x - a.x), Math.abs(b.y - a.y));
        } else {
            ctx.beginPath(); ctx.moveTo(a.x, a.y);
            if (pts.length === 1) ctx.lineTo(a.x + .01, a.y);
            for (let i = 1; i < pts.length; i++) ctx.lineTo(pts[i].x, pts[i].y);
            ctx.stroke();
            if (stroke.tool === "arrow" && pts.length > 1) {
                const angle = Math.atan2(b.y - a.y, b.x - a.x), head = Math.max(12, stroke.width * 3);
                ctx.beginPath(); ctx.moveTo(b.x - head * Math.cos(angle - .5), b.y - head * Math.sin(angle - .5));
                ctx.lineTo(b.x, b.y); ctx.lineTo(b.x - head * Math.cos(angle + .5), b.y - head * Math.sin(angle + .5)); ctx.stroke();
            }
        }
        ctx.restore();
    }

    // Static screenshot texture stays on the GPU; never re-blitted per stroke move.
    Image {
        id: baseImage
        anchors.fill: parent
        source: root.source
        asynchronous: false
        cache: false
        fillMode: Image.Stretch
    }
    // Committed strokes repaint only on finish/undo/redo/source change.
    Canvas {
        id: committedCanvas
        anchors.fill: parent
        renderTarget: Canvas.Image
        renderStrategy: Canvas.Immediate
        onPainted: if (root.exportPath && !root.exporting) root.finishExport()
        onPaint: {
            const ctx = getContext("2d"); ctx.reset(); ctx.clearRect(0, 0, width, height);
            for (let i = 0; i < root.strokes.length; i++) root.paintStroke(ctx, root.strokes[i]);
        }
    }
    // Active draft stroke repaints cheaply in isolation during pointer drag.
    Canvas {
        id: draftCanvas
        anchors.fill: parent
        visible: root.draft !== null
        renderTarget: Canvas.Image
        renderStrategy: Canvas.Immediate
        onPaint: {
            const ctx = getContext("2d"); ctx.reset(); ctx.clearRect(0, 0, width, height);
            if (root.draft) root.paintStroke(ctx, root.draft);
        }
    }
}
