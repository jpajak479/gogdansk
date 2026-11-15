// Prawdziwy Gdańsk na makiecie: obrysy budynków i wód z OpenStreetMap, modele charakterystycznych obiektów
// postawione na ich rzeczywistych obrysach oraz podpisy mijanych miejsc (dane: data/buildings.json).
import * as THREE from 'three'
import { mergeGeometries } from '/node_modules/three/examples/jsm/utils/BufferGeometryUtils.js'

const C = {
  brick: 0xc46b50,
  brickDark: 0xa9553f,
  tile: 0x9c4f3a,
  copper: 0x5f9a7e,
  copperDark: 0x3d5a4a,
  stone: 0xe6d9b8,
  white: 0xf3f0e6,
  rust: 0xa8532f,
  timber: 0x45372c,
  steel: 0x5d6a73,
  glass: 0x7fa597,
  amber: 0xd69a4e,
  grass: 0x6f9a5c,
  gold: 0xd4a536,
  dark: 0x2d302c,
}

const PALETTE = {
  r: [0xe9eee3, 0xdde5d2, 0xf2efe6, 0xd0dbc3, 0xe7dfd0, 0xf6f4ec],
  // Pastelowe kamienice Głównego Miasta (Długa, Długi Targ, Mariacka)
  o: [0xe8c9a0, 0xd9a38a, 0xc7d6c0, 0xb9cbd6, 0xe6dcc0, 0xd8b48a, 0xcf8f7a, 0xa9c2b0, 0xf0e2c4],
  b: [0xc46b50, 0xb85f45, 0xc97a5c],
  i: [0xd7d9cf, 0xcfd3c8, 0xdcdad0],
  g: [0x9cb8ab, 0x8fae9f],
  s: [0xb5c6a4],
  w: [0xf3f1ea],
}
const ROOF = { o: [0xa45a43, 0x9c4f3a, 0xb0634a, 0x8f4a38], b: [0x9c4f3a, 0x8f4a38] }

function hash(i) {
  let x = (i + 1) * 2654435761
  x ^= x >>> 15
  x = Math.imul(x, 2246822519)
  x ^= x >>> 13
  return (x >>> 0) / 4294967296
}

const mat = (color) => new THREE.MeshLambertMaterial({ color })

/** Wspólny shader „wyrastania” zabudowy w intro (wysokość rośnie falą od punktu startu). */
function riseShader(uniforms) {
  return (shader) => {
    shader.uniforms.uRise = uniforms.uRise
    shader.uniforms.uOrigin = uniforms.uOrigin
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', '#include <common>\nuniform float uRise;\nuniform vec2 uOrigin;')
      .replace(
        '#include <begin_vertex>',
        `#include <begin_vertex>
        float rdD = min(0.65, distance(transformed.xz, uOrigin) / 950.0);
        float rdK = clamp((uRise - rdD) / (1.0 - rdD), 0.01, 1.0);
        rdK = 1.0 - pow(1.0 - rdK, 3.0);
        transformed.y = 0.1 + (transformed.y - 0.1) * rdK;`
      )
  }
}

function buildBuildings(list, uniforms) {
  const pos = []
  const nor = []
  const col = []
  const idx = []
  const cA = new THREE.Color()
  const cR = new THREE.Color()
  let n = 0
  const tri = (a, b, c, ny) => {
    // Kolejność wierzchołków zgodna z normalną (ściany zewnętrzne / dach do góry)
    const ax = pos[a * 3], ay = pos[a * 3 + 1], az = pos[a * 3 + 2]
    const e1 = [pos[b * 3] - ax, pos[b * 3 + 1] - ay, pos[b * 3 + 2] - az]
    const e2 = [pos[c * 3] - ax, pos[c * 3 + 1] - ay, pos[c * 3 + 2] - az]
    const cx = e1[1] * e2[2] - e1[2] * e2[1]
    const cy = e1[2] * e2[0] - e1[0] * e2[2]
    const cz = e1[0] * e2[1] - e1[1] * e2[0]
    const dot = cx * ny[0] + cy * ny[1] + cz * ny[2]
    if (dot >= 0) idx.push(a, b, c)
    else idx.push(a, c, b)
  }
  const vert = (x, y, z, nx, ny, nz, c) => {
    pos.push(x, y, z)
    nor.push(nx, ny, nz)
    col.push(c.r, c.g, c.b)
    return n++
  }

  list.forEach((b, i) => {
    const pal = PALETTE[b.c] || PALETTE.r
    cA.setHex(pal[Math.floor(hash(i) * pal.length)])
    const shade = 0.96 + hash(i + 7) * 0.06
    cA.multiplyScalar(shade)
    const roofPal = ROOF[b.c]
    if (roofPal) cR.setHex(roofPal[Math.floor(hash(i + 3) * roofPal.length)])
    else cR.copy(cA).multiplyScalar(1.04)
    const wall = cA.clone().multiplyScalar(0.94)
    const pts = b.p
    const h = b.h + 0.1
    const m = pts.length
    for (let k = 0; k < m; k++) {
      const [x0, z0] = pts[k]
      const [x1, z1] = pts[(k + 1) % m]
      const dx = x1 - x0
      const dz = z1 - z0
      const len = Math.hypot(dx, dz) || 1
      const nx = dz / len
      const nz = -dx / len
      const a = vert(x0, 0.1, z0, nx, 0, nz, wall)
      const bb = vert(x1, 0.1, z1, nx, 0, nz, wall)
      const c = vert(x1, h, z1, nx, 0, nz, wall)
      const d = vert(x0, h, z0, nx, 0, nz, wall)
      tri(a, d, c, [nx, 0, nz])
      tri(a, c, bb, [nx, 0, nz])
    }
    const contour = pts.map(([x, z]) => new THREE.Vector2(x, z))
    const tris = THREE.ShapeUtils.triangulateShape(contour, [])
    const base = n
    for (const [x, z] of pts) vert(x, h, z, 0, 1, 0, cR)
    for (const [a, bb, c] of tris) tri(base + a, base + bb, base + c, [0, 1, 0])
  })

  const geo = new THREE.BufferGeometry()
  geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3))
  geo.setAttribute('normal', new THREE.Float32BufferAttribute(nor, 3))
  geo.setAttribute('color', new THREE.Float32BufferAttribute(col, 3))
  geo.setIndex(idx)
  geo.computeBoundingSphere()
  const material = new THREE.MeshLambertMaterial({ vertexColors: true })
  material.onBeforeCompile = riseShader(uniforms)
  const mesh = new THREE.Mesh(geo, material)
  const depth = new THREE.MeshDepthMaterial({ depthPacking: THREE.RGBADepthPacking })
  depth.onBeforeCompile = riseShader(uniforms)
  mesh.customDepthMaterial = depth
  mesh.castShadow = true
  mesh.receiveShadow = true
  return mesh
}

function buildWater(water) {
  const geos = []
  for (const w of water) {
    const sh = new THREE.Shape(w.o.map(([x, z]) => new THREE.Vector2(x, -z)))
    for (const h of w.h) sh.holes.push(new THREE.Path(h.map(([x, z]) => new THREE.Vector2(x, -z))))
    geos.push(new THREE.ShapeGeometry(sh))
  }
  if (!geos.length) return null
  const g = mergeGeometries(geos)
  const mesh = new THREE.Mesh(g, new THREE.MeshLambertMaterial({ color: 0xb9d7d0 }))
  mesh.rotation.x = -Math.PI / 2
  mesh.position.y = 0.11
  mesh.receiveShadow = true
  return mesh
}

// ---------- pomocnicze bryły ----------

/** Prostokąt opisujący obrys (PCA): środek, oś główna u, długość L i szerokość W. */
function obb(pts) {
  const n = pts.length
  const cx = pts.reduce((s, p) => s + p[0], 0) / n
  const cz = pts.reduce((s, p) => s + p[1], 0) / n
  let sxx = 0, szz = 0, sxz = 0
  for (const [x, z] of pts) {
    sxx += (x - cx) ** 2
    szz += (z - cz) ** 2
    sxz += (x - cx) * (z - cz)
  }
  const a = 0.5 * Math.atan2(2 * sxz, sxx - szz)
  const u = [Math.cos(a), Math.sin(a)]
  const w = [-u[1], u[0]]
  let minU = Infinity, maxU = -Infinity, minW = Infinity, maxW = -Infinity
  for (const [x, z] of pts) {
    const pu = (x - cx) * u[0] + (z - cz) * u[1]
    const pw = (x - cx) * w[0] + (z - cz) * w[1]
    minU = Math.min(minU, pu); maxU = Math.max(maxU, pu)
    minW = Math.min(minW, pw); maxW = Math.max(maxW, pw)
  }
  const mu = (minU + maxU) / 2
  const mw = (minW + maxW) / 2
  return {
    cx: cx + u[0] * mu + w[0] * mw,
    cz: cz + u[1] * mu + w[1] * mw,
    u, w,
    L: maxU - minU,
    W: maxW - minW,
    rotY: -a,
  }
}

/** Punkt obrysu przesunięty od środka o (along * L/2) wzdłuż osi u i (across * W/2) w poprzek. */
function at(o, along, across = 0) {
  return [
    o.cx + o.u[0] * along * o.L * 0.5 + o.w[0] * across * o.W * 0.5,
    o.cz + o.u[1] * along * o.L * 0.5 + o.w[1] * across * o.W * 0.5,
  ]
}

/** Znak osi u wskazujący zachód (mniejsze x) albo południe (większe z). */
const westSign = (o) => (o.u[0] >= 0 ? -1 : 1)
const southSign = (o) => (o.u[1] >= 0 ? 1 : -1)

function extrude(pts, h, color, y0 = 0.1, scale = 1, center = null) {
  const c = center || [pts.reduce((s, p) => s + p[0], 0) / pts.length, pts.reduce((s, p) => s + p[1], 0) / pts.length]
  const sh = new THREE.Shape(pts.map(([x, z]) => new THREE.Vector2(c[0] + (x - c[0]) * scale, -(c[1] + (z - c[1]) * scale))))
  const g = new THREE.ExtrudeGeometry(sh, { depth: h, bevelEnabled: false })
  g.rotateX(-Math.PI / 2)
  g.translate(0, y0, 0)
  const m = new THREE.Mesh(g, mat(color))
  m.castShadow = true
  m.receiveShadow = true
  return m
}

function ringExtrude(pts, inner, h, color, y0 = 0.1) {
  const c = [pts.reduce((s, p) => s + p[0], 0) / pts.length, pts.reduce((s, p) => s + p[1], 0) / pts.length]
  const sh = new THREE.Shape(pts.map(([x, z]) => new THREE.Vector2(x, -z)))
  sh.holes.push(new THREE.Path(pts.map(([x, z]) => new THREE.Vector2(c[0] + (x - c[0]) * inner, -(c[1] + (z - c[1]) * inner)))))
  const g = new THREE.ExtrudeGeometry(sh, { depth: h, bevelEnabled: false })
  g.rotateX(-Math.PI / 2)
  g.translate(0, y0, 0)
  const m = new THREE.Mesh(g, mat(color))
  m.castShadow = true
  return m
}

function box(w, h, d, color, x, y, z, rotY = 0) {
  const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), mat(color))
  m.position.set(x, y + h / 2, z)
  m.rotation.y = rotY
  m.castShadow = true
  m.receiveShadow = true
  return m
}

function cone(r, h, color, x, y, z, sides = 8, rotY = 0) {
  const m = new THREE.Mesh(new THREE.ConeGeometry(r, h, sides), mat(color))
  m.position.set(x, y + h / 2, z)
  m.rotation.y = rotY
  m.castShadow = true
  return m
}

function cyl(rt, rb, h, color, x, y, z, sides = 12) {
  const m = new THREE.Mesh(new THREE.CylinderGeometry(rt, rb, h, sides), mat(color))
  m.position.set(x, y + h / 2, z)
  m.castShadow = true
  return m
}

/** Dach dwuspadowy (pryzmat) wzdłuż osi obrysu. */
function gable(o, L, W, H, color, y0, along = 0, across = 0, perpendicular = false) {
  const sh = new THREE.Shape([new THREE.Vector2(-W / 2, 0), new THREE.Vector2(W / 2, 0), new THREE.Vector2(0, H)])
  const g = new THREE.ExtrudeGeometry(sh, { depth: L, bevelEnabled: false })
  g.translate(0, 0, -L / 2)
  g.rotateY(Math.PI / 2)
  const m = new THREE.Mesh(g, mat(color))
  const [x, z] = at(o, along, across)
  m.position.set(x, y0, z)
  m.rotation.y = o.rotY + (perpendicular ? Math.PI / 2 : 0)
  m.castShadow = true
  return m
}

/** Wieża z hełmem: trzon, opcjonalne narożne wieżyczki i wielostopniowy hełm. */
function tower(grp, x, z, s, h, color, helm) {
  grp.add(box(s, h, s, color, x, 0.1, z))
  let y = h + 0.1
  if (helm.corners) {
    for (const [dx, dz] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) {
      grp.add(cone(s * 0.14, helm.corners, C.copper, x + dx * s * 0.42, y, z + dz * s * 0.42, 6))
    }
  }
  for (const st of helm.stages) {
    if (st.t === 'cyl') grp.add(cyl(st.r, st.r, st.h, st.c ?? C.copper, x, y, z, 8))
    if (st.t === 'cone') grp.add(cone(st.r, st.h, st.c ?? C.copper, x, y, z, st.s ?? 8, Math.PI / 8))
    if (st.t === 'bulb') {
      const b = new THREE.Mesh(new THREE.SphereGeometry(st.r, 12, 10), mat(st.c ?? C.copper))
      b.scale.y = st.h / (2 * st.r)
      b.position.set(x, y + st.h / 2, z)
      b.castShadow = true
      grp.add(b)
    }
    if (st.t === 'box') grp.add(box(st.r, st.h, st.r, st.c ?? color, x, y, z))
    if (st.t === 'ball') {
      const b = new THREE.Mesh(new THREE.SphereGeometry(st.r, 10, 8), new THREE.MeshLambertMaterial({ color: st.c ?? C.gold }))
      b.position.set(x, y + st.r, z)
      grp.add(b)
    }
    y += st.h
  }
  return y
}

// ---------- modele obiektów ----------

function addModels(scene, lm, proj) {
  const grp = new THREE.Group()
  const tops = {}
  const has = (k) => lm[k] && lm[k].pts && lm[k].pts.length >= 3

  // Bazylika Mariacka: ceglany kościół halowy, masywna wieża z płaskim zwieńczeniem, smukłe wieżyczki szczytów
  if (has('mariacka')) {
    const p = lm.mariacka.pts
    const o = obb(p)
    grp.add(extrude(p, 5.4, C.brick))
    grp.add(gable(o, o.L * 0.96, Math.min(o.W, 4.2), 2.8, C.tile, 5.5))
    grp.add(gable(o, Math.min(o.W, 6.4), 2.8, 2.5, C.tile, 5.5, 0.18, 0, true))
    const ws = westSign(o)
    const [tx, tz] = at(o, ws * 0.86)
    const top = tower(grp, tx, tz, 2.6, 14.4, C.brickDark, {
      stages: [
        { t: 'box', r: 2.75, h: 0.35, c: C.brick },
        { t: 'cyl', r: 0.32, h: 0.9 },
        { t: 'cone', r: 0.42, h: 1.2 },
      ],
    })
    for (const al of [-ws * 0.98, 0.18]) {
      for (const ac of [-1, 1]) {
        const [x, z] = al === 0.18 ? at(o, 0.18, ac * 0.98) : at(o, al, ac * 0.55)
        grp.add(cone(0.22, 3.2, C.copper, x, 5.5, z, 6))
      }
    }
    tops.mariacka = [tx, top, tz]
  }

  // Ratusz Głównego Miasta: ceglana bryła, smukła wieża z narożnymi wieżyczkami i wielostopniowym miedzianym hełmem
  if (has('ratusz_gm')) {
    const p = lm.ratusz_gm.pts
    const o = obb(p)
    grp.add(extrude(p, 4.2, C.brick))
    grp.add(gable(o, o.L * 0.9, o.W * 0.9, 1.6, C.tile, 4.3))
    const [tx, tz] = at(o, westSign(o) * 0.7)
    const top = tower(grp, tx, tz, 1.7, 11.6, C.brickDark, {
      corners: 1.5,
      stages: [
        { t: 'cyl', r: 0.72, h: 1.3 },
        { t: 'bulb', r: 0.8, h: 1.3 },
        { t: 'cyl', r: 0.42, h: 1.0 },
        { t: 'cone', r: 0.46, h: 2.2 },
        { t: 'ball', r: 0.22, h: 0.44, c: C.gold },
      ],
    })
    tops.ratusz_gm = [tx, top, tz]
  }

  // Dwór Artusa z jasną fasadą i Fontanna Neptuna przed nim na Długim Targu
  if (has('dwor_artusa')) {
    const p = lm.dwor_artusa.pts
    const o = obb(p)
    grp.add(extrude(p, 4.0, C.white))
    grp.add(gable(o, o.L * 0.95, o.W * 0.95, 1.4, C.tile, 4.1))
    const c = lm.dwor_artusa.c
    grp.add(cyl(0.75, 0.8, 0.35, C.stone, c[0] - 0.6, 0.1, c[1] + 4.2, 16))
    grp.add(cyl(0.08, 0.12, 1.3, C.copperDark, c[0] - 0.6, 0.45, c[1] + 4.2, 6))
    tops.dwor_artusa = [c[0], 5.6, c[1]]
  }

  // Złota Brama (piaskowiec z attyką), Brama Wyżynna, Katownia i Wieża Więzienna ze spiczastym hełmem
  if (has('zlota_brama')) {
    const p = lm.zlota_brama.pts
    grp.add(extrude(p, 3.4, 0xe2cfa0))
    grp.add(extrude(p, 0.4, 0xd7c08e, 3.5, 1.04))
    for (let i = 0; i < 4; i++) {
      const o = obb(p)
      const [x, z] = at(o, -0.75 + i * 0.5, 0)
      grp.add(cyl(0.12, 0.14, 0.7, C.stone, x, 3.9, z, 6))
    }
    tops.zlota_brama = [lm.zlota_brama.c[0], 4.8, lm.zlota_brama.c[1]]
  }
  if (has('brama_wyzynna')) {
    const p = lm.brama_wyzynna.pts
    grp.add(extrude(p, 2.6, 0xeeeae0))
    grp.add(extrude(p, 0.35, 0xd9d4c4, 2.7, 1.02))
    tops.brama_wyzynna = [lm.brama_wyzynna.c[0], 3.6, lm.brama_wyzynna.c[1]]
  }
  if (has('katownia')) {
    const p = lm.katownia.pts
    const o = obb(p)
    grp.add(extrude(p, 3.8, C.brick))
    grp.add(gable(o, o.L * 0.95, o.W * 0.95, 2.2, C.tile, 3.9))
  }
  if (has('baszta_lazienna')) {
    const c = lm.baszta_lazienna.c
    grp.add(extrude(lm.baszta_lazienna.pts, 5.6, C.brickDark))
    grp.add(cone(1.1, 3.6, C.copperDark, c[0], 5.7, c[1], 8))
    tops.baszta_lazienna = [c[0], 9.8, c[1]]
  }

  // Zielona Brama: ceglano-kamienna, z niderlandzkimi szczytami i wieżyczkami
  if (has('zielona_brama')) {
    const p = lm.zielona_brama.pts
    const o = obb(p)
    grp.add(extrude(p, 3.8, 0xb85e47))
    for (let i = 0; i < 4; i++) {
      grp.add(gable(o, o.W * 0.92, o.L * 0.22, 1.6, C.tile, 3.9, -0.75 + i * 0.5, 0, true))
    }
    for (const al of [-0.95, 0.95]) {
      const [x, z] = at(o, al, 0.95)
      grp.add(cone(0.22, 2.2, C.copper, x, 3.9, z, 6))
    }
    tops.zielona_brama = [lm.zielona_brama.c[0], 6.2, lm.zielona_brama.c[1]]
  }

  // Żuraw: dwie masywne ceglane baszty i ciemna drewniana konstrukcja dźwigu wysunięta nad Motławę
  if (has('zuraw')) {
    const p = lm.zuraw.pts
    const o = obb(p)
    for (const al of [-0.62, 0.62]) {
      const [x, z] = at(o, al, -0.2)
      grp.add(cyl(1.25, 1.35, 4.6, C.brick, x, 0.1, z, 16))
      grp.add(cone(1.32, 1.0, C.tile, x, 4.7, z, 16))
    }
    const east = o.w[0] >= 0 ? 1 : -1
    const [mx, mz] = at(o, 0, east * 0.35)
    const timber = box(o.L * 0.42, 4.2, o.W * 0.95, C.timber, mx, 2.6, mz, o.rotY)
    grp.add(timber)
    grp.add(gable({ ...o, cx: mx, cz: mz }, o.W * 1.05, o.L * 0.46, 2.3, 0x3a2d24, 6.8, 0, 0, true))
    const [hx, hz] = at(o, 0, east * 1.15)
    grp.add(box(o.L * 0.24, 1.6, 0.9, C.timber, hx, 5.0, hz, o.rotY))
    tops.zuraw = [mx, 9.3, mz]
  }

  // Kościół św. Katarzyny (barokowy hełm z karylionem), Wielki Młyn (ogromny stromy dach), św. Brygidy, Hala Targowa
  if (has('katarzyna')) {
    const p = lm.katarzyna.pts
    const o = obb(p)
    grp.add(extrude(p, 4.0, C.brick))
    grp.add(gable(o, o.L * 0.92, Math.min(o.W, 3.4), 2.2, C.tile, 4.1))
    const [tx, tz] = at(o, westSign(o) * 0.85)
    const top = tower(grp, tx, tz, 1.5, 8.6, C.brickDark, {
      stages: [
        { t: 'bulb', r: 0.85, h: 1.4 },
        { t: 'cyl', r: 0.38, h: 0.9 },
        { t: 'bulb', r: 0.42, h: 0.7 },
        { t: 'cone', r: 0.2, h: 1.2 },
      ],
    })
    tops.katarzyna = [tx, top, tz]
  }
  if (has('wielki_mlyn')) {
    const p = lm.wielki_mlyn.pts
    const o = obb(p)
    grp.add(extrude(p, 2.4, C.brick))
    grp.add(gable(o, o.L * 0.98, o.W * 0.98, 4.2, C.tile, 2.5))
    tops.wielki_mlyn = [lm.wielki_mlyn.c[0], 7.2, lm.wielki_mlyn.c[1]]
  }
  if (has('brygida')) {
    const p = lm.brygida.pts
    const o = obb(p)
    grp.add(extrude(p, 4.2, C.brick))
    grp.add(gable(o, o.L * 0.92, Math.min(o.W, 3.6), 2.0, C.tile, 4.3))
    const [tx, tz] = at(o, westSign(o) * 0.85)
    const top = tower(grp, tx, tz, 1.6, 8.0, C.brickDark, {
      stages: [{ t: 'box', r: 1.0, h: 0.8 }, { t: 'cone', r: 0.5, h: 1.8 }],
    })
    tops.brygida = [tx, top, tz]
  }
  if (has('hala_targowa')) {
    const p = lm.hala_targowa.pts
    const o = obb(p)
    grp.add(extrude(p, 2.8, C.brick))
    grp.add(gable(o, o.L * 0.96, o.W * 0.96, 1.8, 0x5b6460, 2.9))
    for (const [al, ac] of [[-0.95, -0.95], [0.95, -0.95], [0.95, 0.95], [-0.95, 0.95]]) {
      const [x, z] = at(o, al, ac)
      grp.add(cone(0.28, 2.0, C.copper, x, 2.9, z, 6))
    }
    tops.hala_targowa = [lm.hala_targowa.c[0], 5.6, lm.hala_targowa.c[1]]
  }

  // Teatr Szekspirowski: ciemna bryła z otwieranym dachem (dwa skrzydła)
  if (has('teatr_szekspirowski')) {
    const p = lm.teatr_szekspirowski.pts
    const o = obb(p)
    grp.add(extrude(p, 5.0, C.dark))
    for (const s of [-1, 1]) {
      const [x, z] = at(o, 0, s * 0.5)
      const leaf = new THREE.Mesh(new THREE.BoxGeometry(o.L * 0.9, 0.18, o.W * 0.48), mat(0x4a4d48))
      leaf.position.set(x, 5.1, z)
      leaf.rotation.order = 'YXZ'
      leaf.rotation.y = o.rotY
      leaf.rotation.x = s * 0.55
      leaf.position.y = 5.1 + Math.sin(0.55) * o.W * 0.24
      leaf.position.x += o.w[0] * s * (o.W * 0.24 * Math.cos(0.55) - o.W * 0.24)
      leaf.position.z += o.w[1] * s * (o.W * 0.24 * Math.cos(0.55) - o.W * 0.24)
      leaf.castShadow = true
      grp.add(leaf)
    }
    tops.teatr_szekspirowski = [lm.teatr_szekspirowski.c[0], 7.6, lm.teatr_szekspirowski.c[1]]
  }

  // Muzeum II Wojny Światowej: pochylona, rdzawoczerwona wieża ze skośnym dachem nad placem
  if (has('muzeum_iiws')) {
    const p = lm.muzeum_iiws.pts
    const o = obb(p)
    grp.add(extrude(p, 0.25, 0xcfd1c8))
    const sh = new THREE.Shape([
      new THREE.Vector2(-1.7, 0), new THREE.Vector2(1.7, 0), new THREE.Vector2(3.4, 9.4), new THREE.Vector2(-0.2, 7.6),
    ])
    const g = new THREE.ExtrudeGeometry(sh, { depth: 3.4, bevelEnabled: false })
    g.translate(0, 0, -1.7)
    const towerMesh = new THREE.Mesh(g, mat(0xb44a32))
    const [mx, mz] = at(o, 0.3, 0)
    towerMesh.position.set(mx, 0.1, mz)
    towerMesh.rotation.y = o.rotY + 0.6
    towerMesh.castShadow = true
    grp.add(towerMesh)
    for (const yy of [1.6, 3.4, 5.2, 7.0]) {
      const k = yy / 9.4
      const band = new THREE.Mesh(new THREE.BoxGeometry(3.42 + k * 0.1, 0.22, 3.44), mat(0xe3d4c2))
      band.position.set(mx, yy, mz)
      band.rotation.y = towerMesh.rotation.y
      band.translateX(k * 1.75)
      grp.add(band)
    }
    tops.muzeum_iiws = [mx, 10.6, mz]
  }

  // Europejskie Centrum Solidarności: pochylone ściany z rdzawej stali (jak burty statków), zielony dach
  if (has('ecs')) {
    const p = lm.ecs.pts
    const o = obb(p)
    grp.add(extrude(p, 5.0, C.rust))
    grp.add(extrude(p, 0.2, C.grass, 5.1, 0.82))
    for (let i = 0; i < 6; i++) {
      for (const s of [-1, 1]) {
        const [x, z] = at(o, -0.8 + i * 0.32, s * 1.04)
        const slab = new THREE.Mesh(new THREE.BoxGeometry(o.L * 0.15, 5.6, 0.3), mat(0x96482a))
        slab.position.set(x, 2.8, z)
        slab.rotation.order = 'YXZ'
        slab.rotation.y = o.rotY
        slab.rotation.x = s * 0.12
        slab.castShadow = true
        grp.add(slab)
      }
    }
    tops.ecs = [lm.ecs.c[0], 7.2, lm.ecs.c[1]]
  }

  // Pomnik Poległych Stoczniowców 1970: trzy stalowe krzyże z kotwicami
  if (lm.pomnik_stoczniowcow) {
    const [px, pz] = lm.pomnik_stoczniowcow.c
    for (const dx of [-0.9, 0, 0.9]) {
      grp.add(box(0.26, 9.0, 0.26, 0xb9bec2, px + dx, 0.1, pz))
      grp.add(box(1.6, 0.24, 0.24, 0xb9bec2, px + dx, 7.4, pz))
      const anchor = new THREE.Mesh(new THREE.TorusGeometry(0.42, 0.07, 6, 16, Math.PI), mat(C.dark))
      anchor.position.set(px + dx, 7.9, pz + 0.2)
      anchor.rotation.z = Math.PI
      grp.add(anchor)
    }
    tops.pomnik_stoczniowcow = [px, 10.4, pz]
  }

  // Dźwigi Stoczni Gdańskiej wzdłuż nabrzeży
  const craneLL = [
    [54.3622, 18.6502], [54.3633, 18.6512], [54.3645, 18.6521], [54.3657, 18.6531], [54.3669, 18.6544], [54.3610, 18.6523],
  ]
  craneLL.forEach(([la, lo], i) => {
    const [x, z] = proj(la, lo)
    const cr = new THREE.Group()
    cr.position.set(x, 0, z)
    cr.rotation.y = 0.6 + i * 0.9
    cr.add(box(0.35, 2.4, 2.2, C.steel, -1.0, 0.1, 0))
    cr.add(box(0.35, 2.4, 2.2, C.steel, 1.0, 0.1, 0))
    cr.add(box(2.4, 0.5, 2.4, C.steel, 0, 2.5, 0))
    cr.add(box(0.7, 7.2, 0.7, C.steel, 0, 3.0, 0))
    cr.add(box(1.4, 1.0, 1.1, i % 2 ? C.amber : 0x8a959c, 0.4, 10.0, 0))
    const jib = new THREE.Mesh(new THREE.BoxGeometry(10.5, 0.35, 0.45), mat(C.steel))
    jib.position.set(4.6, 11.2, 0)
    jib.rotation.z = 0.16
    jib.castShadow = true
    cr.add(jib)
    cr.add(box(2.6, 0.5, 0.6, 0x4b565e, -1.6, 10.6, 0))
    cr.add(box(0.2, 2.6, 0.2, C.steel, 0, 11.0, 0))
    grp.add(cr)
    if (i === 2) tops.stocznia = [x, 13.5, z]
  })

  // AmberSky: diabelski młyn na Ołowiance
  let wheel = null
  if (lm.amber_sky) {
    const [ax, az] = lm.amber_sky.c
    const wg = new THREE.Group()
    wg.position.set(ax, 0, az)
    wg.rotation.y = 0.35
    const R = 4.9
    const hubY = R + 1.2
    for (const s of [-1, 1]) {
      for (const lean of [-0.32, 0.32]) {
        const leg = new THREE.Mesh(new THREE.BoxGeometry(0.22, hubY + 0.6, 0.22), mat(C.white))
        leg.position.set(Math.sin(lean) * hubY * 0.5, hubY * 0.5, s * 0.55)
        leg.rotation.z = -lean
        wg.add(leg)
      }
    }
    wheel = new THREE.Group()
    wheel.position.y = hubY
    const rim = new THREE.Mesh(new THREE.TorusGeometry(R, 0.12, 6, 48), mat(C.white))
    wheel.add(rim)
    for (let i = 0; i < 16; i++) {
      const a = (i / 16) * Math.PI * 2
      const spoke = new THREE.Mesh(new THREE.BoxGeometry(0.06, R, 0.06), mat(0xe8e6de))
      spoke.position.set(Math.cos(a) * R * 0.5, Math.sin(a) * R * 0.5, 0)
      spoke.rotation.z = a - Math.PI / 2
      wheel.add(spoke)
      const cab = new THREE.Mesh(new THREE.BoxGeometry(0.55, 0.6, 0.55), mat(i % 4 === 0 ? C.amber : 0xdbe8e0))
      cab.position.set(Math.cos(a) * R, Math.sin(a) * R - 0.35, 0)
      cab.userData.fixed = true
      wheel.add(cab)
    }
    wg.add(wheel)
    grp.add(wg)
    tops.amber_sky = [ax, hubY + R + 1.0, az]
  }

  // Dworzec Główny: neorenesansowy gmach z cegły z wieżą zegarową
  if (has('dworzec')) {
    const p = lm.dworzec.pts
    const o = obb(p)
    grp.add(extrude(p, 3.2, C.brick))
    grp.add(gable(o, o.L * 0.8, Math.min(o.W * 0.5, 2.6), 1.4, 0x3b4d34, 3.3))
    const [tx, tz] = at(o, southSign(o) * 0.62, -0.1)
    const top = tower(grp, tx, tz, 2.0, 8.6, C.brick, {
      stages: [
        { t: 'box', r: 2.1, h: 0.5, c: C.white },
        { t: 'cone', r: 1.5, h: 2.6, c: 0x2a4d36, s: 4 },
        { t: 'cyl', r: 0.25, h: 0.8 },
        { t: 'cone', r: 0.2, h: 1.0 },
      ],
    })
    tops.dworzec = [tx, top, tz]
  }

  // Gmach Główny Politechniki Gdańskiej: cegła, zielone dachy i wieża od strony Al. Grunwaldzkiej
  if (has('politechnika')) {
    const p = lm.politechnika.pts
    const o = obb(p)
    grp.add(extrude(p, 4.0, C.brick))
    grp.add(extrude(p, 0.6, 0x4f7f66, 4.1, 0.985))
    const eastAxisU = Math.abs(o.u[0]) > Math.abs(o.w[0])
    const [tx, tz] = eastAxisU ? at(o, (o.u[0] >= 0 ? 1 : -1) * 0.9) : at(o, 0, (o.w[0] >= 0 ? 1 : -1) * 0.9)
    const top = tower(grp, tx, tz, 1.7, 8.4, C.brick, {
      stages: [
        { t: 'cone', r: 1.25, h: 2.4, c: 0x4f7f66, s: 4 },
        { t: 'cyl', r: 0.3, h: 0.8 },
        { t: 'cone', r: 0.25, h: 1.2 },
      ],
    })
    tops.politechnika = [tx, top, tz]
  }

  // Latarnia Morska Nowy Port: ceglana wieża z laternią i kulą czasu
  if (lm.latarnia) {
    const [lx, lz] = lm.latarnia.c
    grp.add(cyl(0.85, 1.05, 6.4, C.brick, lx, 0.1, lz, 8))
    grp.add(cyl(1.25, 1.25, 0.18, C.dark, lx, 6.5, lz, 12))
    grp.add(cyl(0.62, 0.62, 0.85, 0xd9ece0, lx, 6.68, lz, 10))
    grp.add(cone(0.72, 0.6, C.copperDark, lx, 7.53, lz, 10))
    grp.add(cyl(0.05, 0.05, 1.2, C.dark, lx, 8.1, lz, 6))
    const ball = new THREE.Mesh(new THREE.SphereGeometry(0.32, 10, 8), mat(C.dark))
    ball.position.set(lx, 9.0, lz)
    grp.add(ball)
    tops.latarnia = [lx, 10.0, lz]
  }

  // Archikatedra Oliwska: długa ceglana nawa i dwie smukłe ośmioboczne wieże z wysokimi hełmami
  if (has('katedra_oliwska')) {
    const p = lm.katedra_oliwska.pts
    const o = obb(p)
    grp.add(extrude(p, 3.6, 0xb9634a))
    grp.add(gable(o, o.L * 0.9, Math.min(o.W * 0.8, 3.0), 2.0, C.tile, 3.7))
    const ws = westSign(o)
    for (const ac of [-0.42, 0.42]) {
      const [x, z] = at(o, ws * 0.92, ac)
      grp.add(cyl(0.48, 0.5, 6.4, C.white, x, 0.1, z, 8))
      grp.add(cone(0.55, 3.8, C.copperDark, x, 6.5, z, 8))
    }
    const [fx, fz] = at(o, ws * 0.95, 0)
    grp.add(box(o.W * 0.5, 4.4, 0.6, C.white, fx, 0.1, fz, o.rotY + Math.PI / 2))
    const [lx, lz] = at(o, ws * 0.92, 0)
    tops.katedra_oliwska = [lx, 11.0, lz]
  }

  // Polsat Plus Arena: bursztynowa elewacja stadionu na prawdziwym obrysie, zielona murawa w środku
  if (has('stadion')) {
    const p = lm.stadion.pts
    grp.add(ringExtrude(p, 0.66, 4.6, C.amber))
    grp.add(ringExtrude(p, 0.95, 0.5, 0xe9c27e, 4.7))
    grp.add(extrude(p, 0.2, C.grass, 0.1, 0.6))
    tops.stadion = [lm.stadion.c[0], 7.4, lm.stadion.c[1]]
  }

  // Ergo Arena: biała owalna „muszla” na granicy Gdańska i Sopotu
  if (has('ergo_arena')) {
    const p = lm.ergo_arena.pts
    const o = obb(p)
    grp.add(extrude(p, 1.0, C.white))
    const dome = new THREE.Mesh(new THREE.SphereGeometry(1, 24, 12, 0, Math.PI * 2, 0, Math.PI / 2), mat(C.white))
    dome.scale.set(o.L * 0.5, 2.6, o.W * 0.5)
    dome.position.set(o.cx, 1.0, o.cz)
    dome.rotation.y = o.rotY
    dome.castShadow = true
    grp.add(dome)
    tops.ergo_arena = [o.cx, 5.0, o.cz]
  }

  scene.add(grp)
  return { grp, tops, wheel }
}

// ---------- podpisy miejsc ----------

function labelTexture(text, accent) {
  const fontPx = 40
  const c = document.createElement('canvas')
  const ctx = c.getContext('2d')
  ctx.font = `600 ${fontPx}px "Inter Variable", sans-serif`
  const tw = Math.ceil(ctx.measureText(text).width)
  const padX = 26
  const dot = 16
  const W = tw + padX * 2 + dot + 12
  const H = 72
  c.width = W
  c.height = H + 18
  const g = c.getContext('2d')
  g.font = `600 ${fontPx}px "Inter Variable", sans-serif`
  const r = H / 2
  g.fillStyle = 'rgba(247,245,239,0.94)'
  g.strokeStyle = 'rgba(46,66,38,0.28)'
  g.lineWidth = 3
  g.beginPath()
  g.moveTo(r, 2)
  g.lineTo(W - r, 2)
  g.arc(W - r, r + 1, r - 1, -Math.PI / 2, Math.PI / 2)
  g.lineTo(W / 2 + 10, H)
  g.lineTo(W / 2, H + 16)
  g.lineTo(W / 2 - 10, H)
  g.lineTo(r, H)
  g.arc(r, r + 1, r - 1, Math.PI / 2, (3 * Math.PI) / 2)
  g.closePath()
  g.fill()
  g.stroke()
  g.fillStyle = accent
  g.beginPath()
  g.arc(padX + dot / 2, r + 1, dot / 2, 0, Math.PI * 2)
  g.fill()
  g.fillStyle = '#182315'
  g.textBaseline = 'middle'
  g.fillText(text, padX + dot + 12, r + 3)
  const tex = new THREE.CanvasTexture(c)
  tex.colorSpace = THREE.SRGBColorSpace
  tex.anisotropy = 4
  return { tex, aspect: c.width / c.height }
}

function buildLabels(scene, specs) {
  const labels = []
  for (const s of specs) {
    const { tex, aspect } = labelTexture(s.text, s.accent || '#269e58')
    const sp = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, transparent: true, depthTest: false, depthWrite: false }))
    sp.center.set(0.5, 0)
    sp.renderOrder = 10
    sp.position.set(s.pos[0], s.pos[1], s.pos[2])
    sp.visible = false
    scene.add(sp)
    labels.push({ sp, aspect, prio: s.prio })
  }
  labels.sort((a, b) => a.prio - b.prio)
  return labels
}

// ---------- API ----------

export function buildCity(scene, city, proj) {
  const uniforms = { uRise: { value: 1 }, uOrigin: { value: new THREE.Vector2(176, 309) } }
  const water = city.water?.length ? buildWater(city.water) : null
  if (water) scene.add(water)
  const buildings = buildBuildings(city.buildings, uniforms)
  scene.add(buildings)

  const lm = city.landmarks || {}
  const { grp, tops, wheel } = addModels(scene, lm, proj)
  grp.traverse((o) => {
    if (o.isMesh && o.material && !o.material.userData.rise) {
      o.material.onBeforeCompile = riseShader(uniforms)
      o.material.userData.rise = true
      const depth = new THREE.MeshDepthMaterial({ depthPacking: THREE.RGBADepthPacking })
      depth.onBeforeCompile = riseShader(uniforms)
      o.customDepthMaterial = depth
    }
  })

  // Komórki zajęte przez budynki (drzewa nie mogą w nie wchodzić)
  const CELL = 3.2
  const occ = new Set()
  for (const b of city.buildings) {
    let x0 = Infinity, x1 = -Infinity, z0 = Infinity, z1 = -Infinity
    for (const [x, z] of b.p) {
      x0 = Math.min(x0, x); x1 = Math.max(x1, x); z0 = Math.min(z0, z); z1 = Math.max(z1, z)
    }
    for (let gx = Math.floor(x0 / CELL); gx <= Math.ceil(x1 / CELL); gx++) {
      for (let gz = Math.floor(z0 / CELL); gz <= Math.ceil(z1 / CELL); gz++) occ.add(`${gx},${gz}`)
    }
  }
  for (const k of Object.keys(lm)) {
    const [cx, cz] = lm[k].c
    for (let dx = -2; dx <= 2; dx++) for (let dz = -2; dz <= 2; dz++) occ.add(`${Math.round(cx / CELL) + dx},${Math.round(cz / CELL) + dz}`)
  }

  const T = (k, h = 6) => tops[k] || (lm[k] ? [lm[k].c[0], h, lm[k].c[1]] : null)
  const A = { hist: '#c46b50', mod: '#269e58', sea: '#3f8fa0', sport: '#d48a14' }
  const specs = [
    ['Żuraw', T('zuraw'), 1, A.hist],
    ['Bazylika Mariacka', T('mariacka'), 1, A.hist],
    ['Ratusz Głównego Miasta', T('ratusz_gm'), 1, A.hist],
    ['Dworzec Główny', T('dworzec'), 1, A.mod],
    ['Muzeum II Wojny Światowej', T('muzeum_iiws'), 1, A.mod],
    ['Europejskie Centrum Solidarności', T('ecs'), 1, A.mod],
    ['Stocznia Gdańska', T('stocznia'), 1, A.mod],
    ['AmberSky', T('amber_sky'), 2, A.sport],
    ['Polsat Plus Arena', T('stadion'), 1, A.sport],
    ['Politechnika Gdańska', T('politechnika'), 1, A.hist],
    ['Galeria Bałtycka', T('galeria_baltycka', 6.5), 1, A.mod],
    ['Archikatedra Oliwska', T('katedra_oliwska'), 1, A.hist],
    ['Latarnia Nowy Port', T('latarnia'), 1, A.sea],
    ['Ergo Arena', T('ergo_arena'), 2, A.sport],
    ['Zielona Brama', T('zielona_brama'), 2, A.hist],
    ['Złota Brama', T('zlota_brama'), 2, A.hist],
    ['Dwór Artusa · Neptun', T('dwor_artusa'), 3, A.hist],
    ['Brama Wyżynna', T('brama_wyzynna'), 3, A.hist],
    ['Wieża Więzienna', T('baszta_lazienna'), 3, A.hist],
    ['Teatr Szekspirowski', T('teatr_szekspirowski'), 2, A.mod],
    ['Filharmonia Bałtycka', T('filharmonia', 5), 2, A.hist],
    ['Kościół św. Katarzyny', T('katarzyna'), 2, A.hist],
    ['Wielki Młyn', T('wielki_mlyn'), 3, A.hist],
    ['Bazylika św. Brygidy', T('brygida'), 3, A.hist],
    ['Hala Targowa', T('hala_targowa'), 3, A.hist],
    ['Forum Gdańsk', T('forum', 5), 3, A.mod],
    ['Pomnik Poległych Stoczniowców', T('pomnik_stoczniowcow'), 2, A.hist],
    ['Opera Bałtycka', T('opera', 4.5), 2, A.mod],
    ['Manhattan', T('manhattan', 5), 3, A.mod],
    ['AmberExpo', T('amberexpo', 4), 3, A.sport],
    ['Wyspa Spichrzów', T('spichlerze', 5), 2, A.hist],
    ['Góra Gradowa · Hevelianum', T('hevelianum', 5), 3, A.mod],
    ['Falowiec', [proj(54.4058, 18.599)[0], 8, proj(54.4058, 18.599)[1]], 2, A.mod],
  ].filter((s) => s[1])
  const labels = buildLabels(
    scene,
    specs.map(([text, pos, prio, accent]) => ({ text, pos, prio, accent }))
  )

  const v = new THREE.Vector3()
  return {
    isOccupied(x, z) {
      return occ.has(`${Math.round(x / CELL)},${Math.round(z / CELL)}`)
    },
    setRise(k, ox, oz) {
      uniforms.uRise.value = k
      uniforms.uOrigin.value.set(ox, oz)
    },
    update(t) {
      if (wheel) {
        wheel.rotation.z = t * 0.06
        for (const c of wheel.children) if (c.userData.fixed) c.rotation.z = -wheel.rotation.z
      }
    },
    fitLabels(camera, W, H) {
      const rise = uniforms.uRise.value
      const org = uniforms.uOrigin.value
      const tanH = Math.tan((camera.fov * Math.PI) / 360)
      const placed = []
      for (const L of labels) {
        L.sp.visible = false
        const d = camera.position.distanceTo(L.sp.position)
        let a = 1 - smoothstep(205 + (3 - L.prio) * 30, 300 + (3 - L.prio) * 45, d)
        // Podpis pojawia się, gdy wyrośnie zabudowa w jego okolicy (ta sama fala co w shaderze)
        const dl = Math.min(0.65, Math.hypot(L.sp.position.x - org.x, L.sp.position.z - org.y) / 950)
        const kLoc = Math.min(1, Math.max(0, (rise - dl) / (1 - dl)))
        const kEase = 1 - Math.pow(1 - kLoc, 3)
        a *= smoothstep(16, 34, d) * smoothstep(0.75, 0.98, kEase)
        if (a <= 0.02) continue
        v.copy(L.sp.position).project(camera)
        if (v.z > 1 || Math.abs(v.x) > 1.05 || v.y < -1.05 || v.y > 0.92) continue
        const hWorld = d * tanH * 2 * (31 / H) * 1.25
        const hPx = (hWorld / (2 * d * tanH)) * H
        const wPx = hPx * L.aspect
        const sx = (v.x * 0.5 + 0.5) * W
        const sy = (-v.y * 0.5 + 0.5) * H
        const rect = [sx - wPx / 2 - 6, sy - hPx - 4, sx + wPx / 2 + 6, sy + 4]
        if (rect[0] < 12 || rect[2] > W - 12 || rect[1] < 12) continue
        let overlap = 0
        for (const r of placed) {
          const ox = Math.max(0, Math.min(rect[2], r.rect[2]) - Math.max(rect[0], r.rect[0]))
          const oy = Math.max(0, Math.min(rect[3], r.rect[3]) - Math.max(rect[1], r.rect[1]))
          overlap = Math.max(overlap, ((ox * oy) / ((rect[2] - rect[0]) * (rect[3] - rect[1]))) * r.a)
        }
        a *= Math.max(0, 1 - overlap * 3)
        if (a <= 0.02) continue
        L.sp.visible = true
        L.sp.material.opacity = a
        L.sp.scale.set(hWorld * L.aspect, hWorld, 1)
        placed.push({ rect, a })
      }
    },
  }
}

function smoothstep(e0, e1, x) {
  const t = Math.min(1, Math.max(0, (x - e0) / (e1 - e0)))
  return t * t * (3 - 2 * t)
}
