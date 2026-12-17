#version 440
// SPDX-License-Identifier: AGPL-3.0-or-later
// 2D SDF liquid blending with circular smooth-min fillets and LME Liquid Glass optics.
// Circular smin fillet math adapted from caelestia-dots/shell
// (plugin/src/Caelestia/Blobs/shaders/blob.frag, GPL-3.0; third_party/Caelestia-LICENSE).
// Liquid Glass rim/bezel/tint/grain shading matches qml/components/shaders/liquid-glass.frag
// (third_party/Serpantinum-NOTICE).
// REL: qml/components/LiquidBlobSurface.qml – std140 UBO uniforms must match ShaderEffect properties.

layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;

layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec2 itemSize;
    float smoothFactor;
    float rectCount;
    vec4 tintColor;
    float tintAmount;
    float panelOpacity;
    float bezel;
    float rim;
    float shadowAmt;
    float nest;
    float grain;
    float solidMode;
    vec4 borderColor;
    float borderWidth;
    vec4 rect0;
    vec4 radii0;
    vec4 rect1;
    vec4 radii1;
    vec4 rect2;
    vec4 radii2;
    vec4 rect3;
    vec4 radii3;
    vec4 rect4;
    vec4 radii4;
    vec4 rect5;
    vec4 radii5;
};

// Pre-normalized normalize(vec2(-0.55, -0.83)), matching liquid-glass.frag
const vec2 lightDir = vec2(-0.5523364, -0.8336213);

float sdRoundBox(vec2 p, vec2 b, vec4 r) {
    // r = (topLeft, topRight, bottomRight, bottomLeft)
    float rad = p.x > 0.0 ? (p.y > 0.0 ? r.z : r.y) : (p.y > 0.0 ? r.w : r.x);
    rad = min(max(rad, 0.0), min(b.x, b.y));
    vec2 q = abs(p) - b + rad;
    return min(max(q.x, q.y), 0.0) + length(max(q, 0.0)) - rad;
}

float smin(float a, float b, float k) {
    // Circular smooth min: true circular-arc tangent fillet of radius k where both a < k and b < k.
    if (k <= 0.001) return min(a, b);
    return max(k, min(a, b)) - length(max(vec2(k) - vec2(a, b), vec2(0.0)));
}

float mergeRect(float acc, vec2 p, vec4 rect, vec4 radii, float k) {
    if (rect.z <= 0.5 || rect.w <= 0.5) return acc;
    float dn = sdRoundBox(p - rect.xy, rect.zw, radii);
    return acc > 1e5 ? dn : smin(acc, dn, k);
}

float mergedSdf(vec2 p) {
    float k = max(smoothFactor, 0.0);
    float d = 1e6;
    if (rectCount > 0.5) d = mergeRect(d, p, rect0, radii0, k);
    if (rectCount > 1.5) d = mergeRect(d, p, rect1, radii1, k);
    if (rectCount > 2.5) d = mergeRect(d, p, rect2, radii2, k);
    if (rectCount > 3.5) d = mergeRect(d, p, rect3, radii3, k);
    if (rectCount > 4.5) d = mergeRect(d, p, rect4, radii4, k);
    if (rectCount > 5.5) d = mergeRect(d, p, rect5, radii5, k);
    return d;
}

float hash12(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

void main() {
    vec2 p = qt_TexCoord0 * itemSize;
    float dist = mergedSdf(p);
    if (dist > 1e5) {
        fragColor = vec4(0.0);
        return;
    }

    float coverage = clamp(0.5 - dist, 0.0, 1.0);
    float shadow = 0.0;
    if (shadowAmt > 0.001 && dist > -1.0) {
        float sd = mergedSdf(p - vec2(0.0, 3.0));
        shadow = 0.13 * shadowAmt * (1.0 - smoothstep(-2.0, 9.0, sd));
    }
    if (dist > 1.0) {
        fragColor = vec4(0.0, 0.0, 0.0, shadow) * qt_Opacity;
        return;
    }

    // Smoked/Material mode: clean SDF fill + Porter-Duff over perimeter stroke.
    if (solidMode >= 0.5) {
        float fillCov = clamp(panelOpacity * tintColor.a, 0.0, 1.0) * coverage;
        vec3 fillPremul = tintColor.rgb * fillCov;
        float bw = max(borderWidth, 0.0);
        float innerCov = bw > 0.01 ? clamp(0.5 - (dist + bw), 0.0, 1.0) : coverage;
        float ring = clamp(coverage - innerCov, 0.0, 1.0);
        float bA = clamp(borderColor.a, 0.0, 1.0) * ring;
        vec3 rgb = borderColor.rgb * bA + fillPremul * (1.0 - bA);
        float surfA = clamp(bA + fillCov * (1.0 - bA), 0.0, 1.0);
        float outA = clamp(surfA + shadow * (1.0 - coverage), 0.0, 1.0);
        fragColor = vec4(clamp(rgb, vec3(0.0), vec3(surfA)) * qt_Opacity, outA * qt_Opacity);
        return;
    }

    // Liquid Glass mode: compute rim highlight, meniscus, tint, and grain from mergedSdf.
    float t = max(-dist, 0.0);
    float bz = max(bezel, 1.0) * 1.45;
    float lightScalar = 0.0;
    if (rim > 0.0001 && t < max(bz * 3.0, 25.0)) {
        vec2 g = vec2(0.0, -1.0);
        if (t < bz + 2.0) {
            const vec2 e = vec2(0.75, 0.0);
            vec2 grad = vec2(
                mergedSdf(p + e.xy) - dist,
                mergedSdf(p + e.yx) - dist
            );
            if (length(grad) > 0.0001) g = normalize(grad);
        }
        float facing = dot(g, lightDir);
        float pf = max(facing, 0.0);
        float nf = max(-facing, 0.0);
        float spec = pow(pf, 1.6) + 0.55 * pow(nf, 2.2);
        float hair = exp(-t / 1.1);
        float wide = exp(-t / 5.0);
        float rimAtten = rim * (1.0 - 0.35 * nest);
        float edgeHi = (hair * (0.18 + 0.78 * spec) + wide * 0.10 * (0.30 + spec)) * rimAtten;
        float broad = exp(-t / (bz * 0.45)) * (pf * pf) * 0.2 * rimAtten;
        float mx = (t - bz * 0.5) / (bz * 0.2 + 1.0);
        float men = exp(-mx * mx) * 0.07 * (0.35 + spec) * rim;
        lightScalar = edgeHi + men + broad;
    }

    vec3 tcol = tintColor.rgb;
    float B = clamp(tintAmount * 0.85, 0.0, 0.15);
    float A = clamp(B + panelOpacity * (1.0 - 0.45 * nest) * 0.75, 0.0, 0.92);
    float surfA = clamp(A + lightScalar, 0.0, 1.0);
    vec3 premul = tcol * A + vec3(lightScalar);

    if (grain > 0.0) {
        float gn = hash12(gl_FragCoord.xy) + hash12(gl_FragCoord.xy * 1.7 + 17.0) - 1.0;
        premul += vec3(gn * grain * (1.0 - 0.7 * nest)) * A;
    }
    premul = clamp(premul, vec3(0.0), vec3(surfA));

    float a = coverage * qt_Opacity;
    float outA = surfA * coverage + shadow * (1.0 - coverage);
    fragColor = vec4(premul * a, clamp(outA, 0.0, 1.0) * qt_Opacity);
}
