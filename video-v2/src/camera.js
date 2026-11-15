// Deterministyczny system kamery: wielopunktowe ścieżki splajnowe, zoomy FOV i płynne przeloty między scenami.
import * as THREE from 'three'

export const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x))
export const smooth = (x) => {
  const t = clamp(x)
  return t * t * (3 - 2 * t)
}
export const easeOutCubic = (x) => 1 - Math.pow(1 - clamp(x), 3)
export const easeInOutCubic = (x) => (x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2)
export const lerp = (a, b, k) => a + (b - a) * k

function poseToVectors(kf) {
  // kf: { tx, ty, tz, dist, yaw, pitch, fov, shift }
  const y = (kf.yaw * Math.PI) / 180
  const p = (kf.pitch * Math.PI) / 180
  const tgt = new THREE.Vector3(kf.tx, kf.ty ?? 0, kf.tz)
  const pos = tgt.clone().add(
    new THREE.Vector3(
      kf.dist * Math.sin(y) * Math.cos(p),
      kf.dist * Math.sin(p),
      kf.dist * Math.cos(y) * Math.cos(p)
    )
  )
  return { pos, tgt, fov: kf.fov ?? 36, shift: kf.shift ?? 0 }
}

function catmullScalar(p0, p1, p2, p3, t) {
  const t2 = t * t
  const t3 = t2 * t
  return (
    0.5 *
    (2 * p1 +
      (-p0 + p2) * t +
      (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 +
      (-p0 + 3 * p1 - 3 * p2 + p3) * t3)
  )
}

/** Ewaluuje stan kamery dla znormalizowanego czasu sceny p ∈ [0, 1] z wielopunktowej listy klatek kluczowych. */
export function evalCameraTrack(keyframes, p) {
  if (!keyframes || keyframes.length === 0) {
    throw new Error('Brak klatek kluczowych kamery.')
  }
  const x = clamp(p)
  if (keyframes.length === 1) return poseToVectors(keyframes[0])

  const first = keyframes[0]
  const last = keyframes[keyframes.length - 1]
  if (x <= first.t) return poseToVectors(first)
  if (x >= last.t) return poseToVectors(last)

  let idx = 0
  while (idx < keyframes.length - 2 && x > keyframes[idx + 1].t) idx++

  const k0 = keyframes[Math.max(0, idx - 1)]
  const k1 = keyframes[idx]
  const k2 = keyframes[idx + 1]
  const k3 = keyframes[Math.min(keyframes.length - 1, idx + 2)]

  const span = Math.max(1e-6, k2.t - k1.t)
  const localT = smooth((x - k1.t) / span)

  const interp = {
    tx: catmullScalar(k0.tx, k1.tx, k2.tx, k3.tx, localT),
    ty: catmullScalar(k0.ty ?? 0, k1.ty ?? 0, k2.ty ?? 0, k3.ty ?? 0, localT),
    tz: catmullScalar(k0.tz, k1.tz, k2.tz, k3.tz, localT),
    dist: catmullScalar(k0.dist, k1.dist, k2.dist, k3.dist, localT),
    yaw: catmullScalar(k0.yaw, k1.yaw, k2.yaw, k3.yaw, localT),
    pitch: catmullScalar(k0.pitch, k1.pitch, k2.pitch, k3.pitch, localT),
    fov: catmullScalar(k0.fov ?? 36, k1.fov ?? 36, k2.fov ?? 36, k3.fov ?? 36, localT),
    shift: catmullScalar(k0.shift ?? 0, k1.shift ?? 0, k2.shift ?? 0, k3.shift ?? 0, localT),
  }
  return poseToVectors(interp)
}

/** Łączy przelot między końcem poprzedniej sceny a początkiem bieżącej po paraboli powietrznej. */
export function applyCameraPose(camera, scenes, idx, p, localTime, width, height) {
  const sc = scenes[idx]
  let pose = evalCameraTrack(sc.cam, p)

  if (idx > 0 && sc.transition === 'swoop') {
    const blendDur = 1.8
    const k = clamp(localTime / blendDur)
    if (k < 1) {
      const prevEnd = evalCameraTrack(scenes[idx - 1].cam, 1)
      const ee = easeInOutCubic(k)
      const distJump = prevEnd.pos.distanceTo(pose.pos)
      const lift = Math.sin(Math.PI * ee) * Math.min(90, distJump * 0.18)
      pose = {
        pos: prevEnd.pos.clone().lerp(pose.pos, ee).add(new THREE.Vector3(0, lift, 0)),
        tgt: prevEnd.tgt.clone().lerp(pose.tgt, ee),
        fov: lerp(prevEnd.fov, pose.fov, ee) + Math.sin(Math.PI * ee) * 3.5,
        shift: lerp(prevEnd.shift, pose.shift, ee),
      }
    }
  }

  camera.fov = pose.fov
  camera.position.copy(pose.pos)
  camera.lookAt(pose.tgt)
  camera.setViewOffset(width, height, -pose.shift, 24, width, height)
  camera.updateProjectionMatrix()
  camera.updateMatrixWorld()
}

export function projectToScreen(vec3, camera, width, height) {
  const q = (Array.isArray(vec3) ? new THREE.Vector3(vec3[0], vec3[1], vec3[2]) : vec3.clone()).project(camera)
  return {
    x: (q.x * 0.5 + 0.5) * width,
    y: (-q.y * 0.5 + 0.5) * height,
    z: q.z,
  }
}

/** Wybiera aktywny napis dla czasu ct bez opóźnień zmiany kwestii ani migotania w krótkich pauzach. */
export function pickActiveCaption(captions, ct) {
  for (let i = 0; i < captions.length; i++) {
    const c = captions[i]
    const prev = captions[i - 1]
    const next = captions[i + 1]
    const bridgePrev = Boolean(prev && c.a - prev.b <= 0.48)
    const bridgeNext = Boolean(next && next.a - c.b <= 0.48)
    const winStart = c.a - 0.04
    const winEnd = bridgeNext ? next.a - 0.04 : c.b + 0.14
    if (ct >= winStart && ct < winEnd) {
      const fadeIn = bridgePrev ? 1 : clamp((ct - winStart) / 0.16)
      const fadeOut = bridgeNext ? 1 : clamp((winEnd - ct) / 0.16)
      return { text: c.text, opacity: Math.min(fadeIn, fadeOut) }
    }
  }
  return null
}
