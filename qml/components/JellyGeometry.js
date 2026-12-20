// SPDX-License-Identifier: AGPL-3.0-or-later
.pragma library

// Generates jelly/popup mesh vertex data consumed by popup-jelly shaders and QML popup motion.
// REL: qml/components/shaders/popup-jelly.vert – mesh layout (16x16) and vertex semantics must match.
// GOTCHA: Changing vertex order/fields breaks shader deformation; update both sides together.
function vertex(x, y, strain, horizontal, bounded) {
    const along = horizontal ? x : y, across = horizontal ? y : x;
    const stretch = 1 + .7 * Math.abs(strain);
    const bent = along * stretch + strain * .12 * (1 - 4 * across * across);
    const tapered = across / stretch * (1 + 1.3 * strain * along);
    const fit = bounded ? 1 + .94 * Math.abs(strain) : 1;
    return horizontal ? {x: bent / fit, y: tapered / fit} : {x: tapered / fit, y: bent / fit};
}

function warp(p, width, height, strain, horizontal, bounded) {
    const out = [0, 0];
    warpPoint(p.x, p.y, width, height, strain, horizontal, bounded, out, 0);
    return {x: out[0], y: out[1]};
}

function warpPoint(px, py, width, height, strain, horizontal, bounded, out, offset) {
    const gx = Math.max(0, Math.min(16, px / width * 16));
    const gy = Math.max(0, Math.min(16, py / height * 16));
    const ix = Math.min(15, Math.floor(gx)), iy = Math.min(15, Math.floor(gy));
    const x = gx - ix, y = gy - iy;
    const stretch = 1 + .7 * Math.abs(strain);
    const invStretch = 1 / stretch;
    const fit = bounded ? 1 + .94 * Math.abs(strain) : 1;
    const u0 = ix / 16 - .5, u1 = (ix + 1) / 16 - .5;
    const v0 = iy / 16 - .5, v1 = (iy + 1) / 16 - .5;

    let al, ac, bnt, tap;
    al = horizontal ? u0 : v0; ac = horizontal ? v0 : u0;
    bnt = (al * stretch + strain * .12 * (1 - 4 * ac * ac)) / fit;
    tap = (ac * invStretch * (1 + 1.3 * strain * al)) / fit;
    const ax = horizontal ? bnt : tap, ay = horizontal ? tap : bnt;

    al = horizontal ? u1 : v0; ac = horizontal ? v0 : u1;
    bnt = (al * stretch + strain * .12 * (1 - 4 * ac * ac)) / fit;
    tap = (ac * invStretch * (1 + 1.3 * strain * al)) / fit;
    const bx = horizontal ? bnt : tap, by = horizontal ? tap : bnt;

    al = horizontal ? u0 : v1; ac = horizontal ? v1 : u0;
    bnt = (al * stretch + strain * .12 * (1 - 4 * ac * ac)) / fit;
    tap = (ac * invStretch * (1 + 1.3 * strain * al)) / fit;
    const cx = horizontal ? bnt : tap, cy = horizontal ? tap : bnt;

    al = horizontal ? u1 : v1; ac = horizontal ? v1 : u1;
    bnt = (al * stretch + strain * .12 * (1 - 4 * ac * ac)) / fit;
    tap = (ac * invStretch * (1 + 1.3 * strain * al)) / fit;
    const dx = horizontal ? bnt : tap, dy = horizontal ? tap : bnt;

    // QQuickGridMesh uses the a-d diagonal of each cell.
    let qx, qy;
    if (x >= y) {
        qx = ax + x * (bx - ax) + y * (dx - bx);
        qy = ay + x * (by - ay) + y * (dy - by);
    } else {
        qx = ax + y * (cx - ax) + x * (dx - cx);
        qy = ay + y * (cy - ay) + x * (dy - cy);
    }
    out[offset] = (qx + .5) * width;
    out[offset + 1] = (qy + .5) * height;
}

function outlineFlat(width, height, radii) {
    const out = new Float64Array(192);
    const limit = Math.min(width, height) / 2;
    const cxSign = [1, 1, 0, 0], cySign = [0, 1, 1, 0];
    const startAngles = [-Math.PI / 2, 0, Math.PI / 2, Math.PI];
    let n = 0;
    for (let i = 0; i < 4; ++i) {
        const r = Math.max(0, Math.min(limit, radii[i]));
        const cx = cxSign[i] ? width - r : r, cy = cySign[i] ? height - r : r;
        const a0 = startAngles[i];
        const firstX = cx + r * Math.cos(a0), firstY = cy + r * Math.sin(a0);
        if (n > 0) {
            const sx = out[n - 2], sy = out[n - 1];
            for (let s = 1; s < 16; ++s) {
                out[n++] = sx + (firstX - sx) * s / 16;
                out[n++] = sy + (firstY - sy) * s / 16;
            }
        }
        out[n++] = firstX; out[n++] = firstY;
        for (let k = 1; k <= 8; ++k) {
            const angle = a0 + k / 8 * Math.PI / 2;
            out[n++] = cx + r * Math.cos(angle);
            out[n++] = cy + r * Math.sin(angle);
        }
    }
    const sx = out[n - 2], sy = out[n - 1], ex = out[0], ey = out[1];
    for (let s = 1; s < 16; ++s) {
        out[n++] = sx + (ex - sx) * s / 16;
        out[n++] = sy + (ey - sy) * s / 16;
    }
    return out;
}

function warpContourFlat(flatContour, matrices, deformations, finalMap, scratch) {
    const count = flatContour ? (flatContour.length >> 1) : 0;
    if (!count) return 0;
    const wCount = deformations.length;
    const tmp = [0, 0];
    for (let k = 0; k < count; ++k) {
        let px = flatContour[k * 2], py = flatContour[k * 2 + 1];
        for (let i = 0; i < wCount; ++i) {
            const m = matrices[i], d = deformations[i];
            const mx = m[0] + px * m[2] + py * m[4];
            const my = m[1] + px * m[3] + py * m[5];
            warpPoint(mx, my, d[3], d[4], d[0], d[1], d[2], tmp, 0);
            px = tmp[0]; py = tmp[1];
        }
        scratch[k * 2] = finalMap[0] + px * finalMap[2] + py * finalMap[4];
        scratch[k * 2 + 1] = finalMap[1] + px * finalMap[3] + py * finalMap[5];
    }
    return count;
}

function maskKey(matrices, deformations, finalMap, width, height) {
    let key = Math.round(width) + "x" + Math.round(height)
        + "|" + Math.round(finalMap[0] * 2) + "," + Math.round(finalMap[1] * 2)
        + "," + Math.round(finalMap[2] * 1000) + "," + Math.round(finalMap[3] * 1000)
        + "," + Math.round(finalMap[4] * 1000) + "," + Math.round(finalMap[5] * 1000);
    for (let i = 0; i < deformations.length; ++i) {
        const m = matrices[i], d = deformations[i];
        key += "|" + Math.round(d[0] * 500) + ":" + (d[1] ? 1 : 0) + (d[2] ? 1 : 0)
            + ":" + Math.round(d[3]) + "x" + Math.round(d[4])
            + ":" + Math.round(m[0] * 2) + "," + Math.round(m[1] * 2)
            + "," + Math.round(m[2] * 1000) + "," + Math.round(m[5] * 1000);
    }
    return key;
}

function outline(width, height, radii) {
    const points = [], limit = Math.min(width, height) / 2;
    const corners = [[width, 0, -Math.PI / 2], [width, height, 0], [0, height, Math.PI / 2], [0, 0, Math.PI]];
    for (let i = 0; i < 4; ++i) {
        const r = Math.max(0, Math.min(limit, radii[i]));
        const cx = corners[i][0] ? width - r : r, cy = corners[i][1] ? height - r : r;
        const arc = [];
        for (let k = 0; k <= 8; ++k) {
            const angle = corners[i][2] + k / 8 * Math.PI / 2;
            arc.push({x: cx + r * Math.cos(angle), y: cy + r * Math.sin(angle)});
        }
        if (points.length) line(points, arc[0]);
        points.push(...arc);
    }
    line(points, points[0]);
    return points;
}

function line(points, end) {
    const start = points[points.length - 1];
    // Sample straight edges to match the 16x16 deformation mesh.
    for (let i = 1; i < 16; ++i) points.push({x: start.x + (end.x - start.x) * i / 16, y: start.y + (end.y - start.y) * i / 16});
}

function scanlinesFlat(flat, count) {
    const edges = [];
    for (let i = 0, j = count - 1; i < count; j = i++) {
        let ax = flat[j * 2], ay = flat[j * 2 + 1], bx = flat[i * 2], by = flat[i * 2 + 1];
        if (ay === by) continue;
        if (ay > by) { const tx = ax, ty = ay; ax = bx; ay = by; bx = tx; by = ty; }
        edges.push({x: ax, top: ay, bottom: by, slope: (bx - ax) / (by - ay)});
    }
    edges.sort((a, b) => a.top - b.top);
    let cursor = 0, active = [];
    // Scan in increasing y: only the edges crossing this row need evaluation.
    return function(y, hits) {
        hits.length = 0;
        while (cursor < edges.length && edges[cursor].top <= y) active.push(edges[cursor++]);
        let activeCount = 0;
        for (let i = 0; i < active.length; ++i) {
            const edge = active[i];
            if (edge.bottom <= y) continue;
            active[activeCount++] = edge;
            hits.push(edge.x + (y - edge.top) * edge.slope);
        }
        active.length = activeCount;
        if (hits.length === 2) {
            if (hits[0] > hits[1]) { const t = hits[0]; hits[0] = hits[1]; hits[1] = t; }
        } else hits.sort((a, b) => a - b);
    };
}

function stripsFlat(flat, count, width, height) {
    if (!count) return [];
    let minY = flat[1], maxY = flat[1];
    for (let i = 1; i < count; ++i) {
        const py = flat[i * 2 + 1];
        if (py < minY) minY = py;
        if (py > maxY) maxY = py;
    }
    const result = [], top = Math.max(0, Math.ceil(minY));
    const bottom = Math.min(height, Math.floor(maxY));
    const spans = scanlinesFlat(flat, count);
    const topHits = [], middleHits = [], bottomHits = [];
    let previous = [];
    // Hybrid scanlines: 2px precision across the curved top/bottom 36px caps to avoid
    // corner stair-stepping, 6px across the gentle middle to keep Region count low.
    for (let y = top; y < bottom; ) {
        const cap = (y - top < 36) || (bottom - y <= 36);
        const step = cap ? 2 : 6;
        const h = Math.min(step, bottom - y);
        spans(y + .001, topHits);
        spans(y + h / 2, middleHits);
        spans(y + h - .001, bottomHits);
        const current = [];
        let a = 0, b = 0, c = 0;
        while (a + 1 < topHits.length && b + 1 < middleHits.length && c + 1 < bottomHits.length) {
            const end = Math.min(topHits[a + 1], middleHits[b + 1], bottomHits[c + 1]);
            const left = Math.max(0, Math.ceil(Math.max(topHits[a], middleHits[b], bottomHits[c]) + .5));
            const right = Math.min(width, Math.floor(end - .5));
            if (topHits[a + 1] <= end) a += 2;
            if (middleHits[b + 1] <= end) b += 2;
            if (bottomHits[c + 1] <= end) c += 2;
            if (right <= left) continue;
            let match = null;
            for (const band of previous) {
                if (band.x === left && band.width === right - left && band.y + band.height === y) { match = band; break; }
            }
            if (match) { match.height += h; current.push(match); }
            else { const band = {x: left, y: y, width: right - left, height: h}; result.push(band); current.push(band); }
        }
        previous = current;
        y += h;
    }
    return result;
}

function strips(points, width, height) {
    if (!points.length) return [];
    const flat = new Float64Array(points.length * 2);
    for (let i = 0; i < points.length; ++i) {
        flat[i * 2] = points[i].x;
        flat[i * 2 + 1] = points[i].y;
    }
    return stripsFlat(flat, points.length, width, height);
}
