#version 450
// p58: el escalado de pp_escala.frag con menos trabajo: Catmull-Rom de 5 lecturas (sin las 4
// esquinas, que pesan < 2 %) en vez de 9, y los colores en media precisión (mediump).
layout(set = 0, binding = 0) uniform sampler2D src;
layout(push_constant) uniform PC {
    vec4 a;   // xy = 1/tamaño de origen, zw = tamaño de origen
    vec4 b;   // x = suavizado, y = nitidez (0..1), z = destino/origen
} pc;
layout(location = 0) in vec2 uv;
layout(location = 0) out mediump vec4 o;
mediump vec3 T(vec2 p) { return textureLod(src, p, 0.0).rgb; }
mediump vec3 catmull_rom5(vec2 p) {
    vec2 sp = p * pc.a.zw, inv = pc.a.xy;
    vec2 t1 = floor(sp - 0.5) + 0.5, f = sp - t1;
    vec2 w0 = f * (-0.5 + f * (1.0 - 0.5 * f));
    vec2 w1 = 1.0 + f * f * (-2.5 + 1.5 * f);
    vec2 w2 = f * (0.5 + f * (2.0 - 1.5 * f));
    vec2 w3 = f * f * (-0.5 + 0.5 * f);
    vec2 w12 = w1 + w2;
    vec2 t0 = (t1 - 1.0) * inv, t3 = (t1 + 2.0) * inv, t12 = (t1 + w2 / w12) * inv;
    mediump float a = w12.x * w0.y, b = w0.x * w12.y, c = w12.x * w12.y, d = w3.x * w12.y, e = w12.x * w3.y;
    mediump vec3 r = T(vec2(t12.x, t0.y)) * a + T(vec2(t0.x, t12.y)) * b + T(t12) * c
                   + T(vec2(t3.x, t12.y)) * d + T(vec2(t12.x, t3.y)) * e;
    return clamp(r / (a + b + c + d + e), 0.0, 1.0);
}
void main() {
    mediump vec3 c = pc.b.z > 1.0 ? catmull_rom5(uv) : T(uv);
    mediump float k = pc.b.y;
    if (k > 0.0) {
        vec2 px = pc.a.xy;
        mediump vec3 n = T(uv + vec2(0.0, -px.y)), s = T(uv + vec2(0.0, px.y));
        mediump vec3 e = T(uv + vec2(px.x, 0.0)), w = T(uv + vec2(-px.x, 0.0));
        mediump vec3 mn = min(c, min(min(n, s), min(e, w)));
        mediump vec3 mx = max(c, max(max(n, s), max(e, w)));
        mediump vec3 amp = sqrt(clamp(min(mn, 1.0 - mx) / max(mx, 1e-3), 0.0, 1.0));
        mediump vec3 wt = amp * (-1.0 / mix(8.0, 5.0, k));
        c = clamp((c + (n + s + e + w) * wt) / (1.0 + 4.0 * wt), 0.0, 1.0);
    }
    o = vec4(c, 1.0);
}
