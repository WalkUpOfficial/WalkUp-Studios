// 共享的天空/噪声/色调映射实现，被 pbr.frag 和 sky.frag 同时 include。
// 这份代码决定了"天安门在什么光照下"——太阳高度、云量、雾感都从这里出去。

const float PI = 3.14159265359;

float hash12(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

float vnoise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    float a = hash12(i);
    float b = hash12(i + vec2(1.0, 0.0));
    float c = hash12(i + vec2(0.0, 1.0));
    float d = hash12(i + vec2(1.0, 1.0));
    return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

float fbm(vec2 p, int octaves) {
    float sum = 0.0;
    float amp = 0.5;
    float norm = 0.0;
    for (int i = 0; i < 8; i++) {
        if (i >= octaves) break;
        sum += amp * vnoise(p);
        norm += amp;
        p = p * 2.03 + vec2(13.7, 7.3);
        amp *= 0.5;
    }
    return sum / max(norm, 1e-5);
}

// 大气散射的解析近似：仰角越低越偏向地平线的暖白光，天顶更深蓝。
vec3 skyRadiance(vec3 dir, vec3 sunDir, vec3 zenith, vec3 horizon, float mie, float rayleigh) {
    float h = clamp(dir.y, -1.0, 1.0);
    float up = pow(clamp(h, 0.0, 1.0), 0.55);
    vec3 base = mix(horizon, zenith, up * rayleigh);
    float mu = clamp(dot(normalize(dir), sunDir), 0.0, 1.0);
    // 前向 mie 散射：太阳周围的光晕和地平线一带的泛白
    float glow = pow(mu, 6.0) * 0.35 + pow(mu, 32.0) * 0.55 + pow(mu, 320.0) * 1.4;
    base += vec3(1.0, 0.66, 0.36) * glow * mie;
    // 地平线以下淡入地面灰，避免像块幕布
    float below = smoothstep(0.02, -0.22, h);
    base = mix(base, horizon * 0.55, below);
    return base;
}

vec3 acesTonemap(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

vec3 finalColor(vec3 linear, float exposure, int tonemap, float fade) {
    vec3 c = linear * exposure;
    if (tonemap == 1) {
        c = acesTonemap(c);
    } else {
        c = c / (c + vec3(1.0));
    }
    c = pow(max(c, vec3(0.0)), vec3(1.0 / 2.2));
    return c * fade;
}
