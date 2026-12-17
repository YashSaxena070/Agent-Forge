/**
 * The hero scene: two hands drawn as a dot-matrix halftone, a machine hand from the left and a
 * human hand from the right, reaching for a glowing voxel spark in the middle.
 *
 * Plain WebGL2, two passes:
 *  1. hands: one fragment per halftone cell raymarches the hands (each one a set of tapered
 *     capsules; the human hand is blended smoothly, the machine hand is hard-edged and jointed)
 *     and stores its lighting in a small texture;
 *  2. composite: per screen pixel, draws that cell's dot, then the spark (a voxel grid traced
 *     with a DDA, so its faces stay flat and sharp), its glow, light rays and a faint dot grid.
 *
 * The page drives it with setProgress (scroll, 0..1) and setPointer (-1..1).
 */

type V3 = [number, number, number];

const CAPS = 24; // capsules per hand
const HALF_H = 2.2; // world units from the centre of the screen to its top edge, at z = 0
const CAM_Z = 10;

// ---------------------------------------------------------------------------------------------
// shaders

const VERT = `#version 300 es
void main() {
  vec2 p = vec2(float((gl_VertexID << 1) & 2), float(gl_VertexID & 2));
  gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0);
}`;

const COMMON = `
const float HALF_H = ${HALF_H.toFixed(2)};
const float CAM_Z = ${CAM_Z.toFixed(1)};
uniform vec2 uRes;
uniform float uAspect;
uniform vec2 uCamShift;

void cameraRay(vec2 px, out vec3 ro, out vec3 rd) {
  vec2 uv = px / uRes * 2.0 - 1.0;
  vec3 p0 = vec3(uv.x * uAspect * HALF_H, uv.y * HALF_H, 0.0);
  ro = vec3(uCamShift, CAM_Z);
  rd = normalize(p0 - ro);
}

float hash12(vec2 p) {
  vec3 p3 = fract(vec3(p.xyx) * 0.1031);
  p3 += dot(p3, p3.yzx + 33.33);
  return fract((p3.x + p3.y) * p3.z);
}
`;

const HANDS_FRAG = `#version 300 es
precision highp float;
precision highp int;
${COMMON}
uniform float uCell;
uniform vec4 uA[${CAPS * 2}];
uniform vec4 uB[${CAPS * 2}];
uniform vec4 uBound[2];
uniform vec3 uCore;
uniform float uCoreGlow;
out vec4 outColor;

float smin(float a, float b, float k) {
  float h = max(k - abs(a - b), 0.0) / k;
  return min(a, b) - h * h * k * 0.25;
}

float capsule(vec3 p, vec4 a, vec4 b) {
  vec3 pa = p - a.xyz, ba = b.xyz - a.xyz;
  float h = clamp(dot(pa, ba) / max(dot(ba, ba), 1e-6), 0.0, 1.0);
  return length(pa - ba * h) - mix(a.w, b.w, h);
}

float hand(vec3 p, int id) {
  float d = 1e5;
  int base = id * ${CAPS};
  for (int i = 0; i < ${CAPS}; i++) {
    vec4 a = uA[base + i];
    if (a.w <= 0.0) continue;
    float di = capsule(p, a, uB[base + i]);
    d = id == 1 ? smin(d, di, 0.07) : min(d, di);
  }
  return d;
}

bool sphere(vec3 ro, vec3 rd, vec4 s, out float t0, out float t1) {
  vec3 oc = ro - s.xyz;
  float b = dot(oc, rd);
  float c = dot(oc, oc) - s.w * s.w;
  float h = b * b - c;
  if (h < 0.0) return false;
  h = sqrt(h);
  t0 = -b - h;
  t1 = -b + h;
  return t1 > 0.0;
}

void main() {
  vec3 ro, rd;
  cameraRay(gl_FragCoord.xy * uCell, ro, rd);

  float best = 1e9;
  int id = -1;
  vec3 hp = vec3(0.0);
  for (int h = 0; h < 2; h++) {
    float t0, t1;
    if (!sphere(ro, rd, uBound[h], t0, t1)) continue;
    float t = max(t0, 0.0);
    for (int s = 0; s < 80; s++) {
      vec3 p = ro + rd * t;
      float d = hand(p, h);
      if (d < 0.0025) {
        if (t < best) { best = t; id = h; hp = p; }
        break;
      }
      t += d * 0.92;
      if (t > t1) break;
    }
  }
  if (id < 0) { outColor = vec4(0.0); return; }

  vec2 e = vec2(0.003, -0.003);
  vec3 n = normalize(e.xyy * hand(hp + e.xyy, id) + e.yyx * hand(hp + e.yyx, id) +
                     e.yxy * hand(hp + e.yxy, id) + e.xxx * hand(hp + e.xxx, id));
  vec3 v = -rd;
  vec3 key = normalize(vec3(-0.45, 0.75, 0.55));
  float diff = max(dot(n, key), 0.0);
  float fill = max(dot(n, normalize(vec3(0.35, -0.55, 0.75))), 0.0);
  float rim = pow(1.0 - max(dot(n, v), 0.0), 2.6);
  float spec = id == 0
    ? pow(max(dot(reflect(-key, n), v), 0.0), 22.0) * 0.85
    : pow(max(dot(reflect(-key, n), v), 0.0), 7.0) * 0.18;
  float ao = clamp(hand(hp + n * 0.07, id) / 0.07, 0.0, 1.0);

  float lum = 0.05 + 0.72 * diff + 0.16 * fill + 0.42 * rim + spec;
  lum *= 0.55 + 0.45 * ao;

  vec3 lc = uCore - hp;
  float dist = length(lc);
  float coreLight = max(dot(n, lc / dist), 0.0) * exp(-dist * 1.15) * uCoreGlow;

  outColor = vec4(clamp(lum, 0.0, 1.0), clamp(coreLight, 0.0, 1.0), float(id), 1.0);
}`;

const COMPOSITE_FRAG = `#version 300 es
precision highp float;
precision highp int;
${COMMON}
uniform float uCell;
uniform sampler2D uHands;
uniform ivec2 uGrid;
uniform float uTime;
uniform float uIntro;
uniform float uDissolve;
uniform float uFlash;
uniform float uFade;
uniform mat3 uCoreRot;
uniform vec3 uCorePos;
uniform float uVox;
uniform float uCoreGlow;
uniform vec2 uCoreScreen;
uniform float uCoreRadius;
uniform float uCoreScale;
out vec4 outColor;

bool occupied(ivec3 v) {
  ivec3 a = abs(v);
  if (max(a.x, max(a.y, a.z)) > 4) return false;
  int s = a.x + a.y + a.z;
  if (s <= 1) return true;
  if (a.x <= 1 && a.y <= 1 && a.z <= 1 && s <= 2) return true;
  if (a.y == 0 && a.z == 0) return a.x <= 4;
  if (a.x == 0 && a.z == 0) return a.y <= 4;
  if (a.x == 0 && a.y == 0) return a.z <= 3;
  if (a.z == 0 && a.x == a.y) return a.x <= 3;
  if (a.y == 0 && a.x == a.z) return a.x <= 2;
  if (a.x == 0 && a.y == a.z) return a.y <= 2;
  if (a.z == 0 && ((a.x == 2 && a.y == 1) || (a.x == 1 && a.y == 2))) return true;
  return false;
}

// traces the voxel spark; returns the colour, alpha 0 on a miss
vec4 spark(vec3 ro, vec3 rd) {
  mat3 inv = transpose(uCoreRot);
  vec3 o = inv * (ro - uCorePos) / uVox;
  vec3 d = inv * rd;
  d = mix(d, vec3(1e-5), vec3(equal(d, vec3(0.0))));
  vec3 invD = 1.0 / d;
  vec3 t0 = (vec3(-4.5) - o) * invD;
  vec3 t1 = (vec3(4.5) - o) * invD;
  vec3 tmin = min(t0, t1), tmax = max(t0, t1);
  float tn = max(max(tmin.x, tmin.y), tmin.z);
  float tf = min(min(tmax.x, tmax.y), tmax.z);
  if (tf < max(tn, 0.0)) return vec4(0.0);

  float t = max(tn, 0.0);
  vec3 p = o + d * (t + 1e-3);
  ivec3 cell = ivec3(floor(p + 0.5));
  ivec3 stepv = ivec3(sign(d));
  vec3 tDelta = abs(invD);
  vec3 next = (vec3(cell) + 0.5 * vec3(stepv) - o) * invD;
  vec3 nrm = tn == tmin.x ? vec3(-sign(d.x), 0.0, 0.0) : tn == tmin.y ? vec3(0.0, -sign(d.y), 0.0) : vec3(0.0, 0.0, -sign(d.z));

  bool hit = false;
  float tHit = 0.0;
  ivec3 hitCell = ivec3(0);
  vec3 hitN = vec3(0.0);
  float thick = 0.0;
  for (int i = 0; i < 40; i++) {
    if (max(abs(cell.x), max(abs(cell.y), abs(cell.z))) > 4) break;
    if (occupied(cell)) {
      if (!hit) { hit = true; tHit = t; hitCell = cell; hitN = nrm; }
      thick += 1.0;
    }
    if (next.x < next.y && next.x < next.z) { t = next.x; next.x += tDelta.x; cell.x += stepv.x; nrm = vec3(-float(stepv.x), 0.0, 0.0); }
    else if (next.y < next.z) { t = next.y; next.y += tDelta.y; cell.y += stepv.y; nrm = vec3(0.0, -float(stepv.y), 0.0); }
    else { t = next.z; next.z += tDelta.z; cell.z += stepv.z; nrm = vec3(0.0, 0.0, -float(stepv.z)); }
  }
  if (!hit) return vec4(0.0);

  vec3 hitP = o + d * tHit;
  vec3 nW = uCoreRot * hitN;
  vec3 v = -rd;
  float facing = clamp(dot(nW, v), 0.0, 1.0);
  float r = length(vec3(hitCell)) / 4.5;
  float heat = exp(-r * 2.6);

  vec3 deep = vec3(0.09, 0.07, 0.38);
  vec3 violet = vec3(0.34, 0.30, 1.0);
  vec3 lavender = vec3(0.78, 0.78, 1.0);
  vec3 hot = vec3(1.0, 0.52, 0.22);
  vec3 pink = vec3(0.95, 0.30, 0.70);

  float diff = clamp(dot(nW, normalize(vec3(-0.35, 0.75, 0.6))), 0.0, 1.0);
  float under = clamp(dot(nW, normalize(vec3(0.3, -0.8, 0.4))), 0.0, 1.0);
  vec3 col = mix(deep, violet, diff);
  col = mix(col, lavender, pow(facing, 4.0) * 0.55 * diff);
  col += mix(pink, hot, heat) * under * 0.3;

  vec3 f = fract(hitP + 0.5) - 0.5;
  vec2 fuv = abs(hitN.x) > 0.5 ? f.yz : abs(hitN.y) > 0.5 ? f.xz : f.xy;
  float edge = smoothstep(0.36, 0.5, max(abs(fuv.x), abs(fuv.y)));

  vec3 emission = mix(pink * 0.8, hot, heat) * (0.12 + thick * 0.07) * (0.3 + 1.4 * heat);
  col = col * 0.8 + emission;
  col += edge * mix(lavender, vec3(1.0, 0.85, 0.75), heat) * (0.55 + 0.35 * diff);
  col += pow(1.0 - facing, 3.0) * vec3(0.55, 0.45, 1.0) * 0.5;
  return vec4(col * uCoreGlow, 1.0);
}

float rays(vec2 q, float t) {
  float a = atan(q.y, q.x);
  float r = 0.0;
  r += pow(max(0.0, sin(a * 7.0 + 0.6 * sin(t * 0.21))), 26.0);
  r += 0.7 * pow(max(0.0, sin(a * 11.0 - t * 0.13 + 1.7)), 34.0);
  r += 0.5 * pow(max(0.0, sin(a * 4.0 + t * 0.09 + 0.4)), 18.0);
  return r;
}

void main() {
  vec2 px = gl_FragCoord.xy;
  vec3 col = vec3(0.0);

  // ---- hands, as dots
  vec2 cid = floor(px / uCell);
  vec2 local = (px - (cid + 0.5) * uCell) / uCell;
  float h = hash12(cid);
  vec2 coreCell = uCoreScreen / uCell;
  vec2 away = cid - coreCell;
  float awayLen = max(length(away), 1e-3);
  vec2 src = cid - away / awayLen * uDissolve * uDissolve * (6.0 + 26.0 * h);
  ivec2 tc = clamp(ivec2(src), ivec2(0), uGrid - 1);
  vec4 cellData = texelFetch(uHands, tc, 0);
  float visible = cellData.a * smoothstep(h - 0.25, h, uIntro * 1.25) * (1.0 - smoothstep(h - 0.15, h, uDissolve * 1.1));
  if (visible > 0.0) {
    float lum = pow(cellData.r, 1.25);
    float coreLight = cellData.g;
    float human = cellData.b;
    float radius = 0.5 * clamp(sqrt(lum) * 1.06 + coreLight * 0.25, 0.0, 1.0) * visible;
    // a slow pulse of light travels down each arm towards the spark
    float pulse = exp(-pow(fract(awayLen * uCell / uCoreRadius * 0.12 + uTime * 0.18) - 0.5, 2.0) * 120.0);
    radius *= 1.0 + 0.12 * pulse;
    float aa = 1.2 / uCell;
    float dotMask = 1.0 - smoothstep(radius - aa, radius + aa, length(local));
    vec3 machine = mix(vec3(0.16, 0.17, 0.2), vec3(0.97, 0.98, 1.0), lum);
    vec3 skin = mix(vec3(0.36, 0.15, 0.09), vec3(1.0, 0.85, 0.74), lum);
    vec3 dc = mix(machine, skin, human);
    vec3 tint = mix(vec3(0.62, 0.48, 1.0), vec3(1.0, 0.55, 0.32), human);
    dc = mix(dc, tint, coreLight * 0.6) + tint * coreLight * 0.35 + pulse * 0.08;
    col += dc * dotMask;
  } else {
    // faint grid that the spark's light reveals
    float dc = length(px - uCoreScreen) / uCoreRadius;
    float grid = (1.0 - smoothstep(0.07, 0.12, length(local))) * (0.035 + 0.22 * exp(-dc * dc * 0.06)) * (1.0 - uDissolve);
    col += vec3(0.62, 0.55, 0.95) * grid * uIntro;
  }

  // ---- the spark
  vec2 q = (px - uCoreScreen) / uCoreRadius;
  float dq = length(q);
  if (dq < 1.7) {
    vec3 ro, rd;
    cameraRay(px, ro, rd);
    vec4 s = spark(ro, rd);
    col = mix(col, s.rgb, s.a);
  }

  // ---- glow, rays and the flash
  float g = uCoreGlow * uCoreScale;
  col += vec3(0.50, 0.34, 1.0) * exp(-dq * dq * 0.55) * 0.42 * g;
  col += vec3(1.0, 0.50, 0.40) * exp(-dq * dq * 3.2) * 0.38 * g;
  col += vec3(0.42, 0.30, 0.95) * exp(-dq * 0.55) * 0.07 * g;
  col += vec3(0.75, 0.62, 1.0) * rays(q, uTime) * exp(-dq * 0.75) * 0.22 * g;
  col += vec3(0.60, 0.50, 1.0) * exp(-abs(q.y) * 22.0) * exp(-abs(q.x) * 0.9) * 0.16 * g;
  col += vec3(1.0, 0.9, 0.98) * uFlash * exp(-dq * dq * 0.45 / max(uFlash, 0.05)) * 0.85;
  col += vec3(0.55, 0.42, 1.0) * uFlash * exp(-dq * 0.45) * 0.25;

  // ---- finish: vignette, grain
  vec2 uv = px / uRes * 2.0 - 1.0;
  col *= 1.0 - 0.3 * pow(length(uv * vec2(0.85, 1.0)) * 0.75, 2.4);
  col += (hash12(px + fract(uTime) * 517.0) - 0.5) * 0.025;
  col *= uFade;
  outColor = vec4(clamp(col, 0.0, 1.0), 1.0);
}`;

// ---------------------------------------------------------------------------------------------
// the hands

interface FingerDef {
  mcp: V3;
  wrist: V3;
  len: [number, number, number];
  rad: [number, number, number, number];
  yaw: number;
}

const FINGERS: FingerDef[] = [
  { mcp: [0.93, 0.27, 0.0], wrist: [0.08, 0.15, 0], len: [0.44, 0.26, 0.21], rad: [0.088, 0.078, 0.07, 0.058], yaw: 0.06 },
  { mcp: [0.97, 0.09, 0.02], wrist: [0.08, 0.05, 0], len: [0.48, 0.3, 0.22], rad: [0.09, 0.08, 0.072, 0.06], yaw: 0.0 },
  { mcp: [0.93, -0.09, 0.0], wrist: [0.08, -0.05, 0], len: [0.45, 0.28, 0.21], rad: [0.085, 0.075, 0.068, 0.056], yaw: -0.07 },
  { mcp: [0.84, -0.25, -0.02], wrist: [0.08, -0.14, 0], len: [0.35, 0.21, 0.19], rad: [0.075, 0.066, 0.06, 0.05], yaw: -0.17 },
];
const THUMB = { cmc: [0.14, 0.24, -0.07] as V3, len: [0.38, 0.3, 0.25], rad: [0.11, 0.095, 0.085, 0.07], dir: [0.6, 0.66, -0.45] as V3 };

export interface HandPose {
  curls: [number, number, number][]; // per finger (index..pinky), per joint, radians towards the palm
  thumb: [number, number, number]; // 0..1, how far each thumb segment turns from its base direction towards the fingers
}

const add = (a: V3, b: V3): V3 => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
const sub = (a: V3, b: V3): V3 => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const mul = (a: V3, s: number): V3 => [a[0] * s, a[1] * s, a[2] * s];
const norm = (a: V3): V3 => mul(a, 1 / (Math.hypot(a[0], a[1], a[2]) || 1));
const cross = (a: V3, b: V3): V3 => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const lerp = (a: number, b: number, t: number) => a + (b - a) * t;
const clamp01 = (x: number) => Math.min(1, Math.max(0, x));
const smooth = (a: number, b: number, x: number) => {
  const t = clamp01((x - a) / (b - a));
  return t * t * (3 - 2 * t);
};

type Capsule = [V3, V3, number, number];

/** The hand in its own frame: wrist at the origin, fingers along +x, thumb towards +y, back of the hand +z. */
function handModel(machine: boolean, pose: HandPose): { caps: Capsule[]; indexTip: V3 } {
  const caps: Capsule[] = [];
  const gap = machine ? 0.022 : 0;
  let indexTip: V3 = [0, 0, 0];

  FINGERS.forEach((f, i) => {
    const fwd: V3 = [Math.cos(f.yaw), Math.sin(f.yaw), 0];
    let theta = 0;
    let p = f.mcp;
    // metacarpal: wrist to knuckle (thin separate ribs on the machine)
    caps.push([f.wrist, f.mcp, machine ? 0.085 : 0.1, machine ? 0.08 : f.rad[0]]);
    for (let j = 0; j < 3; j++) {
      theta += pose.curls[i][j];
      const dir: V3 = [fwd[0] * Math.cos(theta), fwd[1] * Math.cos(theta), -Math.sin(theta)];
      const q = add(p, mul(dir, f.len[j]));
      caps.push([add(p, mul(dir, gap)), sub(q, mul(dir, gap)), f.rad[j] * (machine ? 0.92 : 1), f.rad[j + 1] * (machine ? 0.92 : 1)]);
      p = q;
    }
    if (i === 0) indexTip = p;
  });

  // thumb
  {
    const base = norm(THUMB.dir);
    const target = norm([0.85, 0.08, -0.5]);
    let p = THUMB.cmc;
    for (let j = 0; j < 3; j++) {
      const s = pose.thumb[j];
      const dir = norm([lerp(base[0], target[0], s), lerp(base[1], target[1], s), lerp(base[2], target[2], s)]);
      const q = add(p, mul(dir, THUMB.len[j]));
      caps.push([add(p, mul(dir, gap)), sub(q, mul(dir, gap)), THUMB.rad[j] * (machine ? 0.9 : 1), THUMB.rad[j + 1] * (machine ? 0.9 : 1)]);
      p = q;
    }
  }

  const mcps = FINGERS.map((f) => f.mcp);
  if (machine) {
    caps.push([mcps[0], mcps[3], 0.07, 0.065]); // knuckle bar
    caps.push([[0.08, 0.17, 0], [0.08, -0.15, 0], 0.11, 0.11]); // wrist plate
    caps.push([[-0.02, 0, 0], [-0.02, 0, 0], 0.16, 0.16]); // wrist joint
    caps.push([[-0.22, 0, 0], [-2.8, 0, 0], 0.17, 0.24]); // forearm
    caps.push([[-0.3, 0.15, 0.12], [-2.6, 0.22, 0.16], 0.06, 0.075]); // piston
    caps.push([[0.3, 0.05, 0.07], [0.7, 0.05, 0.07], 0.05, 0.05]); // back plate ridge
  } else {
    caps.push([mcps[0], mcps[3], 0.085, 0.08]); // knuckles
    caps.push([[0.08, 0.17, 0], [0.08, -0.15, 0], 0.115, 0.11]); // heel of the hand
    caps.push([THUMB.cmc, [0.72, 0.2, -0.03], 0.1, 0.075]); // flesh between thumb and index
    caps.push([[0.12, -0.16, -0.02], [0.76, -0.21, -0.02], 0.095, 0.075]); // outer palm
    caps.push([[-0.02, 0, 0], [-2.8, 0, 0], 0.18, 0.26]); // forearm
    caps.push([[0.4, 0.0, -0.02], [0.55, 0.0, -0.02], 0.12, 0.11]); // palm centre
  }
  return { caps, indexTip };
}

interface HandFrame {
  machine: boolean;
  pose: HandPose;
  tip: V3; // where the index fingertip should be, world
  forward: [number, number]; // direction the hand points, in the screen plane
  roll: number; // how far the back of the hand turns from facing the viewer towards facing up
  mirror: boolean;
  scale: number;
}

/** Writes one hand's capsules into the uniform arrays and returns its bounding sphere. */
function placeHand(frame: HandFrame, a: Float32Array, b: Float32Array, offset: number): [number, number, number, number] {
  const { caps, indexTip } = handModel(frame.machine, frame.pose);
  const X = norm([frame.forward[0], frame.forward[1], 0]);
  let up: V3 = [-X[1], X[0], 0];
  if (up[1] < 0) up = mul(up, -1);
  const Z = norm(add(mul(up, Math.sin(frame.roll)), [0, 0, Math.cos(frame.roll)]));
  let Y = cross(Z, X);
  if (frame.mirror) Y = mul(Y, -1);
  const s = frame.scale;
  const toWorld = (p: V3): V3 => add(mul(X, p[0] * s), add(mul(Y, p[1] * s), mul(Z, p[2] * s)));
  const origin = sub(frame.tip, toWorld(indexTip));

  for (let i = 0; i < CAPS; i++) {
    const k = (offset + i) * 4;
    const c = caps[i];
    if (!c) {
      a[k + 3] = 0;
      continue;
    }
    const pa = add(origin, toWorld(c[0]));
    const pb = add(origin, toWorld(c[1]));
    a.set([pa[0], pa[1], pa[2], c[2] * s], k);
    b.set([pb[0], pb[1], pb[2], c[3] * s], k);
  }
  // bounding sphere around the hand and the part of the forearm that can be on screen
  const centre = add(origin, toWorld([0.1, 0, 0]));
  return [centre[0], centre[1], centre[2], 3.0 * s];
}

const MACHINE_POSE: HandPose = {
  curls: [
    [0.02, 0.1, 0.08],
    [0.12, 0.2, 0.14],
    [0.2, 0.26, 0.18],
    [0.3, 0.3, 0.2],
  ],
  thumb: [0.0, 0.2, 0.35],
};

const HUMAN_POSE: HandPose = {
  curls: [
    [-0.05, 0.06, 0.05],
    [0.36, 0.55, 0.34],
    [0.52, 0.64, 0.38],
    [0.66, 0.72, 0.4],
  ],
  thumb: [0.0, 0.4, 0.7],
};

function animatedPose(base: HandPose, t: number, reach: number, phase: number): HandPose {
  return {
    curls: base.curls.map((c, i) => {
      const breathe = 0.045 * Math.sin(t * 0.9 + i * 0.7 + phase);
      const r = i === 0 ? -0.12 * reach : 0;
      return [c[0] + breathe + r, c[1] + breathe * 1.2 + r * 0.6, c[2] + breathe] as [number, number, number];
    }),
    thumb: base.thumb,
  };
}

// ---------------------------------------------------------------------------------------------
// GL helpers

function compile(gl: WebGL2RenderingContext, type: number, src: string) {
  const s = gl.createShader(type)!;
  gl.shaderSource(s, src);
  gl.compileShader(s);
  if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) {
    const log = gl.getShaderInfoLog(s);
    gl.deleteShader(s);
    throw new Error(`shader: ${log}`);
  }
  return s;
}

function program(gl: WebGL2RenderingContext, frag: string) {
  const p = gl.createProgram()!;
  gl.attachShader(p, compile(gl, gl.VERTEX_SHADER, VERT));
  gl.attachShader(p, compile(gl, gl.FRAGMENT_SHADER, frag));
  gl.linkProgram(p);
  if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(`link: ${gl.getProgramInfoLog(p)}`);
  const uniforms = new Map<string, WebGLUniformLocation | null>();
  const u = (name: string) => {
    if (!uniforms.has(name)) uniforms.set(name, gl.getUniformLocation(p, name));
    return uniforms.get(name)!;
  };
  return { p, u };
}

// ---------------------------------------------------------------------------------------------

export interface HeroLayout {
  /** vertical position of the spark, -1 (bottom) .. 1 (top) */
  coreY: number;
}

export class HeroRenderer {
  readonly ok: boolean;
  private gl!: WebGL2RenderingContext;
  private hands!: ReturnType<typeof program>;
  private comp!: ReturnType<typeof program>;
  private vao!: WebGLVertexArrayObject;
  private fbo!: WebGLFramebuffer;
  private tex!: WebGLTexture;
  private grid: [number, number] = [0, 0];
  private size: [number, number] = [0, 0];
  private cell = 9;
  private dpr = 1;
  private raf = 0;
  private running = false;
  private start = performance.now();
  private last = performance.now();
  private slowFrames = 0;
  private a = new Float32Array(CAPS * 2 * 4);
  private b = new Float32Array(CAPS * 2 * 4);
  private progress = 0;
  private smoothProgress = 0;
  private pointer: [number, number] = [0, 0];
  private smoothPointer: [number, number] = [0, 0];
  private introStart = -1;
  private layout: HeroLayout = { coreY: -0.22 };

  constructor(private canvas: HTMLCanvasElement, private still = false) {
    const gl = canvas.getContext("webgl2", {
      antialias: false,
      alpha: false,
      depth: false,
      stencil: false,
      premultipliedAlpha: false,
      powerPreference: "high-performance",
    });
    if (!gl) {
      this.ok = false;
      return;
    }
    try {
      this.gl = gl;
      this.hands = program(gl, HANDS_FRAG);
      this.comp = program(gl, COMPOSITE_FRAG);
      this.vao = gl.createVertexArray()!;
      this.tex = gl.createTexture()!;
      this.fbo = gl.createFramebuffer()!;
      this.ok = true;
    } catch (err) {
      console.warn("hero scene unavailable", err);
      this.ok = false;
    }
  }

  setProgress(p: number) {
    this.progress = clamp01(p);
    if (this.still) this.frame();
  }

  setPointer(x: number, y: number) {
    this.pointer = [x, y];
  }

  setLayout(layout: HeroLayout) {
    this.layout = layout;
  }

  /** Resizes the drawing buffers to the canvas's CSS size. */
  resize() {
    if (!this.ok) return;
    const w = Math.max(1, this.canvas.clientWidth);
    const h = Math.max(1, this.canvas.clientHeight);
    if (!this.dpr || this.dpr > Math.min(window.devicePixelRatio || 1, 1.75)) this.dpr = Math.min(window.devicePixelRatio || 1, 1.75);
    const W = Math.round(w * this.dpr);
    const H = Math.round(h * this.dpr);
    this.cell = Math.max(4, Math.round((w < 700 ? 7 : 10) * this.dpr));
    if (W === this.size[0] && H === this.size[1] && this.grid[0] === Math.ceil(W / this.cell)) return;
    this.canvas.width = W;
    this.canvas.height = H;
    this.size = [W, H];
    this.grid = [Math.ceil(W / this.cell), Math.ceil(H / this.cell)];
    const gl = this.gl;
    gl.bindTexture(gl.TEXTURE_2D, this.tex);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, this.grid[0], this.grid[1], 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.bindFramebuffer(gl.FRAMEBUFFER, this.fbo);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, this.tex, 0);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    if (this.still) this.frame();
  }

  play() {
    if (!this.ok || this.running) return;
    this.running = true;
    if (this.introStart < 0) this.introStart = performance.now();
    this.last = performance.now();
    const loop = () => {
      if (!this.running) return;
      this.frame();
      this.raf = requestAnimationFrame(loop);
    };
    this.raf = requestAnimationFrame(loop);
  }

  pause() {
    this.running = false;
    cancelAnimationFrame(this.raf);
  }

  dispose() {
    this.pause();
    if (!this.ok) return;
    const gl = this.gl;
    gl.deleteProgram(this.hands.p);
    gl.deleteProgram(this.comp.p);
    gl.deleteTexture(this.tex);
    gl.deleteFramebuffer(this.fbo);
    gl.deleteVertexArray(this.vao);
  }

  /** Renders one frame. */
  frame() {
    if (!this.ok || !this.size[0]) return;
    const now = performance.now();
    const dt = now - this.last;
    this.last = now;
    this.adapt(dt);

    const t = this.still ? 4 : (now - this.start) / 1000;
    const intro = this.still ? 1 : this.introStart < 0 ? 0 : clamp01((now - this.introStart) / 2600);
    const introEase = 1 - Math.pow(1 - intro, 4);
    const follow = this.still ? 1 : 1 - Math.exp(-dt / 120);
    this.smoothProgress += (this.progress - this.smoothProgress) * follow;
    this.smoothPointer[0] += (this.pointer[0] - this.smoothPointer[0]) * (this.still ? 1 : 1 - Math.exp(-dt / 260));
    this.smoothPointer[1] += (this.pointer[1] - this.smoothPointer[1]) * (this.still ? 1 : 1 - Math.exp(-dt / 260));
    const p = this.smoothProgress;
    const [px, py] = this.smoothPointer;

    const [W, H] = this.size;
    const aspect = W / H;
    const halfW = aspect * HALF_H;
    const reach = smooth(0, 0.55, p);
    const flash = smooth(0.5, 0.6, p) * (1 - smooth(0.6, 0.82, p));
    const dissolve = smooth(0.56, 0.95, p);
    const fade = 1 - 0.45 * smooth(0.8, 1, p);
    const narrow = clamp01((aspect - 0.5) / 1.1); // 0 on a phone held upright, 1 on a wide screen
    const scale = lerp(0.78, 1.32, narrow);
    const core: V3 = [0, this.layout.coreY * HALF_H, 0];
    const gap = lerp(lerp(0.62, 1.02, narrow), lerp(0.5, 0.8, narrow), reach) + (1 - introEase) * Math.max(halfW, HALF_H) * 0.9;
    const bob = Math.sin(t * 0.6) * 0.035;

    // on a wide screen the hands come in from the sides; held upright, from the top-left and bottom-right
    const machineAngle = lerp(-0.95, -0.2, narrow);
    const humanAngle = lerp(0.95, 0.16, narrow);
    const machineFwd: [number, number] = [Math.cos(machineAngle), Math.sin(machineAngle)];
    const humanFwd: [number, number] = [-Math.cos(humanAngle), Math.sin(humanAngle)];
    const machineTip: V3 = [core[0] - machineFwd[0] * gap, core[1] - machineFwd[1] * gap + 0.06 + bob, 0.05];
    const humanTip: V3 = [core[0] - humanFwd[0] * gap, core[1] - humanFwd[1] * gap - 0.1 - bob, 0.05];

    const bound0 = placeHand(
      { machine: true, pose: animatedPose(MACHINE_POSE, t, reach, 0), tip: machineTip, forward: machineFwd, roll: 1.05, mirror: false, scale },
      this.a,
      this.b,
      0,
    );
    const bound1 = placeHand(
      { machine: false, pose: animatedPose(HUMAN_POSE, t, reach, 1.7), tip: humanTip, forward: humanFwd, roll: 0.9, mirror: true, scale },
      this.a,
      this.b,
      CAPS,
    );

    const coreGlow = (0.82 + 0.08 * Math.sin(t * 1.7) + reach * 0.4 + flash * 0.7) * introEase;
    const coreScale = (0.35 + 0.65 * introEase) * (1 + reach * 0.15 + flash * 0.3) * (1 - dissolve * 0.45);
    const vox = 0.125 * lerp(0.5, 1.0, narrow) * coreScale;
    const yaw = t * (0.32 + reach * 0.9) + px * 0.5 + p * 3.0;
    const pitch = 0.62 + py * 0.3 + Math.sin(t * 0.4) * 0.08;
    const roll = 0.18 + Math.sin(t * 0.3) * 0.05;
    const rot = rotation(yaw, pitch, roll);

    const coreScreen: [number, number] = [((core[0] / halfW) * 0.5 + 0.5) * W, ((core[1] / HALF_H) * 0.5 + 0.5) * H];
    const coreRadius = ((4.5 * vox) / (2 * HALF_H)) * H * 1.15 + 1;
    const camShift: [number, number] = [px * 0.35, py * 0.22];

    const gl = this.gl;
    gl.bindVertexArray(this.vao);

    // pass 1: hands -> cell texture
    gl.bindFramebuffer(gl.FRAMEBUFFER, this.fbo);
    gl.viewport(0, 0, this.grid[0], this.grid[1]);
    gl.useProgram(this.hands.p);
    const hu = this.hands.u;
    gl.uniform2f(hu("uRes"), W, H);
    gl.uniform1f(hu("uAspect"), aspect);
    gl.uniform2f(hu("uCamShift"), camShift[0], camShift[1]);
    gl.uniform1f(hu("uCell"), this.cell);
    gl.uniform4fv(hu("uA"), this.a);
    gl.uniform4fv(hu("uB"), this.b);
    gl.uniform4fv(hu("uBound"), new Float32Array([...bound0, ...bound1]));
    gl.uniform3f(hu("uCore"), core[0], core[1], core[2]);
    gl.uniform1f(hu("uCoreGlow"), coreGlow);
    gl.drawArrays(gl.TRIANGLES, 0, 3);

    // pass 2: composite
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.viewport(0, 0, W, H);
    gl.useProgram(this.comp.p);
    const cu = this.comp.u;
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, this.tex);
    gl.uniform1i(cu("uHands"), 0);
    gl.uniform2f(cu("uRes"), W, H);
    gl.uniform1f(cu("uAspect"), aspect);
    gl.uniform2f(cu("uCamShift"), camShift[0], camShift[1]);
    gl.uniform1f(cu("uCell"), this.cell);
    gl.uniform2i(cu("uGrid"), this.grid[0], this.grid[1]);
    gl.uniform1f(cu("uTime"), t);
    gl.uniform1f(cu("uIntro"), intro);
    gl.uniform1f(cu("uDissolve"), dissolve);
    gl.uniform1f(cu("uFlash"), flash);
    gl.uniform1f(cu("uFade"), fade);
    gl.uniformMatrix3fv(cu("uCoreRot"), false, rot);
    gl.uniform3f(cu("uCorePos"), core[0], core[1], core[2]);
    gl.uniform1f(cu("uVox"), vox);
    gl.uniform1f(cu("uCoreGlow"), coreGlow);
    gl.uniform2f(cu("uCoreScreen"), coreScreen[0], coreScreen[1]);
    gl.uniform1f(cu("uCoreRadius"), coreRadius);
    gl.uniform1f(cu("uCoreScale"), Math.min(1.4, coreScale));
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }

  /** Lowers the resolution on a slow GPU. */
  private adapt(dt: number) {
    if (this.still || dt > 250) return;
    this.slowFrames = dt > 26 ? this.slowFrames + 1 : Math.max(0, this.slowFrames - 1);
    if (this.slowFrames > 45 && this.dpr > 1) {
      this.slowFrames = 0;
      this.dpr = Math.max(1, this.dpr - 0.35);
      this.size = [0, 0];
      this.resize();
    }
  }
}

/** Column-major rotation matrix: yaw about y, then pitch about x, then roll about z. */
function rotation(yaw: number, pitch: number, roll: number): Float32Array {
  const cy = Math.cos(yaw), sy = Math.sin(yaw);
  const cx = Math.cos(pitch), sx = Math.sin(pitch);
  const cz = Math.cos(roll), sz = Math.sin(roll);
  // R = Rz * Rx * Ry
  const ry = [cy, 0, -sy, 0, 1, 0, sy, 0, cy];
  const rx = [1, 0, 0, 0, cx, sx, 0, -sx, cx];
  const rz = [cz, sz, 0, -sz, cz, 0, 0, 0, 1];
  return new Float32Array(mat3mul(rz, mat3mul(rx, ry)));
}

function mat3mul(a: number[], b: number[]): number[] {
  const o = new Array(9).fill(0);
  for (let c = 0; c < 3; c++)
    for (let r = 0; r < 3; r++) o[c * 3 + r] = a[r] * b[c * 3] + a[3 + r] * b[c * 3 + 1] + a[6 + r] * b[c * 3 + 2];
  return o;
}
