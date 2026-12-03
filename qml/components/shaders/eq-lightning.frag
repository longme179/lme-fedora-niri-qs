#version 440
// Role: eq-lightning.frag (shared layer).
// Shader source consumed by QML ShaderEffect/material; .qsb is generated output (do not edit).

layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;

layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec2 itemSize;
    float time;
    float progress;
    float fade;
    float scale;
    vec4 accentColor;
    vec4 bands0;
    vec4 bands1;
    vec4 bands2;
};

float triWave(float x) {
    return abs(fract(x * 0.15915494) * 2.0 - 1.0) * 2.0 - 1.0;
}

float sdSegmentSq(vec2 p, vec2 a, vec2 b) {
    vec2 pa = p - a;
    vec2 ba = b - a;
    float h = clamp(dot(pa, ba) / max(dot(ba, ba), 1e-5), 0.0, 1.0);
    vec2 d = pa - ba * h;
    return dot(d, d);
}

void main() {
    if (progress <= 0.01 || fade >= 0.999) {
        fragColor = vec4(0.0);
        return;
    }

    vec2 p = qt_TexCoord0 * itemSize;
    float topMargin = bands2.z > 0.0 ? bands2.z : 10.0;
    float botMargin = bands2.w > 0.0 ? bands2.w : 30.0;
    float availH = max(itemSize.y - topMargin - botMargin, 1.0);
    float sc = scale > 0.0 ? scale : 1.0;
    float invFade = 1.0 - fade;
    float colStep = itemSize.x * 0.1;

    // Precompute all 10 band coordinates once per fragment.
    vec2 pts[10];
    pts[0] = vec2(0.5 * colStep, topMargin + (1.0 - clamp((bands0.x + 12.0) / 24.0, 0.0, 1.0)) * availH);
    pts[1] = vec2(1.5 * colStep, topMargin + (1.0 - clamp((bands0.y + 12.0) / 24.0, 0.0, 1.0)) * availH);
    pts[2] = vec2(2.5 * colStep, topMargin + (1.0 - clamp((bands0.z + 12.0) / 24.0, 0.0, 1.0)) * availH);
    pts[3] = vec2(3.5 * colStep, topMargin + (1.0 - clamp((bands0.w + 12.0) / 24.0, 0.0, 1.0)) * availH);
    pts[4] = vec2(4.5 * colStep, topMargin + (1.0 - clamp((bands1.x + 12.0) / 24.0, 0.0, 1.0)) * availH);
    pts[5] = vec2(5.5 * colStep, topMargin + (1.0 - clamp((bands1.y + 12.0) / 24.0, 0.0, 1.0)) * availH);
    pts[6] = vec2(6.5 * colStep, topMargin + (1.0 - clamp((bands1.z + 12.0) / 24.0, 0.0, 1.0)) * availH);
    pts[7] = vec2(7.5 * colStep, topMargin + (1.0 - clamp((bands1.w + 12.0) / 24.0, 0.0, 1.0)) * availH);
    pts[8] = vec2(8.5 * colStep, topMargin + (1.0 - clamp((bands2.x + 12.0) / 24.0, 0.0, 1.0)) * availH);
    pts[9] = vec2(9.5 * colStep, topMargin + (1.0 - clamp((bands2.y + 12.0) / 24.0, 0.0, 1.0)) * availH);

    // Two-pass lightning (outer arc + bright core) with 4 sub-segments and triangle-wave jitter.
    float minDistSqOuter = 1e12;
    float minDistSqCore = 1e12;
    float padX = 36.0 * sc;
    float padY = 36.0 * sc;

    for (int i = 0; i < 9; ++i) {
        if (float(i) > progress) break;
        float fraction = clamp(progress - float(i), 0.0, 1.0);
        if (fraction <= 0.0) break;

        vec2 p1 = pts[i];
        vec2 p2 = pts[i + 1];
        if (p.x < min(p1.x, p2.x) - padX || p.x > max(p1.x, p2.x) + padX) continue;
        if (p.y < min(p1.y, p2.y) - padY || p.y > max(p1.y, p2.y) + padY) continue;

        vec2 prevOuter = p1;
        vec2 prevCore = p1;
        for (int j = 1; j <= 4; ++j) {
            float t = min(float(j) * 0.25, fraction);
            vec2 c = mix(p1, p2, t);
            float env = 4.0 * t * (1.0 - t); // cheap parabolic envelope matching sin(t*PI)
            float fi = float(i);
            float fj = float(j);

            float wx = triWave(time * 3.0 + fi + fj) * 8.0 * sc * env;
            float wy = triWave(time * 2.5 + fi - fj + 1.57) * 11.0 * sc * env;
            float nx = triWave(time * 10.0 + fi + fj) * 9.0 * sc * env * invFade;
            float ny = triWave(time * 8.0 - fi + fj + 1.57) * 11.0 * sc * env * invFade;

            vec2 currOuter = c + vec2(wx + nx, wy + ny);
            vec2 currCore = c + vec2(nx * 0.35, ny * 0.35);

            minDistSqOuter = min(minDistSqOuter, sdSegmentSq(p, prevOuter, currOuter));
            minDistSqCore = min(minDistSqCore, sdSegmentSq(p, prevCore, currCore));

            prevOuter = currOuter;
            prevCore = currCore;
            if (t >= fraction) break;
        }
    }

    float dOuter = sqrt(minDistSqOuter);
    float dCore = sqrt(minDistSqCore);

    // Composite glow, mid-arc, and hot white core from the two distance fields.
    vec4 accum = vec4(0.0);
    float a0 = clamp(8.5 * sc + 1.0 - dOuter, 0.0, 1.0) * 0.35;
    accum = vec4(accentColor.rgb * a0, a0);

    float a1 = clamp(4.0 * sc + 1.0 - dOuter, 0.0, 1.0) * 0.65;
    vec3 c1 = mix(accentColor.rgb, vec3(1.0), 0.35);
    accum = vec4(c1 * a1, a1) + accum * (1.0 - a1);

    float a2 = clamp(1.4 * sc + 1.0 - dCore, 0.0, 1.0);
    accum = vec4(vec3(a2), a2) + accum * (1.0 - a2);

    fragColor = accum * invFade * qt_Opacity;
}
