"""
QUANTIX 3D PROTOTYPE - shaders.py
All GLSL (version 330) used by the prototype, written for Panda3D 1.10.
Lighting is computed in the shaders themselves (physically based GGX), so the
look does not depend on Panda3D's fixed-function pipeline or on Cg.
"""

COMMON = r"""
#version 330
const float PI = 3.14159265;

// ---- 3D simplex noise (Ashima Arts / Stefan Gustavson, MIT licence)
vec3 mod289(vec3 x){ return x - floor(x * (1.0/289.0)) * 289.0; }
vec4 mod289(vec4 x){ return x - floor(x * (1.0/289.0)) * 289.0; }
vec4 permute(vec4 x){ return mod289(((x*34.0)+1.0)*x); }
vec4 taylorInvSqrt(vec4 r){ return 1.79284291400159 - 0.85373472095314 * r; }
float snoise(vec3 v){
  const vec2 C = vec2(1.0/6.0, 1.0/3.0);
  const vec4 D = vec4(0.0, 0.5, 1.0, 2.0);
  vec3 i  = floor(v + dot(v, C.yyy));
  vec3 x0 = v - i + dot(i, C.xxx);
  vec3 g = step(x0.yzx, x0.xyz);
  vec3 l = 1.0 - g;
  vec3 i1 = min(g.xyz, l.zxy);
  vec3 i2 = max(g.xyz, l.zxy);
  vec3 x1 = x0 - i1 + C.xxx;
  vec3 x2 = x0 - i2 + C.yyy;
  vec3 x3 = x0 - D.yyy;
  i = mod289(i);
  vec4 p = permute(permute(permute(i.z + vec4(0.0, i1.z, i2.z, 1.0))
            + i.y + vec4(0.0, i1.y, i2.y, 1.0)) + i.x + vec4(0.0, i1.x, i2.x, 1.0));
  float n_ = 0.142857142857;
  vec3 ns = n_ * D.wyz - D.xzx;
  vec4 j = p - 49.0 * floor(p * ns.z * ns.z);
  vec4 x_ = floor(j * ns.z);
  vec4 y_ = floor(j - 7.0 * x_);
  vec4 x = x_ * ns.x + ns.yyyy;
  vec4 y = y_ * ns.x + ns.yyyy;
  vec4 h = 1.0 - abs(x) - abs(y);
  vec4 b0 = vec4(x.xy, y.xy);
  vec4 b1 = vec4(x.zw, y.zw);
  vec4 s0 = floor(b0)*2.0 + 1.0;
  vec4 s1 = floor(b1)*2.0 + 1.0;
  vec4 sh = -step(h, vec4(0.0));
  vec4 a0 = b0.xzyw + s0.xzyw*sh.xxyy;
  vec4 a1 = b1.xzyw + s1.xzyw*sh.zzww;
  vec3 p0 = vec3(a0.xy, h.x);
  vec3 p1 = vec3(a0.zw, h.y);
  vec3 p2 = vec3(a1.xy, h.z);
  vec3 p3 = vec3(a1.zw, h.w);
  vec4 norm = taylorInvSqrt(vec4(dot(p0,p0), dot(p1,p1), dot(p2,p2), dot(p3,p3)));
  p0 *= norm.x; p1 *= norm.y; p2 *= norm.z; p3 *= norm.w;
  vec4 m = max(0.6 - vec4(dot(x0,x0), dot(x1,x1), dot(x2,x2), dot(x3,x3)), 0.0);
  m = m * m;
  return 42.0 * dot(m*m, vec4(dot(p0,x0), dot(p1,x1), dot(p2,x2), dot(p3,x3)));
}
float fbm(vec3 p){ float a = 0.5, s = 0.0; for (int i = 0; i < 4; i++){ s += a * snoise(p); p *= 2.03; a *= 0.5; } return s; }

// ---- a procedural "studio" around the scene: what chrome and glass reflect
vec3 envColor(vec3 d){
  float up = d.z;
  vec3 c = mix(vec3(0.015, 0.02, 0.035), vec3(0.18, 0.24, 0.34), smoothstep(-0.3, 0.9, up));
  c += vec3(3.2, 3.3, 3.5) * smoothstep(0.86, 0.95, dot(d, normalize(vec3(-0.6, -0.55, 0.6))));
  c += vec3(1.2, 1.9, 2.8) * smoothstep(0.90, 0.975, dot(d, normalize(vec3(0.75, -0.35, 0.15))));
  c += vec3(0.25, 0.7, 1.2) * exp(-abs(up) * 28.0) * 0.7;
  return c;
}

// ---- GGX / Smith / Schlick
float D_GGX(float NdH, float a){ float a2 = a*a; float d = NdH*NdH*(a2-1.0)+1.0; return a2/(PI*d*d + 1e-5); }
float G_Smith(float NdV, float NdL, float r){ float k = (r+1.0)*(r+1.0)/8.0;
  return (NdV/(NdV*(1.0-k)+k)) * (NdL/(NdL*(1.0-k)+k)); }
vec3 F_Schlick(float c, vec3 F0){ return F0 + (1.0-F0)*pow(1.0-c, 5.0); }
"""

LIT_VS = r"""
#version 330
uniform mat4 p3d_ModelViewProjectionMatrix;
uniform mat4 p3d_ModelMatrix;
in vec4 p3d_Vertex; in vec3 p3d_Normal; in vec2 p3d_MultiTexCoord0;
out vec3 wpos; out vec3 wnrm; out vec3 opos; out vec2 uv;
void main(){
  wpos = (p3d_ModelMatrix * p3d_Vertex).xyz;
  wnrm = normalize(mat3(p3d_ModelMatrix) * p3d_Normal);
  opos = p3d_Vertex.xyz; uv = p3d_MultiTexCoord0;
  gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex;
}
"""

# ------------------------------------------------------------------ energy core
PLASMA_FS = COMMON + r"""
uniform float time; uniform float charge; uniform float intensity; uniform vec3 cam_pos;
in vec3 wpos; in vec3 wnrm; in vec3 opos; in vec2 uv;
out vec4 o;
void main(){
  vec3 p = normalize(opos);
  float t = time * 0.55;
  vec3 q = p * 2.0 + vec3(0.0, 0.0, t);
  vec3 warp = vec3(fbm(q), fbm(q + 5.2), fbm(q + 9.7));          // domain warp = swirling plasma
  float n = fbm(p * 2.6 + warp * 1.4 - vec3(t * 0.4));
  float ridge = 1.0 - abs(snoise(p * 3.4 + warp * 2.0 + vec3(t * 0.9)));
  float veins = pow(ridge, 9.0);                                    // thin lightning filaments
  vec3 V = normalize(cam_pos - wpos);
  vec3 N = normalize(wnrm);
  float facing = max(dot(V, N), 0.0);
  float fres = pow(1.0 - facing, 2.2);
  vec3 deep = vec3(0.01, 0.03, 0.16);
  vec3 mid  = vec3(0.06, 0.32, 0.85);
  vec3 hot  = vec3(1.4, 1.9, 2.4);
  vec3 col = mix(deep, mid, smoothstep(-0.25, 0.75, n));
  col += veins * vec3(0.5, 1.2, 2.4) * (0.9 + 1.8 * charge);
  col += pow(facing, 7.0) * hot * (0.35 + 1.2 * charge);            // white-hot heart
  col += fres * vec3(0.25, 0.7, 1.7) * 1.2;                         // rim
  col *= 1.0 + 0.12 * sin(time * 9.0 + n * 6.0) * charge;           // charge flicker
  o = vec4(col * intensity, 1.0);
}
"""

SHELL_FS = COMMON + r"""
uniform float time; uniform float intensity; uniform vec3 cam_pos; uniform vec3 core_pos;
in vec3 wpos; in vec3 wnrm; in vec3 opos; in vec2 uv;
out vec4 o;
void main(){
  vec3 V = normalize(cam_pos - wpos);
  vec3 N = normalize(wnrm);
  float NdV = max(dot(N, V), 0.0);
  float F = 0.04 + 0.96 * pow(1.0 - NdV, 5.0);
  vec3 R = reflect(-V, N);
  vec3 col = envColor(R) * F;
  vec3 Lk = normalize(vec3(-0.6, -0.55, 0.6));                     // key light highlight
  col += vec3(3.0) * pow(max(dot(R, Lk), 0.0), 180.0);
  // faint hexagonal lattice etched in the glass
  vec3 p = normalize(opos);
  float lat = abs(fract(atan(p.y, p.x) / (2.0*PI) * 28.0) - 0.5);
  float lon = abs(fract(acos(clamp(p.z, -1.0, 1.0)) / PI * 14.0 + time * 0.03) - 0.5);
  float grid = smoothstep(0.47, 0.5, max(lat, lon));
  col += grid * vec3(0.2, 0.6, 1.2) * 0.6;
  float a = clamp(F * 0.9 + grid * 0.25 + 0.05, 0.0, 1.0);
  o = vec4(col * intensity, a * intensity);
}
"""

# ------------------------------------------------------------------ rings (PBR)
RING_FS = COMMON + r"""
uniform float time; uniform float intensity; uniform vec3 cam_pos;
uniform vec3 core_pos; uniform vec3 core_color; uniform float core_power;
uniform vec3 base_color; uniform float metallic; uniform float roughness; uniform float glass;
uniform vec3 glow_color; uniform float glow_speed; uniform float dashes;
in vec3 wpos; in vec3 wnrm; in vec3 opos; in vec2 uv;
out vec4 o;
vec3 shade(vec3 N, vec3 V, vec3 L, vec3 rad, vec3 base, vec3 F0){
  vec3 H = normalize(V + L);
  float NdL = max(dot(N, L), 0.0), NdV = max(dot(N, V), 1e-3), NdH = max(dot(N, H), 0.0);
  float a = max(roughness * roughness, 0.002);
  vec3 F = F_Schlick(max(dot(H, V), 0.0), F0);
  vec3 spec = D_GGX(NdH, a) * G_Smith(NdV, NdL, roughness) * F / (4.0 * NdV * NdL + 1e-4);
  vec3 kd = (1.0 - F) * (1.0 - metallic);
  return (kd * base / PI + spec) * rad * NdL;
}
void main(){
  vec3 N = normalize(wnrm);
  vec3 V = normalize(cam_pos - wpos);
  vec3 base = base_color;
  // brushed-metal streaks along the ring
  float brush = 0.85 + 0.15 * snoise(vec3(uv.x * 400.0, uv.y * 6.0, 0.0));
  base *= brush;
  vec3 F0 = mix(vec3(0.04), base, metallic);
  vec3 Lo = vec3(0.0);
  // 1) the energy core is a real point light
  vec3 Lc = core_pos - wpos; float dc = length(Lc);
  Lo += shade(N, V, Lc / dc, core_color * core_power / (1.0 + dc * dc * 0.6), base, F0);
  // 2) key light and 3) cool rim light
  Lo += shade(N, V, normalize(vec3(-0.6, -0.55, 0.6)), vec3(2.6), base, F0);
  Lo += shade(N, V, normalize(vec3(0.8, 0.6, -0.1)), vec3(0.6, 1.0, 1.6), base, F0);
  // image-based reflection from the procedural studio
  float NdV = max(dot(N, V), 0.0);
  vec3 R = reflect(-V, N);
  vec3 env = mix(envColor(R), vec3(0.12, 0.16, 0.22), roughness * 0.8);
  vec3 Fe = F0 + (max(vec3(1.0 - roughness), F0) - F0) * pow(1.0 - NdV, 5.0);
  Lo += env * Fe;
  // running light dashes in the groove on the inner side
  float groove = smoothstep(0.09, 0.0, abs(uv.y - 0.5));
  float dash = smoothstep(0.35, 0.5, fract(uv.x * dashes - time * glow_speed));
  Lo += groove * mix(0.25, 1.0, dash) * glow_color * 3.0;
  float a = 1.0;
  if (glass > 0.5) {
    float F = 0.04 + 0.96 * pow(1.0 - NdV, 5.0);
    Lo = envColor(R) * F + Lo * 0.35 + base * 0.08;
    a = clamp(F + 0.18 + groove * 0.6, 0.0, 1.0);
  }
  o = vec4(Lo * intensity, a * intensity);
}
"""

# ------------------------------------------------------------------ GPU particles
PARTICLE_VS = r"""
#version 330
uniform mat4 p3d_ModelViewMatrix; uniform mat4 p3d_ProjectionMatrix;
uniform float time; uniform float charge; uniform float size;
in vec4 p3d_Vertex;
out vec2 corner; out float fade; out vec3 tint;
float h(float n){ return fract(sin(n) * 43758.5453123); }
void main(){
  float id = float(gl_InstanceID);
  float r1 = h(id * 1.31), r2 = h(id * 7.17), r3 = h(id * 3.73), r4 = h(id * 11.9);
  vec3 c;
  if (mod(id, 4.0) < 3.0) {                       // 3 of 4: orbiting dust on tilted planes
    float rad = 1.25 + 1.9 * pow(r1, 1.6);
    float ang = r2 * 6.2832 + time * (0.35 + 1.4 * r3) * (1.0 + 1.5 * charge) / rad;
    float tilt = (r4 - 0.5) * 2.4, yaw = r3 * 6.2832;
    vec3 p = vec3(cos(ang) * rad, sin(ang) * rad, (r1 - 0.5) * 0.12);
    p = vec3(p.x, p.y * cos(tilt) - p.z * sin(tilt), p.y * sin(tilt) + p.z * cos(tilt));
    c = vec3(p.x * cos(yaw) - p.y * sin(yaw), p.x * sin(yaw) + p.y * cos(yaw), p.z);
    fade = 0.35 + 0.65 * r3;
    tint = mix(vec3(0.12, 0.35, 0.9), vec3(0.7, 0.85, 1.1), r4) * 0.55;
  } else {                                        // 1 of 4: sparks streaming off the surface
    float life = fract(time * (0.25 + 0.5 * r1) + r2);
    vec3 dir = normalize(vec3(r1 - 0.5, r2 - 0.5, r3 - 0.5) + 1e-3);
    c = dir * (1.02 + life * (2.2 + 2.5 * charge));
    fade = (1.0 - life) * (0.6 + charge);
    tint = vec3(0.9, 1.5, 2.4);
  }
  vec4 vp = p3d_ModelViewMatrix * vec4(c, 1.0);
  corner = p3d_Vertex.xz;
  float s = size * (0.5 + r4) * (1.0 + charge * 0.6);
  vp.xy += corner * s;
  gl_Position = p3d_ProjectionMatrix * vp;
}
"""

PARTICLE_FS = r"""
#version 330
uniform float intensity;
in vec2 corner; in float fade; in vec3 tint;
out vec4 o;
void main(){
  float d = dot(corner, corner);
  float a = exp(-d * 7.0) * fade * intensity;
  o = vec4(tint * a, a);
}
"""

# ------------------------------------------------------------------ shock rings (billboards)
SHOCK_FS = r"""
#version 330
uniform float k; uniform vec3 color;
in vec3 wpos; in vec3 wnrm; in vec3 opos; in vec2 uv;
out vec4 o;
void main(){
  float r = length(uv * 2.0 - 1.0);
  float ring = exp(-pow((r - mix(0.1, 0.95, k)) * 18.0, 2.0)) * (1.0 - k);
  o = vec4(color * ring * 1.2, ring);
}
"""

# ------------------------------------------------------------------ camera backdrop
BACKDROP_FS = r"""
#version 330
uniform sampler2D cam; uniform float exposure;
in vec3 wpos; in vec3 wnrm; in vec3 opos; in vec2 uv;
out vec4 o;
void main(){
  vec3 c = texture(cam, vec2(uv.x, 1.0 - uv.y)).rgb;           // OpenCV rows are top-first: flip v
  float l = dot(c, vec3(0.299, 0.587, 0.114));
  c = mix(vec3(l), c, 0.82) * vec3(0.94, 0.98, 1.04) * exposure;  // a slightly cool, cinematic grade
  o = vec4(c, 1.0);
}
"""

# ------------------------------------------------------------------ hand landmark dots
HAND_VS = r"""
#version 330
uniform mat4 p3d_ModelViewMatrix; uniform mat4 p3d_ProjectionMatrix;
uniform vec3 pts[21]; uniform float size;
in vec4 p3d_Vertex;
out vec2 corner; out float tip;
void main(){
  int i = gl_InstanceID;
  vec4 vp = p3d_ModelViewMatrix * vec4(pts[i], 1.0);
  corner = p3d_Vertex.xz;
  tip = (i == 4 || i == 8 || i == 12 || i == 16 || i == 20) ? 1.0 : 0.0;
  vp.xy += corner * size * (tip > 0.5 ? 1.6 : 1.0);
  gl_Position = p3d_ProjectionMatrix * vp;
}
"""

HAND_FS = r"""
#version 330
uniform float alpha;
in vec2 corner; in float tip;
out vec4 o;
void main(){
  float d = dot(corner, corner);
  float a = exp(-d * 6.0) * alpha;
  o = vec4(mix(vec3(0.8, 0.9, 1.0), vec3(1.2, 2.0, 3.0), tip) * a, a);
}
"""

# ------------------------------------------------------------------ post-processing
QUAD_VS = r"""
#version 330
uniform mat4 p3d_ModelViewProjectionMatrix;
in vec4 p3d_Vertex; in vec2 p3d_MultiTexCoord0;
out vec2 uv;
void main(){ uv = p3d_MultiTexCoord0; gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex; }
"""

BRIGHT_FS = r"""
#version 330
uniform sampler2D src; uniform float threshold;
in vec2 uv; out vec4 o;
void main(){
  vec3 c = texture(src, uv).rgb;
  float l = max(max(c.r, c.g), c.b);
  float k = max(l - threshold, 0.0);
  k = k * k / (k + 0.5);                          // soft knee
  o = vec4(c * (k / max(l, 1e-4)), 1.0);
}
"""

BLUR_FS = r"""
#version 330
uniform sampler2D src; uniform vec2 dir;
in vec2 uv; out vec4 o;
void main(){
  vec2 px = dir / vec2(textureSize(src, 0));
  float w[5] = float[](0.227027, 0.1945946, 0.1216216, 0.054054, 0.016216);
  vec3 c = texture(src, uv).rgb * w[0];
  for (int i = 1; i < 5; i++) {
    c += texture(src, uv + px * float(i) * 1.5).rgb * w[i];
    c += texture(src, uv - px * float(i) * 1.5).rgb * w[i];
  }
  o = vec4(c, 1.0);
}
"""

COMPOSITE_FS = r"""
#version 330
uniform sampler2D scene; uniform sampler2D bloom1; uniform sampler2D bloom2;
uniform float bloom_strength; uniform float time; uniform float grain;
in vec2 uv; out vec4 o;
float h(vec2 p){ return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }
vec3 softclip(vec3 x){                            // keeps the camera image natural, rolls off HDR highlights
  vec3 k = vec3(0.8);
  return mix(x, k + (1.0 - k) * (1.0 - exp(-(x - k) / (1.0 - k))), step(k, x));
}
void main(){
  vec2 d = (uv - 0.5);
  float ca = 0.0015 * dot(d, d) * 4.0;            // subtle chromatic aberration at the edges
  vec3 c;
  c.r = texture(scene, uv + d * ca).r;
  c.g = texture(scene, uv).g;
  c.b = texture(scene, uv - d * ca).b;
  c += (texture(bloom1, uv).rgb * 0.7 + texture(bloom2, uv).rgb * 1.1) * bloom_strength;
  c = softclip(c);
  c *= 1.0 - dot(d, d) * 0.9;                      // vignette
  c += (h(uv * 731.0 + time) - 0.5) * grain;       // film grain
  o = vec4(clamp(c, 0.0, 1.0), 1.0);
}
"""
