#version 330 core

// 真体积云：在半分辨率缓冲里沿视线穿过云层做光线步进（ray march）。
// 输出 (颜色 × alpha, alpha)。天空着色器拿它当一层带透明度的云合成上去。
//
// 密度场是三维的（三个轴都吃噪声），所以云是一团团的积云，不是竖着的柱子。
// 光照走"朝太阳探几步"的自阴影近似：云顶被照亮、云底偏暗、边缘被穿透。

in vec2 v_ndc;
out vec4 frag_color;

//#include common

uniform mat4 u_inv_view_proj;
uniform vec3 u_cam_pos;
uniform vec3 u_sun_dir;
uniform vec3 u_sun_color;
uniform vec3 u_cloud_color;

uniform float u_cloud_bottom;
uniform float u_cloud_top;
uniform float u_cloud_coverage;
uniform float u_cloud_density;
uniform float u_cloud_speed;
uniform float u_cloud_scale;   // 云团尺度（米），越大团越粗
uniform int   u_cloud_steps;
uniform float u_time;

// ---------------- 三维噪声 ----------------

float hash13(vec3 p3) {
    p3 = fract(p3 * 0.1031);
    p3 += dot(p3, p3.zyx + 31.317);
    return fract((p3.x + p3.y) * p3.z);
}

float vnoise3(vec3 p) {
    vec3 i = floor(p);
    vec3 f = fract(p);
    vec3 u = f * f * (3.0 - 2.0 * f);
    float n000 = hash13(i);
    float n100 = hash13(i + vec3(1.0, 0.0, 0.0));
    float n010 = hash13(i + vec3(0.0, 1.0, 0.0));
    float n110 = hash13(i + vec3(1.0, 1.0, 0.0));
    float n001 = hash13(i + vec3(0.0, 0.0, 1.0));
    float n101 = hash13(i + vec3(1.0, 0.0, 1.0));
    float n011 = hash13(i + vec3(0.0, 1.0, 1.0));
    float n111 = hash13(i + vec3(1.0, 1.0, 1.0));
    float nx00 = mix(n000, n100, u.x);
    float nx10 = mix(n010, n110, u.x);
    float nx01 = mix(n001, n101, u.x);
    float nx11 = mix(n011, n111, u.x);
    return mix(mix(nx00, nx10, u.y), mix(nx01, nx11, u.y), u.z);
}

// 只留最粗的两层，给光照探针用（便宜）
float fbm3_low(vec3 p) {
    float a = vnoise3(p);
    float b = vnoise3(p * 2.03 + 13.7);
    return (a * 0.66 + b * 0.34);
}

float fbm3(vec3 p, int octaves) {
    float sum = 0.0;
    float amp = 0.5;
    float norm = 0.0;
    for (int i = 0; i < 6; i++) {
        if (i >= octaves) break;
        sum += amp * vnoise3(p);
        norm += amp;
        p = p * 2.07 + vec3(11.3, 5.9, 17.1);
        amp *= 0.5;
    }
    return sum / max(norm, 1e-5);
}

// ---------------- 云密度 ----------------

vec3 windOffset(float t) {
    return vec3(t * u_cloud_speed * 22.0, 0.0, t * u_cloud_speed * 8.0);
}

// 垂直剖面：底部一刀切平（云底高度很整齐），往上先变厚再收顶（积云顶是圆的）
float heightProfile(float h) {
    float bottom = smoothstep(0.0, 0.10, h);
    float top = 1.0 - smoothstep(0.62, 1.0, h);
    return clamp(bottom * top, 0.0, 1.0);
}

float cloudDensity(vec3 p, float t, int octaves) {
    float span = max(u_cloud_top - u_cloud_bottom, 1.0);
    float h = (p.y - u_cloud_bottom) / span;
    if (h < 0.0 || h > 1.0) {
        return 0.0;
    }
    float prof = heightProfile(h);
    if (prof < 0.004) {
        return 0.0;
    }

    vec3 q = (p + windOffset(t)) / max(u_cloud_scale, 1.0);
    float base;
    float puff;
    if (octaves <= 2) {
        base = fbm3_low(q);
        puff = base;
    } else {
        base = fbm3(q, 3);
        puff = fbm3(q * 2.2 + 27.0, 3);
        // fbm 两层噪声输出集中在中段，先 remap 拉宽分布，阈值才切得出明确的云与空
        base = clamp((base - 0.43) * 1.9, 0.0, 1.0);
        puff = clamp((puff - 0.43) * 1.8, 0.0, 1.0);
    }

    // 覆盖率：0 = 万里无云，1 = 满天密布。阈值越低，能成团的区域越大。
    float cover = clamp(u_cloud_coverage, 0.0, 0.995);
    // 大尺度遮罩：陡切出团块边界，阈值之外直接为空，才留得下透天的间隙
    float mask = smoothstep(1.0 - cover, 1.0 - cover + 0.09, base);
    // 团块内部用中尺度 puff 雕凹凸：puff 低的地方直接减到 0（透空），翻卷出干净蓬松边缘
    float sculpt = smoothstep(0.18, 0.82, puff);
    float d = mask * sculpt;

    // 垂直剖面塑形：云底平齐、云顶圆收
    d *= prof;
    // 靠近云层顶部密度衰减更快 —— 出"蘑菇顶"
    d *= mix(1.0, 0.50, smoothstep(0.55, 1.0, h));
    return d * u_cloud_density;
}

void main() {
    vec4 clip = u_inv_view_proj * vec4(v_ndc, 1.0, 1.0);
    vec3 world = clip.xyz / clip.w;
    vec3 rd = normalize(world - u_cam_pos);
    vec3 sun = normalize(u_sun_dir);

    if (rd.y <= 0.002) {
        frag_color = vec4(0.0);
        return;
    }

    // 视线与云层上下界求交
    float t0 = (u_cloud_bottom - u_cam_pos.y) / rd.y;
    float t1 = (u_cloud_top - u_cam_pos.y) / rd.y;
    t0 = max(t0, 0.0);
    if (t1 <= t0) {
        frag_color = vec4(0.0);
        return;
    }

    // 太远的云交给大气散射吞掉，不然贴着地平线会糊成一道白墙
    float tEnd = min(t1, 6000.0);
    int steps = clamp(u_cloud_steps, 8, 64);
    float dt = (tEnd - t0) / float(steps);

    // 每像素固定抖动起点，消掉步进带来的同心环，且不会闪烁
    float jitter = hash12(gl_FragCoord.xy * 1.7);

    float trans = 1.0;
    vec3 acc = vec3(0.0);

    for (int i = 0; i < steps; i++) {
        float tSample = t0 + dt * (float(i) + jitter);
        vec3 p = u_cam_pos + rd * tSample;
        float d = cloudDensity(p, u_time, 4);
        if (d <= 0.002) {
            continue;
        }

        // 自阴影：朝太阳方向探三下，越远权重越小
        float shadow = 0.0;
        float probe = u_cloud_scale * 0.18;
        for (int j = 1; j <= 3; j++) {
            vec3 sp = p + sun * (probe * float(j * j));
            shadow += cloudDensity(sp, u_time, 2) * (1.0 / float(j));
        }

        // 云顶被太阳打亮，云底只剩天光
        float lit = exp(-shadow * 0.95);
        float height = clamp((p.y - u_cloud_bottom) / max(u_cloud_top - u_cloud_bottom, 1.0), 0.0, 1.0);
        float topLight = mix(0.60, 1.0, smoothstep(0.15, 0.95, height));

        // 前向散射：太阳在云后面时，云的薄边会发白（银边）
        float phase = 0.30 + 0.70 * pow(max(dot(rd, sun), 0.0), 10.0);

        // 天光只给云底留一层偏冷的亮，云顶主要靠直射光，避免整片被压成灰
        vec3 ambient = u_cloud_color * mix(0.30, 0.62, height);
        vec3 direct = u_sun_color * lit * topLight * phase * 1.85;
        vec3 col = ambient * mix(0.55, 1.0, lit) + direct;
        // 底部压暗一点，天空云才有"沉甸甸"的感觉
        col *= mix(0.55, 1.0, smoothstep(0.0, 0.42, height));

        // 和雾一致：远处的云逐渐淡进天空色
        float distFade = exp(-tSample * 0.00010);
        float sigma = d * 0.0015;
        float a = 1.0 - exp(-sigma * dt);
        a *= distFade;

        acc += col * a * trans;
        trans *= (1.0 - a);
        if (trans < 0.012) {
            break;
        }
    }

    float alpha = 1.0 - trans;
    frag_color = vec4(acc, alpha);
}
