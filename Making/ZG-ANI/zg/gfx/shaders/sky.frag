#version 330 core

in vec2 v_ndc;
out vec4 frag_color;

//#include common

uniform mat4 u_inv_view_proj;
uniform mat4 u_view_proj;
uniform vec3 u_cam_pos;
uniform vec3 u_sun_dir;
uniform vec3 u_sun_color;
uniform vec3 u_sky_zenith;
uniform vec3 u_sky_horizon;
uniform vec3 u_cloud_color;

uniform float u_rayleigh;
uniform float u_mie;
uniform float u_cloud_opacity;
uniform float u_sky_opacity;
uniform float u_beam_intensity;
uniform sampler2D u_cloud_tex;   // 半分辨率体积云：rgb 已预乘，a 是不透明度

uniform float u_time;
uniform float u_exposure;
uniform int u_tonemap;
uniform float u_fade;

void main() {
    vec4 clip = u_inv_view_proj * vec4(v_ndc, 1.0, 1.0);
    vec3 world = clip.xyz / clip.w;
    vec3 rd = normalize(world - u_cam_pos);
    vec3 sun = normalize(u_sun_dir);

    vec3 color = skyRadiance(rd, sun, u_sky_zenith, u_sky_horizon, u_mie, u_rayleigh);

    // 太阳本体（约 0.53° 视直径）+ 一圈日晕，光晕本身交给后处理再放大
    float cos_sun = dot(rd, sun);
    float disk = smoothstep(0.99975, 0.99993, cos_sun);
    float corona = pow(max(cos_sun, 0.0), 900.0) * 0.9;
    float halo = pow(max(cos_sun, 0.0), 24.0) * 0.22;
    color += u_sun_color * (disk * 55.0 + corona * 6.0 + halo);

    // —— 太阳光束：绕太阳一圈的放射状淡条（丁达尔光带），屏空间算 ——
    if (u_beam_intensity > 0.001) {
        vec4 sp = u_view_proj * vec4(u_cam_pos + sun * 1000.0, 1.0);
        vec2 sun_uv = sp.xy / sp.w * 0.5 + 0.5;
        vec2 frag_uv = v_ndc * 0.5 + 0.5;
        vec2 bdir = frag_uv - sun_uv;
        float bd = length(bdir);
        // 绕太阳的角度噪声：只沿角度变，得到一圈放射条
        float bang = atan(bdir.y, bdir.x);
        float beam = fbm(vec2(bang * 4.0, 3.1), 3);
        beam = smoothstep(0.48, 0.78, beam);
        // 径向：太阳附近宽而亮，往外收成细线；背面不画
        float radial = smoothstep(0.72, 0.05, bd);
        float face = smoothstep(0.0, 0.20, cos_sun);
        color += u_sun_color * beam * radial * face * u_beam_intensity;
    }

    // —— 体积云合成：云层已经在半分辨率缓冲里走完了，这里只做放大和混合 ——
    if (u_cloud_opacity > 0.01) {
        vec2 uv = v_ndc * 0.5 + 0.5;
        vec4 cl = texture(u_cloud_tex, uv);
        float alpha = clamp(cl.a * u_cloud_opacity, 0.0, 1.0);
        color = color * (1.0 - alpha) + cl.rgb * u_cloud_opacity;
    }

    color = mix(u_sky_horizon * 0.9, color, u_sky_opacity);

    frag_color = vec4(finalColor(color, u_exposure, u_tonemap, u_fade), 1.0);
}
