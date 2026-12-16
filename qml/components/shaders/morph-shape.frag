#version 440
// SPDX-License-Identifier: AGPL-3.0-or-later
// Compact GPU 2D SDF morphing shader for circle (0), rounded square (1), and 6-petal flower (2).
// Replaces CPU Canvas ShapeCanvas/rounded-polygon JS rasterization with zero main-thread repaints.
// REL: qml/components/MorphShape.qml – std140 UBO uniforms must match ShaderEffect properties.

layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;

layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec2 itemSize;
    vec4 fillColor;
    vec4 strokeColor;
    float strokeWidth;
    float fromShape;
    float toShape;
    float morphT;
};

float sdCircle(vec2 p, float r) {
    return length(p) - r;
}

float sdSquare(vec2 p, float r) {
    float cr = r * 0.34;
    vec2 q = abs(p) - vec2(r * 0.88 - cr);
    return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - cr;
}

float sdFlower(vec2 p, float r) {
    float len = length(p);
    float ang = len < 1e-5 ? 0.0 : atan(p.y, p.x);
    float petal = r * (0.84 + 0.14 * cos(6.0 * ang));
    return (len - petal) * 0.78;
}

float evalShape(vec2 p, float r, float id) {
    if (id < 0.5) return sdCircle(p, r);
    if (id < 1.5) return sdSquare(p, r);
    return sdFlower(p, r);
}

void main() {
    vec2 p = (qt_TexCoord0 - 0.5) * itemSize;
    float sw = max(strokeWidth, 0.0);
    float r = max(1.0, min(itemSize.x, itemSize.y) * 0.5 - sw * 0.5 - 1.0);

    float d0 = evalShape(p, r, fromShape);
    float dist = morphT <= 0.001 || abs(fromShape - toShape) < 0.01
        ? d0
        : mix(d0, evalShape(p, r, toShape), clamp(morphT, 0.0, 1.0));

    float fillCov = 1.0 - smoothstep(-0.75, 0.75, dist);
    vec4 outCol = vec4(fillColor.rgb * fillColor.a, fillColor.a) * fillCov;

    if (sw > 0.01 && strokeColor.a > 0.001) {
        float halfSw = sw * 0.5;
        float strokeCov = 1.0 - smoothstep(halfSw - 0.75, halfSw + 0.75, abs(dist));
        vec4 sPremul = vec4(strokeColor.rgb * strokeColor.a, strokeColor.a) * strokeCov;
        outCol = sPremul + outCol * (1.0 - sPremul.a);
    }

    fragColor = outCol * qt_Opacity;
}
