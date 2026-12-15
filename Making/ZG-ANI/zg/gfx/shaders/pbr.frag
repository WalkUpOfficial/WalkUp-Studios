#version 330 core

in vec3 v_world;
in vec3 v_normal;
in vec2 v_uv;

out vec4 frag_color;

//#include common

uniform vec3 u_cam_pos;
uniform vec3 u_sun_dir;        // 指向太阳的单位向量
uniform vec3 u_sun_color;
uniform vec3 u_sky_zenith;
uniform vec3 u_sky_horizon;
uniform vec3 u_ground_color;

uniform vec3 u_albedo;
uniform float u_metallic;
uniform float u_roughness;
uniform vec3 u_emissive;
uniform float u_detail;
uniform float u_pattern;      // 0=无铺装纹理，1=石板缝

uniform mat4 u_light_vp;
uniform sampler2D u_shadow_map;
uniform vec2 u_shadow_texel;
uniform float u_shadow_softness;
uniform float u_shadow_enabled;

uniform float u_env_intensity;
uniform float u_exposure;
uniform int u_tonemap;
uniform float u_spec_occlusion;
uniform float u_fade;
uniform float u_time;

// —— PBR 贴图（ResourceBundle/textures 里的五张一套） ——
uniform sampler2D u_tex_albedo;
uniform sampler2D u_tex_normal;
uniform sampler2D u_tex_roughness;
uniform sampler2D u_tex_height;
uniform sampler2D u_tex_ao;
uniform float u_has_tex;
uniform float u_tex_scale;          // 每米重复次数
uniform float u_tex_depth;          // 视差深度（米）
uniform float u_tex_normal_strength;
uniform float u_tex_rough_blend;
uniform float u_tex_albedo_blend;
uniform float u_tex_parallax;
uniform float u_tex_ao_strength;
uniform float u_leaf_clip;     // 镂空叶冠：按面片 UV 采样，alpha 不足即剔除

const vec2 POISSON[12] = vec2[12](
    vec2(-0.326, -0.406), vec2(-0.840, -0.074), vec2(-0.696, 0.457),
    vec2(-0.203, 0.621), vec2(0.962, -0.195), vec2(0.473, -0.480),
    vec2(0.519, 0.767), vec2(0.185, -0.893), vec2(0.507, 0.064),
    vec2(0.896, 0.412), vec2(-0.322, -0.933), vec2(-0.792, -0.598)
);

float distribution_ggx(float NoH, float a) {
    float a2 = a * a;
    float d = NoH * NoH * (a2 - 1.0) + 1.0;
    return a2 / max(PI * d * d, 1e-6);
}

float geometry_smith(float NoV, float NoL, float a) {
    float k = (a + 1.0) * (a + 1.0) / 8.0;
    float gv = NoV / (NoV * (1.0 - k) + k);
    float gl = NoL / (NoL * (1.0 - k) + k);
    return gv * gl;
}

vec3 fresnel_schlick(vec3 f0, float u) {
    return f0 + (vec3(1.0) - f0) * pow(clamp(1.0 - u, 0.0, 1.0), 5.0);
}

float shadowFactor(vec3 world_pos, vec3 n, float NoL) {
    if (u_shadow_enabled < 0.5) return 1.0;
    vec4 lp = u_light_vp * vec4(world_pos + n * (0.06 + u_shadow_softness * 0.03), 1.0);
    vec3 p = lp.xyz / lp.w * 0.5 + 0.5;
    if (p.z > 1.0 || p.z < 0.0 || p.x < 0.0 || p.x > 1.0 || p.y < 0.0 || p.y > 1.0) {
        return 1.0;
    }
    float bias = 0.00045 + 0.0016 * (1.0 - NoL);
    // 朝上的大平面（桥面、广场）在低角度太阳下最容易自己糊自己一脸阴影，单独多给点偏置
    if (n.y > 0.85) bias += 0.0022;
    float sum = 0.0;
    float radius = max(u_shadow_softness, 0.5);
    for (int i = 0; i < 12; i++) {
        float d = texture(u_shadow_map, p.xy + POISSON[i] * u_shadow_texel * radius).r;
        sum += (p.z - bias <= d) ? 1.0 : 0.0;
    }
    return sum / 12.0;
}

void main() {
    vec3 V = normalize(u_cam_pos - v_world);
    // 双面渲染（屋面内侧也要看得见）。法线统一朝观察者这一侧翻，
    // 别只看 gl_FrontFacing——桥面这类四边形的绕序是反的，按面朝向来翻会把朝上的地板算成朝下
    vec3 N = normalize(v_normal);
    if (dot(N, V) < 0.0) N = -N;

    vec3 L = normalize(u_sun_dir);
    vec3 H = normalize(V + L);

    float NoL = max(dot(N, L), 0.0);
    float NoV = max(dot(N, V), 1e-4);
    float NoH = max(dot(N, H), 0.0);
    float VoH = max(dot(V, H), 0.0);

    // —— 表面细节：没有贴图也要有脏、有颗粒、有粗糙度起伏，不然一眼塑料 ——
    float grain = fbm(v_world.xz * 0.35 + v_world.y * 0.11, 4);
    float fine = fbm(v_world.xz * 3.4 + v_world.y * 1.9, 3);
    // UV 也是按米铺的，拿来叠一层更细的织理，近看才不空
    float weave = fbm(v_uv * 7.0, 2);
    vec3 albedo = u_albedo * (1.0 + u_detail * (grain - 0.5) * 0.38);
    albedo *= 1.0 + u_detail * ((fine - 0.5) * 0.14 + (weave - 0.5) * 0.10);
    float roughness = clamp(u_roughness + u_detail * (fine - 0.5) * 0.20, 0.03, 1.0);

    // 贴地处积灰、发暗、变粗糙
    float grime = smoothstep(14.0, 0.0, v_world.y) * 0.6;
    albedo *= 1.0 - grime * 0.35;
    roughness = clamp(roughness + grime * 0.22, 0.03, 1.0);

    // 镂空叶冠：用面片自身 UV 采一张叶簇剪影，透明像素直接剔除，不做三平面投影
    if (u_leaf_clip > 0.5) {
        vec4 leaf = texture(u_tex_albedo, v_uv);
        if (leaf.a < 0.45) discard;
        albedo = pow(leaf.rgb, vec3(2.2));
        roughness = 0.85;
        N = normalize(v_normal);
        if (dot(N, V) < 0.0) N = -N;
    }

    // —— 贴图：三平面投影，不用给几何配 UV，墙/地/瓦都不会被拉伸 ——
    if (u_has_tex > 0.5 && u_leaf_clip < 0.5) {
        vec3 an = abs(N);
        vec3 w = an * an * an * an * an;          // 立方权重，三个面之间过渡不至于糊
        w /= max(w.x + w.y + w.z, 1e-4);

        vec2 uvX = v_world.zy * u_tex_scale;
        vec2 uvY = v_world.xz * u_tex_scale;
        vec2 uvZ = v_world.xy * u_tex_scale;

        // 视差：沿视线在主平面上退一步，砖缝、瓦沟才有真厚度（不是画上去的一道线）。
        // 退多少由高度图自己决定，凹的地方退得深，凸的砖面几乎不动。
        if (u_tex_parallax > 0.5 && u_tex_depth > 0.0) {
            float k = u_tex_depth * u_tex_scale;
            uvX += vec2(-V.z, -V.y) * k * texture(u_tex_height, uvX).r;
            uvY += vec2(-V.x, -V.z) * k * texture(u_tex_height, uvY).r;
            uvZ += vec2(-V.x, -V.y) * k * texture(u_tex_height, uvZ).r;
        }

        vec3 tex_albedo = texture(u_tex_albedo, uvX).rgb * w.x
                        + texture(u_tex_albedo, uvY).rgb * w.y
                        + texture(u_tex_albedo, uvZ).rgb * w.z;
        float tex_rough = texture(u_tex_roughness, uvX).r * w.x
                        + texture(u_tex_roughness, uvY).r * w.y
                        + texture(u_tex_roughness, uvZ).r * w.z;
        float tex_ao = texture(u_tex_ao, uvX).r * w.x
                     + texture(u_tex_ao, uvY).r * w.y
                     + texture(u_tex_ao, uvZ).r * w.z;

        // 贴图 albedo 里存的是 sRGB 编码值，采回来必须转线性，否则整面发黑
        tex_albedo = pow(tex_albedo, vec3(2.2));
        albedo = mix(albedo, tex_albedo * 1.06, u_tex_albedo_blend);
        roughness = mix(roughness, tex_rough, u_tex_rough_blend);
        // 砖缝、瓦沟、石板的凹处压暗——这一层是"每处凹凸都看得清"的关键
        albedo *= mix(1.0, tex_ao, u_tex_ao_strength);

        // 法线扰动只取权重最大的那个投影轴，三套切线混在一起会互相打架
        int axis = 1;
        if (w.x > w.y && w.x > w.z) axis = 0;
        else if (w.z > w.y && w.z > w.x) axis = 2;
        vec2 uv_n; vec3 T; vec3 B;
        if (axis == 1)      { uv_n = uvY; T = vec3(1.0, 0.0, 0.0); B = vec3(0.0, 0.0, 1.0); }
        else if (axis == 0) { uv_n = uvX; T = vec3(0.0, 0.0, 1.0); B = vec3(0.0, 1.0, 0.0); }
        else                { uv_n = uvZ; T = vec3(1.0, 0.0, 0.0); B = vec3(0.0, 1.0, 0.0); }
        vec3 nt = texture(u_tex_normal, uv_n).xyz * 2.0 - 1.0;
        N = normalize(N + (T * nt.x + B * nt.y) * u_tex_normal_strength);
        NoL = max(dot(N, L), 0.0);
        NoV = max(dot(N, V), 1e-4);
        NoH = max(dot(N, H), 0.0);
        VoH = max(dot(V, H), 0.0);
    }

    // 远山：按海拔分层上色——雪线 / 裸岩 / 林线，再叠一层纵向沟壑
    if (u_pattern > 2.5) {
        float h = v_world.y;
        float n = fbm(v_world.xz * 0.0024 + v_world.y * 0.0038, 4);
        float gully = fbm(vec2(atan(v_world.z, v_world.x) * 34.0, h * 0.02), 3);
        vec3 forest = vec3(0.048, 0.072, 0.042);
        vec3 rock = vec3(0.105, 0.098, 0.092);
        vec3 snow = vec3(0.66, 0.69, 0.74);
        float tree_line = 150.0 + (n - 0.5) * 70.0;
        float snow_line = 300.0 + (n - 0.5) * 110.0;
        vec3 band = mix(forest, rock, smoothstep(tree_line, tree_line + 55.0, h));
        band = mix(band, snow, smoothstep(snow_line, snow_line + 45.0, h) * 0.92);
        albedo = band * (0.72 + gully * 0.55);
        roughness = 0.90;
        N = normalize(mix(N, vec3(0.0, 1.0, 0.0), 0.25 + gully * 0.25));
        NoL = max(dot(N, L), 0.0);
        NoV = max(dot(N, V), 1e-4);
        NoH = max(dot(N, H), 0.0);
    }
    // 水面：法线随时间起细浪，反射到天空上才会动
    else if (u_pattern > 1.5) {
        vec2 p = v_world.xz;
        float w1 = fbm(p * 0.42 + vec2(u_time * 0.05, u_time * 0.03), 3);
        float w2 = fbm(p * 1.35 - vec2(u_time * 0.08, -u_time * 0.04), 3);
        vec3 ripple = normalize(vec3((w1 - 0.5) * 1.15 + (w2 - 0.5) * 0.45, 1.0,
                                     (w2 - 0.5) * 1.15 + (w1 - 0.5) * 0.45));
        N = normalize(ripple);
        albedo *= 0.55;
        roughness = clamp(0.035 + (w2 - 0.5) * 0.045, 0.02, 1.0);
        NoL = max(dot(N, L), 0.0);
        NoV = max(dot(N, V), 1e-4);
        NoH = max(dot(N, H), 0.0);
    }
    // 铺装：石板缝 + 每块的色差。有贴图的材质这条就不跑了，别叠两层缝
    else if (u_pattern > 0.5 && u_has_tex < 0.5) {
        // 约 0.9 m 一块石板，每 6 块再来一道宽缝，凑成广场的大分格
        vec2 tile_uv = v_world.xz * 1.1;
        vec2 g = abs(fract(tile_uv) - 0.5);
        float seam = smoothstep(0.435, 0.5, max(g.x, g.y));
        float tile_id = hash12(floor(tile_uv));
        vec2 block_uv = tile_uv / 6.0;
        vec2 bg = abs(fract(block_uv) - 0.5);
        float block_seam = smoothstep(0.468, 0.5, max(bg.x, bg.y));
        float block_id = hash12(floor(block_uv) + 17.0);
        // 远处针脚太密会闪，按屏幕导数把它淡掉
        float aa = clamp(1.0 - max(fwidth(tile_uv.x), fwidth(tile_uv.y)) * 1.35, 0.0, 1.0);
        albedo *= 0.90 + tile_id * 0.13 + block_id * 0.07;
        albedo *= 1.0 - (seam * 0.24 + block_seam * 0.34) * aa;
        roughness = clamp(roughness + (tile_id - 0.5) * 0.10 - seam * 0.05 * aa, 0.03, 1.0);
    }

    vec3 F0 = mix(vec3(0.04), albedo, u_metallic);
    float a = max(roughness * roughness, 1e-4);

    float sh = shadowFactor(v_world, N, max(NoL, 0.15));
    // 阴影里留一点直射，屋檐投影不会把上檐压成一块死黑（天光已经在下面补了）
    sh = mix(sh, 1.0, 0.22);
    float D = distribution_ggx(NoH, a);
    float G = geometry_smith(NoV, NoL, a);
    vec3 F = fresnel_schlick(F0, VoH);
    vec3 spec_direct = (D * G * F) / max(4.0 * NoV * NoL, 1e-4);
    vec3 kd = (vec3(1.0) - F) * (1.0 - u_metallic);

    vec3 sun_radiance = u_sun_color * 5.0;
    vec3 color = (kd * albedo / PI + spec_direct) * sun_radiance * NoL * sh;

    // —— 环境光照：反射方向直接采样程序化天空，等于一个免费的 IBL ——
    vec3 R = reflect(-V, N);
    vec3 Rblur = normalize(mix(R, vec3(0.0, 1.0, 0.0), roughness * 0.55));
    vec3 env_spec = skyRadiance(Rblur, L, u_sky_zenith, u_sky_horizon, 0.5, 1.0);
    // 朝下的面（屋檐底面、桥底）反射的其实是地面，混一点暖色进去，
    // 不然重檐上檐的下表面会被天空染成一块青绿，看着像塑料棚
    env_spec = mix(env_spec, u_ground_color * 1.9, clamp(-N.y, 0.0, 1.0) * 0.62);
    vec3 env_diff = skyRadiance(normalize(mix(N, vec3(0.0, 1.0, 0.0), 0.35)), L,
                                u_sky_zenith, u_sky_horizon, 0.35, 1.0);
    env_diff = mix(env_diff * 0.85, u_ground_color, clamp(0.5 - N.y * 0.5, 0.0, 1.0) * 0.7);

    float spec_occ = 1.0;
    if (u_spec_occlusion > 0.5) {
        spec_occ = clamp(pow(NoV + 0.35, 1.4), 0.0, 1.0) * mix(1.0, 0.35, roughness);
    }
    vec3 env_bRDF = F0 + (max(vec3(1.0 - roughness), F0) - F0) * pow(1.0 - NoV, 5.0);
    color += (albedo * env_diff * (1.0 - u_metallic) +
              env_spec * env_bRDF * spec_occ) * u_env_intensity;

    color += u_emissive;

    // 空气透视：远处往地平线的颜色里走，避免远景像贴纸
    float dist = length(u_cam_pos - v_world);
    float fog = 1.0 - exp(-dist * 0.00022);
    vec3 fog_color = mix(u_sky_horizon, u_sun_color * 0.6, 0.25);
    color = mix(color, fog_color, clamp(fog, 0.0, 0.88));

    frag_color = vec4(finalColor(color, u_exposure, u_tonemap, u_fade), 1.0);
}
