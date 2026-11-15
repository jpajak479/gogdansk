// Świat 3D: prawdziwa sieć ulic Gdańska (OSM), Zatoka Gdańska, zabytki/punkty orientacyjne, trasy GTFS i pojazdy.
import * as THREE from 'three'
import { XELERIT_SHAPES } from './xelerit-shapes.js'
import { buildCity } from './city.js'

const M_PER_LON = 111320 * Math.cos((54.383 * Math.PI) / 180)
const projLL = (lat, lon) => [(lon - 18.618) * M_PER_LON * 0.1, -(lat - 54.383) * 111320 * 0.1]

export const COL = {
  paper: 0xf7f5ef,
  ground: 0xe3e6d8,
  sage: 0x9caf88,
  sageSoft: 0xe9eee3,
  forest: 0x2e4226,
  cta: 0x1f6338,
  tram: 0x269e58,
  bus: 0x20341a,
  walk: 0x4e5851,
  ink: 0x182315,
  water: 0xb9d7d0,
  waterDeep: 0x9ec4bc,
  sand: 0xe9e3cc,
  amber: 0xd48a14,
  red: 0xc23a2a,
  brick: 0xc46b50,
}

const easeOutBack = (x) => {
  const c1 = 1.70158
  const c3 = c1 + 1
  return 1 + c3 * Math.pow(x - 1, 3) + c1 * Math.pow(x - 1, 2)
}

function makeRng(seed) {
  let s = seed | 0
  return () => {
    s = (s + 0x6d2b79f5) | 0
    let t = Math.imul(s ^ (s >>> 15), 1 | s)
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

/** Konwertuje listy łamanych 2D [[x, z], ...] na jedną geometrię wstęg poziomych (1 draw call). */
function buildRoadRibbonGeometry(polylines, halfWidth, y) {
  const positions = []
  const normals = []
  const indices = []
  let vertOffset = 0

  for (const pts of polylines) {
    if (!pts || pts.length < 2) continue
    for (let i = 0; i < pts.length - 1; i++) {
      const [x0, z0] = pts[i]
      const [x1, z1] = pts[i + 1]
      const dx = x1 - x0
      const dz = z1 - z0
      const len = Math.hypot(dx, dz)
      if (len < 1e-4) continue
      const nx = (-dz / len) * halfWidth
      const nz = (dx / len) * halfWidth

      // A, B przy punkcie 0; C, D przy punkcie 1
      positions.push(
        x0 + nx, y, z0 + nz,
        x0 - nx, y, z0 - nz,
        x1 + nx, y, z1 + nz,
        x1 - nx, y, z1 - nz
      )
      for (let k = 0; k < 4; k++) normals.push(0, 1, 0)
      indices.push(
        vertOffset, vertOffset + 2, vertOffset + 1,
        vertOffset + 1, vertOffset + 2, vertOffset + 3
      )
      vertOffset += 4
    }
  }

  const geo = new THREE.BufferGeometry()
  geo.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3))
  geo.setAttribute('normal', new THREE.Float32BufferAttribute(normals, 3))
  geo.setIndex(indices)
  return geo
}

/** Buduje gładką krzywą 3D z łagodnymi łukami na zakrętach z listy punktów [x, z]. */
export function buildSmoothPath(pts2d, y = 1.2, cornerRadius = 2.4) {
  const pts = []
  for (const p of pts2d) {
    const v = new THREE.Vector3(p[0], y, p[1])
    if (pts.length === 0 || pts[pts.length - 1].distanceTo(v) > 0.08) {
      pts.push(v)
    }
  }
  if (pts.length < 2) {
    const base = pts[0] || new THREE.Vector3(0, y, 0)
    return new THREE.LineCurve3(base, base.clone().add(new THREE.Vector3(0.05, 0, 0.05)))
  }
  const path = new THREE.CurvePath()
  let prev = pts[0].clone()
  for (let i = 1; i < pts.length - 1; i++) {
    const a = pts[i - 1]
    const b = pts[i]
    const c = pts[i + 1]
    const d1 = b.clone().sub(a)
    const d2 = c.clone().sub(b)
    const l1 = d1.length()
    const l2 = d2.length()
    const rr = Math.min(cornerRadius, l1 * 0.42, l2 * 0.42)
    if (rr < 0.05) {
      if (prev.distanceTo(b) > 1e-4) path.add(new THREE.LineCurve3(prev.clone(), b.clone()))
      prev = b.clone()
      continue
    }
    const p1 = b.clone().sub(d1.normalize().multiplyScalar(rr))
    const p2 = b.clone().add(d2.normalize().multiplyScalar(rr))
    if (prev.distanceTo(p1) > 1e-4) path.add(new THREE.LineCurve3(prev.clone(), p1))
    path.add(new THREE.QuadraticBezierCurve3(p1, b.clone(), p2))
    prev = p2
  }
  if (prev.distanceTo(pts[pts.length - 1]) > 1e-4) {
    path.add(new THREE.LineCurve3(prev, pts[pts.length - 1].clone()))
  }
  return path
}

function letterTexture(letter, bg) {
  const c = document.createElement('canvas')
  c.width = 256
  c.height = 256
  const ctx = c.getContext('2d')
  ctx.fillStyle = '#ffffff'
  ctx.beginPath()
  ctx.arc(128, 128, 122, 0, Math.PI * 2)
  ctx.fill()
  ctx.fillStyle = bg
  ctx.beginPath()
  ctx.arc(128, 128, 102, 0, Math.PI * 2)
  ctx.fill()
  ctx.fillStyle = '#ffffff'
  ctx.font = '800 124px "Inter Variable", sans-serif'
  ctx.textAlign = 'center'
  ctx.textBaseline = 'middle'
  ctx.fillText(letter, 128, 136)
  const tex = new THREE.CanvasTexture(c)
  tex.colorSpace = THREE.SRGBColorSpace
  tex.anisotropy = 4
  return tex
}

/** Tworzy 3-członowy tramwaj przegubowy, którego człony niezależnie podążają po łuku trasy. */
function makeArticulatedTram(color) {
  const root = new THREE.Group()
  const matBody = new THREE.MeshLambertMaterial({ color })
  const matRoof = new THREE.MeshLambertMaterial({ color: 0xf7f5ef })
  const matWin = new THREE.MeshLambertMaterial({ color: 0xd9ece0 })
  const matDark = new THREE.MeshLambertMaterial({ color: 0x182315 })

  const modules = []
  const sizes = [2.6, 2.2, 2.6]
  sizes.forEach((len, idx) => {
    const mod = new THREE.Group()
    const body = new THREE.Mesh(new THREE.BoxGeometry(len, 1.35, 1.25), matBody)
    body.position.y = 0.85
    body.castShadow = true
    const win = new THREE.Mesh(new THREE.BoxGeometry(len * 0.88, 0.42, 1.28), matWin)
    win.position.y = 1.12
    const roof = new THREE.Mesh(new THREE.BoxGeometry(len * 0.94, 0.16, 1.08), matRoof)
    roof.position.y = 1.6
    mod.add(body, win, roof)

    if (idx === 0) {
      // Przednia szyba i świetlna listwa kierunku
      const front = new THREE.Mesh(new THREE.BoxGeometry(0.12, 0.48, 1.05), matDark)
      front.position.set(len * 0.5, 1.1, 0)
      const led = new THREE.Mesh(new THREE.BoxGeometry(0.14, 0.16, 0.72), new THREE.MeshBasicMaterial({ color: 0xfff0b5 }))
      led.position.set(len * 0.5 + 0.01, 1.4, 0)
      mod.add(front, led)
    } else if (idx === 1) {
      // Pantograf na dachu środkowego członu
      const panto = new THREE.Mesh(new THREE.BoxGeometry(0.85, 0.32, 0.75), matDark)
      panto.position.y = 1.82
      mod.add(panto)
    }
    root.add(mod)
    modules.push(mod)
  })
  return { root, modules }
}

/** Tworzy miejski autobus ZTM w kolorze głębokiego lasu z kontrastowym dachem. */
function makeBus(color) {
  const root = new THREE.Group()
  const body = new THREE.Mesh(new THREE.BoxGeometry(3.8, 1.45, 1.3), new THREE.MeshLambertMaterial({ color }))
  body.position.y = 0.9
  body.castShadow = true
  const win = new THREE.Mesh(new THREE.BoxGeometry(3.45, 0.45, 1.33), new THREE.MeshLambertMaterial({ color: 0xd6e6dc }))
  win.position.y = 1.2
  const roof = new THREE.Mesh(new THREE.BoxGeometry(3.55, 0.16, 1.12), new THREE.MeshLambertMaterial({ color: 0xf7f5ef }))
  roof.position.y = 1.68
  const led = new THREE.Mesh(new THREE.BoxGeometry(0.1, 0.18, 0.78), new THREE.MeshBasicMaterial({ color: 0xffd27d }))
  led.position.set(1.9, 1.45, 0)
  root.add(body, win, roof, led)
  return { root, modules: null }
}

function mcdonaldsTexture() {
  const c = document.createElement('canvas')
  c.width = 256
  c.height = 256
  const ctx = c.getContext('2d')
  ctx.fillStyle = '#c81e1a'
  ctx.fillRect(0, 0, 256, 256)
  ctx.strokeStyle = '#ffca28'
  ctx.lineWidth = 24
  ctx.lineCap = 'round'
  ctx.lineJoin = 'round'
  ctx.beginPath()
  ctx.moveTo(46, 206)
  ctx.quadraticCurveTo(84, 38, 128, 152)
  ctx.quadraticCurveTo(172, 38, 210, 206)
  ctx.stroke()
  const tex = new THREE.CanvasTexture(c)
  tex.colorSpace = THREE.SRGBColorSpace
  return tex
}

function addLandmarks(scene, places, assets = {}, replaced = false) {
  const grp = new THREE.Group()

  // 1. Dworzec Główny (ceglana hala + wieża zegarowa nawiązująca do sygnetu GoGdańsk)
  if (places.dworzec && !replaced) {
    const [dx, dz] = places.dworzec.pt
    const st = new THREE.Group()
    st.position.set(dx - 3.5, 0, dz + 2.5)
    const hall = new THREE.Mesh(new THREE.BoxGeometry(11, 5.2, 6), new THREE.MeshLambertMaterial({ color: COL.brick }))
    hall.position.y = 2.6
    hall.castShadow = true
    const roof = new THREE.Mesh(new THREE.ConeGeometry(4.5, 2.4, 4), new THREE.MeshLambertMaterial({ color: 0x3b4d34 }))
    roof.rotation.y = Math.PI / 4
    roof.position.y = 6.2
    const tower = new THREE.Mesh(new THREE.BoxGeometry(2.4, 12.5, 2.4), new THREE.MeshLambertMaterial({ color: COL.brick }))
    tower.position.set(-4.6, 6.25, 1.8)
    tower.castShadow = true
    const spire = new THREE.Mesh(new THREE.ConeGeometry(1.75, 4.2, 4), new THREE.MeshLambertMaterial({ color: 0x2a4d36 }))
    spire.rotation.y = Math.PI / 4
    spire.position.set(-4.6, 14.6, 1.8)
    st.add(hall, roof, tower, spire)
    grp.add(st)
  }

  // 2. Ratusz Głównego Miasta (smukła wieża i kamieniczki)
  if (places.ratusz && !replaced) {
    const [rx, rz] = places.ratusz.pt
    const tw = new THREE.Mesh(new THREE.BoxGeometry(3.2, 16, 3.2), new THREE.MeshLambertMaterial({ color: COL.brick }))
    tw.position.set(rx, 8, rz)
    tw.castShadow = true
    const sp = new THREE.Mesh(new THREE.ConeGeometry(2.1, 7.5, 4), new THREE.MeshLambertMaterial({ color: 0x26442c }))
    sp.rotation.y = Math.PI / 4
    sp.position.set(rx, 19.7, rz)
    grp.add(tw, sp)
  }

  // 3. Politechnika Gdańska (gmach główny z kopułą)
  if (places.politechnika && !replaced) {
    const [px, pz] = places.politechnika.pt
    const main = new THREE.Mesh(new THREE.BoxGeometry(14, 5.5, 8.5), new THREE.MeshLambertMaterial({ color: 0xe7dfd0 }))
    main.position.set(px, 2.75, pz)
    main.castShadow = true
    const dome = new THREE.Mesh(new THREE.SphereGeometry(2.2, 16, 12), new THREE.MeshLambertMaterial({ color: COL.tram }))
    dome.position.set(px, 6.2, pz)
    grp.add(main, dome)
  }

  // 4. Galeria Bałtycka (tarasowa bryła we Wrzeszczu)
  if (places.galeria && !replaced) {
    const [gx, gz] = places.galeria.pt
    const base = new THREE.Mesh(new THREE.BoxGeometry(15, 4.4, 10), new THREE.MeshLambertMaterial({ color: 0xeef1e8 }))
    base.position.set(gx - 2, 2.2, gz + 1.5)
    base.castShadow = true
    const crown = new THREE.Mesh(new THREE.BoxGeometry(11, 2.0, 7.5), new THREE.MeshLambertMaterial({ color: COL.sage }))
    crown.position.set(gx - 2, 5.4, gz + 1.5)
    crown.castShadow = true
    grp.add(base, crown)
  }

  // 5. Falowiec na Zaspie / Przymorzu
  if (places.falowiec && !replaced) {
    const [fx, fz] = places.falowiec.pt
    for (let i = 0; i < 6; i++) {
      const seg = new THREE.Mesh(new THREE.BoxGeometry(6.8, 7.2, 2.6), new THREE.MeshLambertMaterial({ color: 0xe3e6da }))
      seg.position.set(fx - 15 + i * 6.5, 3.6, fz + Math.sin(i * 0.7) * 1.4)
      seg.rotation.y = Math.cos(i * 0.7) * 0.14
      seg.castShadow = true
      grp.add(seg)
    }
  }

  // 6. Polsat Plus Arena Gdańsk (bursztynowy stadion)
  if (places.arena && !replaced) {
    const [ax, az] = places.arena.pt
    const ring = new THREE.Mesh(
      new THREE.TorusGeometry(9.5, 2.4, 10, 32),
      new THREE.MeshLambertMaterial({ color: 0xd69a4e })
    )
    ring.rotation.x = Math.PI / 2
    ring.scale.set(1.2, 0.9, 1.4)
    ring.position.set(ax, 2.6, az)
    ring.castShadow = true
    grp.add(ring)
  }

  // Kąt Alei Grunwaldzkiej przy OBC: front patrzy w stronę wschód-północny wschód (+0.94, 0, -0.33)
  const OBC_ROT = Math.atan2(0.94, -0.33)
  const stoneMat = new THREE.MeshLambertMaterial({ color: 0xf0eee5 })
  const glassMat = new THREE.MeshLambertMaterial({ color: 0x45685b })
  const darkGlassMat = new THREE.MeshLambertMaterial({ color: 0x2c463b })
  const frameMat = new THREE.MeshLambertMaterial({ color: 0x233628 })

  const roundedRectShape = (w, h, r) => {
    const sh = new THREE.Shape()
    const hw = w * 0.5
    const hh = h * 0.5
    const rr = Math.min(r, hw, hh)
    sh.moveTo(-hw + rr, -hh)
    sh.lineTo(hw - rr, -hh)
    sh.quadraticCurveTo(hw, -hh, hw, -hh + rr)
    sh.lineTo(hw, hh - rr)
    sh.quadraticCurveTo(hw, hh, hw - rr, hh)
    sh.lineTo(-hw + rr, hh)
    sh.quadraticCurveTo(-hw, hh, -hw, hh - rr)
    sh.lineTo(-hw, -hh + rr)
    sh.quadraticCurveTo(-hw, -hh, -hw + rr, -hh)
    return sh
  }

  const shapeFromRing = (spec, scale) => {
    const sh = new THREE.Shape()
    spec.outer.forEach(([x, y], i) => (i === 0 ? sh.moveTo(x * scale, y * scale) : sh.lineTo(x * scale, y * scale)))
    sh.closePath()
    for (const hpts of spec.holes) {
      const hole = new THREE.Path()
      hpts.forEach(([x, y], i) => (i === 0 ? hole.moveTo(x * scale, y * scale) : hole.lineTo(x * scale, y * scale)))
      hole.closePath()
      sh.holes.push(hole)
    }
    return sh
  }

  const buildXelerit3DSculpture = (width) => {
    const sig = new THREE.Group()
    // Wytłoczony, fazowany blok terakotowy dla „it” zamontowany bezpośrednio w bryle budynku
    const [bx, by, bw, bh] = XELERIT_SHAPES.redBox
    const boxW = bw * width
    const boxH = bh * width
    const redMat = new THREE.MeshLambertMaterial({ color: 0xb43930 })
    const redBox = new THREE.Mesh(
      new THREE.ExtrudeGeometry(roundedRectShape(boxW, boxH, 0.2), {
        depth: 0.42,
        bevelEnabled: true,
        bevelThickness: 0.065,
        bevelSize: 0.055,
        bevelSegments: 2,
      }),
      redMat
    )
    redBox.position.set((bx + bw * 0.5) * width, (by + bh * 0.5) * width, 0)
    redBox.castShadow = true
    redBox.receiveShadow = true
    sig.add(redBox)

    const darkMat = new THREE.MeshLambertMaterial({ color: 0x1e2c21 })
    const lightMat = new THREE.MeshLambertMaterial({ color: 0xf7f5ef })
    const glyphOpts = (depth, bevel) => ({
      depth,
      bevelEnabled: true,
      bevelThickness: bevel,
      bevelSize: bevel * 0.72,
      bevelSegments: 2,
    })

    for (const spec of XELERIT_SHAPES.dark) {
      const m = new THREE.Mesh(new THREE.ExtrudeGeometry(shapeFromRing(spec, width), glyphOpts(0.4, 0.055)), darkMat)
      m.position.z = 0.02
      m.castShadow = true
      sig.add(m)
    }
    for (const spec of XELERIT_SHAPES.light) {
      const m = new THREE.Mesh(new THREE.ExtrudeGeometry(shapeFromRing(spec, width), glyphOpts(0.28, 0.042)), lightMat)
      m.position.z = 0.44
      m.castShadow = true
      sig.add(m)
    }
    return sig
  }

  // 7. Olivia Business Centre — szklane pawilony frontowe wzdłuż al. Grunwaldzkiej (Olivia Four / Six / Prime / Gate)
  if (places.obc) {
    const [ox, oz] = places.obc.pt
    const obc = new THREE.Group()
    obc.position.set(ox - 2.6, 0, oz - 0.9)
    obc.rotation.y = OBC_ROT

    const wings = [
      { x: -10.2, y: 2.7, z: 0.6, w: 7.4, h: 5.4, d: 4.8, slabs: [1.5, 3.0, 4.5] },
      { x: -0.6, y: 3.1, z: 0.4, w: 10.6, h: 6.2, d: 5.2, slabs: [1.7, 3.3, 4.9] },
      { x: 9.8, y: 3.8, z: -0.4, w: 7.8, h: 7.6, d: 5.4, slabs: [1.8, 3.5, 5.2, 6.7] },
    ]
    for (const wg of wings) {
      const body = new THREE.Mesh(new THREE.BoxGeometry(wg.w, wg.h, wg.d), darkGlassMat)
      body.position.set(wg.x, wg.y, wg.z)
      body.castShadow = true
      body.receiveShadow = true
      obc.add(body)
      for (const sy of wg.slabs) {
        const slab = new THREE.Mesh(new THREE.BoxGeometry(wg.w + 0.16, 0.28, wg.d + 0.16), stoneMat)
        slab.position.set(wg.x, sy, wg.z)
        obc.add(slab)
      }
      // Wyraźnie wystająca attyka dachowa ponad powierzchnię szkła (bez z-fightingu)
      const parapet = new THREE.Mesh(new THREE.BoxGeometry(wg.w + 0.16, 0.36, wg.d + 0.16), stoneMat)
      parapet.position.set(wg.x, wg.h + 0.1, wg.z)
      parapet.castShadow = true
      parapet.receiveShadow = true
      obc.add(parapet)
    }

    // Strefa wejścia od al. Grunwaldzkiej (przystanek i plac przed kompleksem)
    const canopy = new THREE.Mesh(new THREE.BoxGeometry(5.6, 0.26, 1.7), frameMat)
    canopy.position.set(-0.6, 1.55, 3.5)
    canopy.castShadow = true
    const lobby = new THREE.Mesh(new THREE.BoxGeometry(4.6, 1.45, 0.8), glassMat)
    lobby.position.set(-0.6, 0.72, 3.0)
    obc.add(canopy, lobby)
    grp.add(obc)
  }

  // 8. Olivia Star — najwyższy wieżowiec kompleksu ze skośną koroną, dwiema iglicami i rzeźbionym logo 3D Xelerit
  if (places.olivia_star) {
    const [sx, sz] = places.olivia_star.pt
    const star = new THREE.Group()
    star.position.set(sx - 1.6, 0, sz - 0.8)
    star.rotation.y = OBC_ROT

    const tw = 11.2
    const th = 22.8
    const td = 7.4

    // Podium i ogród zimowy Olivia Garden przy podstawie
    const podium = new THREE.Mesh(new THREE.BoxGeometry(12.6, 2.8, 9.2), glassMat)
    podium.position.set(0, 1.4, 0)
    podium.castShadow = true
    const gardenRoof = new THREE.Mesh(new THREE.BoxGeometry(11.6, 0.42, 8.2), new THREE.MeshLambertMaterial({ color: 0x4b7d4c }))
    gardenRoof.position.set(0, 2.95, 0)

    // Główna przeszklona wieża Olivia Star
    const shaft = new THREE.Mesh(new THREE.BoxGeometry(tw, th, td), glassMat)
    shaft.position.set(0, th * 0.5, 0)
    shaft.castShadow = true
    shaft.receiveShadow = true
    star.add(podium, gardenRoof, shaft)

    // Taras widokowy i skośna korona spójna kolorystycznie ze szklaną wieżą
    const obsDeck = new THREE.Mesh(new THREE.BoxGeometry(tw - 0.04, 1.9, td - 0.04), darkGlassMat)
    obsDeck.position.set(0, th + 0.9, 0)
    obsDeck.castShadow = true
    star.add(obsDeck)

    const crownShape = new THREE.Shape()
    crownShape.moveTo(-tw * 0.5, 0)
    crownShape.lineTo(tw * 0.5, 0)
    crownShape.lineTo(tw * 0.5, 1.55)
    crownShape.lineTo(-tw * 0.5, 4.15)
    crownShape.closePath()
    const slantCrown = new THREE.Mesh(
      new THREE.ExtrudeGeometry(crownShape, { depth: td, bevelEnabled: false }),
      glassMat
    )
    slantCrown.position.set(0, th + 1.65, -td * 0.5)
    slantCrown.castShadow = true
    star.add(slantCrown)

    // Pasy stropów oraz ciągłe żebra pionowe sięgające skośnej linii dachu (jak na prawdziwym Olivia Star)
    for (const fy of [5.8, 9.2, 12.6, 15.7, 19.65, 22.8]) {
      const rib = new THREE.Mesh(new THREE.BoxGeometry(tw + 0.14, 0.22, td + 0.14), frameMat)
      rib.position.set(0, fy, 0)
      star.add(rib)
    }
    for (const rx of [-5.15, -3.7, -2.25, -0.75, 0.75, 2.25, 3.7, 5.15]) {
      const tSlope = (tw * 0.5 - rx) / tw
      const finH = th + 1.65 + 1.55 + tSlope * 2.6
      const fin = new THREE.Mesh(new THREE.BoxGeometry(0.24, finH, td + 0.28), stoneMat)
      fin.position.set(rx, finH * 0.5, 0)
      star.add(fin)
    }

    // Dwie charakterystyczne smukłe iglice na dachu
    for (const ax of [-1.25, 1.25]) {
      const baseMast = new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.2, 2.2, 8), stoneMat)
      baseMast.position.set(ax, th + 3.9, 0)
      const tipMast = new THREE.Mesh(new THREE.CylinderGeometry(0.06, 0.12, 3.0, 8), stoneMat)
      tipMast.position.set(ax, th + 6.2, 0)
      star.add(baseMast, tipMast)
    }

    // Zintegrowany kamienno-szałwiowy fryz architektoniczny dookoła całego wieżowca + litery 3D Xelerit wprost na elewacji
    const friezeY = 17.65
    const galleryBand = new THREE.Mesh(new THREE.BoxGeometry(tw + 0.38, 3.75, td + 0.38), stoneMat)
    galleryBand.position.set(0, friezeY, 0)
    galleryBand.castShadow = true
    galleryBand.receiveShadow = true
    star.add(galleryBand)

    for (const rimY of [friezeY - 1.94, friezeY + 1.94]) {
      const rim = new THREE.Mesh(new THREE.BoxGeometry(tw + 0.44, 0.18, td + 0.44), frameMat)
      rim.position.set(0, rimY, 0)
      star.add(rim)
    }

    const xelerit3d = buildXelerit3DSculpture(9.5)
    xelerit3d.position.set(0, friezeY, td * 0.5 + 0.19)
    star.add(xelerit3d)

    grp.add(star)
  }

  // 9. Hala Olivia (owalne sklepienie łupinowe tuż przed OBC)
  if (places.hala_olivia) {
    const [hx, hz] = places.hala_olivia.pt
    const hala = new THREE.Group()
    hala.position.set(hx - 1.8, 0, hz - 0.5)
    hala.rotation.y = OBC_ROT

    const plinth = new THREE.Mesh(new THREE.BoxGeometry(9.6, 2.2, 8.0), new THREE.MeshLambertMaterial({ color: 0xe2e6d9 }))
    plinth.position.set(0, 1.1, 0)
    plinth.castShadow = true
    plinth.receiveShadow = true
    const portico = new THREE.Mesh(new THREE.BoxGeometry(6.8, 1.4, 0.7), frameMat)
    portico.position.set(0, 0.7, 4.1)
    const vault = new THREE.Mesh(new THREE.CylinderGeometry(4.1, 4.1, 9.8, 24), new THREE.MeshLambertMaterial({ color: 0xf4f3ec }))
    vault.rotation.z = Math.PI / 2
    vault.scale.set(0.56, 1.0, 0.96)
    vault.position.set(0, 1.3, 0)
    vault.castShadow = true
    hala.add(plinth, portico, vault)
    grp.add(hala)
  }

  // 10. McDonald's (róg ul. prof. Marii Janion i Al. Grunwaldzkiej)
  if (places.mcdonalds) {
    const [mx, mz] = places.mcdonalds.pt
    const mc = new THREE.Group()
    mc.position.set(mx - 1.2, 0, mz - 0.4)
    mc.rotation.y = OBC_ROT

    const pav = new THREE.Mesh(new THREE.BoxGeometry(4.2, 1.75, 3.2), new THREE.MeshLambertMaterial({ color: 0x35312c }))
    pav.position.set(0, 0.88, 0)
    pav.castShadow = true
    const fascia = new THREE.Mesh(new THREE.BoxGeometry(4.45, 0.34, 3.45), new THREE.MeshLambertMaterial({ color: 0x265e37 }))
    fascia.position.set(0, 1.85, 0)
    const pole = new THREE.Mesh(new THREE.BoxGeometry(0.32, 4.6, 0.32), new THREE.MeshLambertMaterial({ color: 0x3e3b37 }))
    pole.position.set(1.9, 2.3, 2.15)
    pole.castShadow = true
    const mcSign = new THREE.Mesh(
      new THREE.BoxGeometry(1.55, 1.35, 0.24),
      new THREE.MeshBasicMaterial({ map: mcdonaldsTexture(), toneMapped: false })
    )
    mcSign.position.set(1.9, 4.8, 2.15)
    mc.add(pav, fascia, pole, mcSign)
    grp.add(mc)
  }

  // 11. Alchemia (kompleks biurowy dalej na południe wzdłuż Al. Grunwaldzkiej)
  if (places.alchemia) {
    const [ax, az] = places.alchemia.pt
    const al = new THREE.Group()
    al.position.set(ax, 0, az)
    al.rotation.y = OBC_ROT
    for (let i = 0; i < 3; i++) {
      const blk = new THREE.Mesh(new THREE.BoxGeometry(5.6, 6.2 + (i % 2) * 2.2, 4.4), glassMat)
      blk.position.set((i - 1) * 7.2, 3.1 + (i % 2) * 1.1, 0)
      blk.castShadow = true
      al.add(blk)
    }
    grp.add(al)
  }

  scene.add(grp)
  return grp
}

/** Buduje mapę kolizji ulic i wody, aby proceduralna zabudowa nie wchodziła na prawdziwe drogi. */
function buildOccupancyGrid(roads, coast) {
  const CELL = 3.2
  const occupied = new Set()
  const mark = (x, z, pad = 1) => {
    const gx = Math.round(x / CELL)
    const gz = Math.round(z / CELL)
    for (let ix = -pad; ix <= pad; ix++) {
      for (let iz = -pad; iz <= pad; iz++) {
        occupied.add(`${gx + ix},${gz + iz}`)
      }
    }
  }

  const rasterLine = (pts, step = 1.6, pad = 1) => {
    for (let i = 0; i < pts.length - 1; i++) {
      const [x0, z0] = pts[i]
      const [x1, z1] = pts[i + 1]
      const d = Math.hypot(x1 - x0, z1 - z0)
      const n = Math.max(1, Math.ceil(d / step))
      for (let k = 0; k <= n; k++) {
        const u = k / n
        mark(x0 + (x1 - x0) * u, z0 + (z1 - z0) * u, pad)
      }
    }
  }

  for (const p of roads.arterial) rasterLine(p, 1.6, 2)
  for (const p of roads.local) rasterLine(p, 1.8, 1)
  rasterLine(coast.canal, 2.0, 4)

  // Linia brzegowa - od wybrzeża na północ to plaża i Bałtyk
  const coastLimitZ = (x) => {
    // Interpolacja linii plaży
    const b = coast.beach
    if (x <= b[0][0]) return b[0][1]
    if (x >= b[b.length - 1][0]) return b[b.length - 1][1]
    for (let i = 0; i < b.length - 1; i++) {
      if (x >= b[i][0] && x <= b[i + 1][0]) {
        const u = (x - b[i][0]) / Math.max(1e-4, b[i + 1][0] - b[i][0])
        return b[i][1] + (b[i + 1][1] - b[i][1]) * u
      }
    }
    return -300
  }

  return {
    isFree(x, z) {
      if (z < coastLimitZ(x) + 6) return false
      const gx = Math.round(x / CELL)
      const gz = Math.round(z / CELL)
      return !occupied.has(`${gx},${gz}`)
    },
  }
}

export function createWorld(scene, data, assets = {}) {
  const rand = makeRng(20261116)
  scene.background = new THREE.Color(COL.paper)
  scene.fog = new THREE.Fog(COL.paper, 440, 1080)

  scene.add(new THREE.HemisphereLight(0xffffff, 0xc3d1b3, 1.38))
  const sun = new THREE.DirectionalLight(0xfff5e4, 1.48)
  sun.position.set(-220, 310, 180)
  sun.castShadow = true
  sun.shadow.mapSize.set(2048, 2048)
  Object.assign(sun.shadow.camera, { left: -540, right: 480, top: 480, bottom: -520, near: 20, far: 980 })
  sun.shadow.bias = -0.0005
  scene.add(sun)

  // Płyta bazowa
  const ground = new THREE.Mesh(
    new THREE.PlaneGeometry(3400, 3400),
    new THREE.MeshLambertMaterial({ color: COL.ground })
  )
  ground.rotation.x = -Math.PI / 2
  ground.receiveShadow = true
  scene.add(ground)

  // Morze, plaża, kanał i molo w Brzeźnie
  const seaShape = new THREE.Shape()
  data.coast.sea.forEach(([x, z], i) => (i === 0 ? seaShape.moveTo(x, -z) : seaShape.lineTo(x, -z)))
  seaShape.closePath()
  const seaMesh = new THREE.Mesh(
    new THREE.ShapeGeometry(seaShape),
    new THREE.MeshLambertMaterial({ color: COL.water })
  )
  seaMesh.rotation.x = -Math.PI / 2
  seaMesh.position.y = 0.08
  scene.add(seaMesh)

  // Plaża wzdłuż brzegu
  const sandGeo = buildRoadRibbonGeometry([data.coast.beach], 9.0, 0.12)
  scene.add(new THREE.Mesh(sandGeo, new THREE.MeshLambertMaterial({ color: COL.sand, side: THREE.DoubleSide })))

  // Prawdziwa zabudowa i wody z OSM (data/buildings.json); bez pliku zostaje zabudowa proceduralna
  const city = data.city ? buildCity(scene, data.city, projLL) : null

  // Kanał Portowy / Motława
  const canalGeo = buildRoadRibbonGeometry([data.coast.canal], 8.5, 0.1)
  if (!city) scene.add(new THREE.Mesh(canalGeo, new THREE.MeshLambertMaterial({ color: COL.water, side: THREE.DoubleSide })))

  // Molo w Brzeźnie
  if (data.coast.pier && data.coast.pier.length === 2) {
    const [p0, p1] = data.coast.pier
    const pierGeo = buildRoadRibbonGeometry([[p0, p1]], 1.4, 0.45)
    scene.add(new THREE.Mesh(pierGeo, new THREE.MeshLambertMaterial({ color: 0xc9b592, side: THREE.DoubleSide })))
  }

  // Animowane fale Zatoki Gdańskiej
  const waves = []
  for (let i = 0; i < 22; i++) {
    const w = new THREE.Mesh(
      new THREE.PlaneGeometry(18 + rand() * 32, 0.7),
      new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.58 })
    )
    w.rotation.x = -Math.PI / 2
    w.userData = {
      x: -220 + rand() * 520,
      z: -330 - rand() * 190,
      spd: 0.35 + rand() * 0.45,
      ph: rand() * Math.PI * 2,
    }
    w.position.set(w.userData.x, 0.16, w.userData.z)
    scene.add(w)
    waves.push(w)
  }

  // Prawdziwe drogi OSM (3 warstwy = 3 wywołania rysowania)
  const localMesh = new THREE.Mesh(
    buildRoadRibbonGeometry(data.roads.local, 0.85, 0.18),
    new THREE.MeshLambertMaterial({ color: 0xf1efe7, side: THREE.DoubleSide })
  )
  localMesh.receiveShadow = true
  scene.add(localMesh)

  const arterialMesh = new THREE.Mesh(
    buildRoadRibbonGeometry(data.roads.arterial, 1.45, 0.24),
    new THREE.MeshLambertMaterial({ color: 0xfbfaf6, side: THREE.DoubleSide })
  )
  arterialMesh.receiveShadow = true
  scene.add(arterialMesh)

  const footMesh = new THREE.Mesh(
    buildRoadRibbonGeometry(data.roads.foot, 0.34, 0.21),
    new THREE.MeshLambertMaterial({ color: 0xd6dfca, side: THREE.DoubleSide })
  )
  scene.add(footMesh)

  // Zabudowa miejska dopasowana do wolnych działek między prawdziwymi ulicami
  const occ = buildOccupancyGrid(data.roads, data.coast)
  const bldSpecs = []
  const treeSpecs = []
  const palette = [0xe9eee3, 0xdde5d2, 0xf2efe6, 0xd0dbc3, 0xe7dfd0, 0xf6f4ec].map((c) => new THREE.Color(c))

  for (let x = -380; x <= 280; x += 6.2) {
    for (let z = -460; z <= 400; z += 6.2) {
      const px = x + (rand() - 0.5) * 1.4
      const pz = z + (rand() - 0.5) * 1.4
      if (!occ.isFree(px, pz)) continue
      // Zachowaj czyste otoczenie dla dedykowanych obiektów OBC / Hali Olivia / McDonald's / Alchemii
      if (Math.hypot(px + 298, pz + 214) < 28 || Math.hypot(px + 311, pz + 137) < 15) continue

      // Gęstsza i wyższa zabudowa w Śródmieściu (180, 310) i Wrzeszczu (-115, 10)
      const dCenter = Math.hypot(px - 185, pz - 325)
      const dWrzeszcz = Math.hypot(px + 115, pz - 12)
      const dZaspa = Math.hypot(px + 75, pz + 210)
      const dOliwa = Math.hypot(px + 305, pz + 225)
      const density = Math.max(
        Math.max(0, 1 - dCenter / 180),
        Math.max(0, 1 - dWrzeszcz / 160),
        Math.max(0, 0.7 - dZaspa / 220),
        Math.max(0, 0.75 - dOliwa / 150)
      )

      if (rand() < 0.14) {
        if (!city || !city.isOccupied(px, pz)) treeSpecs.push([px, pz, 0.8 + rand() * 0.7])
        continue
      }
      if (city) continue
      if (rand() > 0.38 + density * 0.48) continue

      const w = 2.6 + rand() * 2.2
      const d = 2.6 + rand() * 2.2
      const h = 1.6 + rand() * (3.2 + density * 6.5) + (rand() < 0.04 ? 6.0 : 0)
      const col = palette[Math.floor(rand() * palette.length)]
      bldSpecs.push({ x: px, z: pz, w, d, h, col, rot: (rand() - 0.5) * 0.15 })
    }
  }

  const bldMesh = new THREE.InstancedMesh(
    new THREE.BoxGeometry(1, 1, 1),
    new THREE.MeshLambertMaterial({ color: 0xffffff }),
    bldSpecs.length
  )
  const dummy = new THREE.Object3D()
  bldSpecs.forEach((b, i) => {
    dummy.position.set(b.x, b.h / 2 + 0.1, b.z)
    dummy.rotation.set(0, b.rot, 0)
    dummy.scale.set(b.w, b.h, b.d)
    dummy.updateMatrix()
    bldMesh.setMatrixAt(i, dummy.matrix)
    bldMesh.setColorAt(i, b.col)
  })
  bldMesh.castShadow = true
  bldMesh.receiveShadow = true
  scene.add(bldMesh)

  const treeMesh = new THREE.InstancedMesh(
    new THREE.ConeGeometry(0.95, 2.3, 7),
    new THREE.MeshLambertMaterial({ color: 0x6f9a5c }),
    treeSpecs.length
  )
  treeSpecs.forEach(([tx, tz, ts], i) => {
    dummy.position.set(tx, ts * 1.15 + 0.1, tz)
    dummy.rotation.set(0, 0, 0)
    dummy.scale.set(ts, ts, ts)
    dummy.updateMatrix()
    treeMesh.setMatrixAt(i, dummy.matrix)
  })
  treeMesh.castShadow = true
  scene.add(treeMesh)

  addLandmarks(scene, data.places, assets, Boolean(city))

  // Statyczne przystanki z rozkładu (delikatne punkty orientacyjne w tle)
  const bgStops = new THREE.InstancedMesh(
    new THREE.CylinderGeometry(0.42, 0.42, 0.18, 10),
    new THREE.MeshBasicMaterial({ color: 0x7b8f6e, transparent: true, opacity: 0.45 }),
    data.stops.length
  )
  data.stops.forEach((st, i) => {
    dummy.position.set(st.pt[0], 0.3, st.pt[1])
    dummy.rotation.set(0, 0, 0)
    dummy.scale.set(1, 1, 1)
    dummy.updateMatrix()
    bgStops.setMatrixAt(i, dummy.matrix)
  })
  scene.add(bgStops)

  // Trasy aktywne i pulsujące paciorki przepływu
  const routes = {}
  const FLOW_BEADS = 14
  const beadGeo = new THREE.SphereGeometry(0.68, 10, 8)
  const registerRoute = (id, pts2d, color, { radius = 1.15, y = 0.72, seg = 280 } = {}) => {
    const path = buildSmoothPath(pts2d, 0, 2.2)
    const outlineGeo = new THREE.TubeGeometry(path, seg, radius * 1.44, 8, false)
    const outlineMat = new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.94 })
    const outline = new THREE.Mesh(outlineGeo, outlineMat)
    outline.scale.y = 0.16
    outline.position.y = y - 0.06
    outline.visible = false
    scene.add(outline)

    const coreGeo = new THREE.TubeGeometry(path, seg, radius, 8, false)
    const coreMat = new THREE.MeshBasicMaterial({ color, transparent: true, toneMapped: false })
    const core = new THREE.Mesh(coreGeo, coreMat)
    core.scale.y = 0.28
    core.position.y = y + 0.09
    core.visible = false
    scene.add(core)

    const beads = new THREE.InstancedMesh(
      beadGeo,
      new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.94 }),
      FLOW_BEADS
    )
    beads.visible = false
    beads.count = 0
    scene.add(beads)

    routes[id] = {
      path,
      y,
      seg,
      per: 8 * 6,
      outline,
      outlineMat,
      core,
      coreMat,
      beads,
    }
  }

  // Ścieżki piesze (kropki na grafie ulic)
  const walks = {}
  const WALK_N = 48
  const registerWalk = (id, pts2d, color = COL.walk) => {
    const path = buildSmoothPath(pts2d, 0.55, 1.0)
    const im = new THREE.InstancedMesh(
      new THREE.CylinderGeometry(0.45, 0.45, 0.25, 12),
      new THREE.MeshBasicMaterial({ color }),
      WALK_N
    )
    for (let i = 0; i < WALK_N; i++) {
      const p = path.getPointAt(i / (WALK_N - 1))
      dummy.position.copy(p)
      dummy.rotation.set(0, 0, 0)
      dummy.scale.set(1, 1, 1)
      dummy.updateMatrix()
      im.setMatrixAt(i, dummy.matrix)
    }
    im.visible = false
    im.count = 0
    scene.add(im)
    walks[id] = { im, path }
  }

  // Słupki przystankowe (wyróżnione w scenach)
  const STOP_MAX = 24
  const stopDisc = new THREE.InstancedMesh(
    new THREE.CylinderGeometry(1.5, 1.5, 0.28, 20),
    new THREE.MeshBasicMaterial({ color: 0xffffff }),
    STOP_MAX
  )
  const stopPole = new THREE.InstancedMesh(
    new THREE.CylinderGeometry(0.18, 0.18, 4.2, 8),
    new THREE.MeshLambertMaterial({ color: COL.forest }),
    STOP_MAX
  )
  const stopSign = new THREE.InstancedMesh(
    new THREE.BoxGeometry(2.2, 1.4, 0.28),
    new THREE.MeshLambertMaterial({ color: COL.cta }),
    STOP_MAX
  )
  for (const m of [stopDisc, stopPole, stopSign]) {
    m.visible = false
    m.count = 0
    scene.add(m)
  }

  // Pierścienie radarowe (GPS / przystanki w pobliżu / zagrożona przesiadka)
  const RINGS_MAX = 8
  const rings = []
  for (let i = 0; i < RINGS_MAX; i++) {
    const r = new THREE.Mesh(
      new THREE.RingGeometry(0.78, 1.0, 48),
      new THREE.MeshBasicMaterial({ color: COL.cta, transparent: true, opacity: 0, side: THREE.DoubleSide })
    )
    r.rotation.x = -Math.PI / 2
    r.position.y = 0.52
    r.visible = false
    scene.add(r)
    rings.push(r)
  }

  // Piny A, B, B2, C
  const pins = {}
  const mkPin = (name, letter, color) => {
    const gr = new THREE.Group()
    const stem = new THREE.Mesh(
      new THREE.CylinderGeometry(0.32, 0.32, 12.5, 8),
      new THREE.MeshLambertMaterial({ color })
    )
    stem.position.y = 6.25
    const sp = new THREE.Sprite(
      new THREE.SpriteMaterial({
        map: letterTexture(letter, '#' + new THREE.Color(color).getHexString()),
        depthTest: false,
        transparent: true,
      })
    )
    sp.scale.set(9.2, 9.2, 1)
    sp.position.y = 15.8
    sp.renderOrder = 12
    const ring = new THREE.Mesh(
      new THREE.RingGeometry(2.6, 3.6, 40),
      new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0.55, side: THREE.DoubleSide })
    )
    ring.rotation.x = -Math.PI / 2
    ring.position.y = 0.45
    gr.add(stem, sp, ring)
    gr.visible = false
    scene.add(gr)
    pins[name] = { gr, stem, ring, sp }
  }
  mkPin('A', 'A', COL.forest)
  mkPin('B', 'B', COL.cta)
  mkPin('B2', 'B', COL.cta)
  mkPin('C', 'C', COL.sage)

  // Pojazdy
  const vehicles = {}
  const registerVehicle = (id, kind, color) => {
    const v = kind === 'tram' ? makeArticulatedTram(color) : makeBus(color)
    v.root.scale.setScalar(1.35)
    v.root.visible = false
    scene.add(v.root)
    vehicles[id] = { ...v, pos: new THREE.Vector3(), kind }
  }

  // Samochody korka (do sceny `problem`)
  const CARS_N = 18
  const cars = new THREE.InstancedMesh(
    new THREE.BoxGeometry(2.1, 1.15, 1.1),
    new THREE.MeshLambertMaterial({ color: COL.amber }),
    CARS_N
  )
  cars.visible = false
  cars.count = 0
  cars.castShadow = true
  scene.add(cars)

  // Pomocnik wysokości fali budynków (dla intro)
  let currentRise = 1
  const applyBuildingRise = (rise, originX = 176, originZ = 309) => {
    if (Math.abs(rise - currentRise) < 1e-4 && rise === 1) return
    currentRise = rise
    if (city) city.setRise(rise, originX, originZ)
    bldSpecs.forEach((b, i) => {
      const dist = Math.hypot(b.x - originX, b.z - originZ)
      const delay = Math.min(0.65, dist / 950)
      const k = Math.max(0.01, Math.min(1, (rise - delay) / (1 - delay)))
      const ease = 1 - Math.pow(1 - k, 3)
      const h = b.h * ease
      dummy.position.set(b.x, h / 2 + 0.1, b.z)
      dummy.rotation.set(0, b.rot, 0)
      dummy.scale.set(b.w, h, b.d)
      dummy.updateMatrix()
      bldMesh.setMatrixAt(i, dummy.matrix)
    })
    bldMesh.instanceMatrix.needsUpdate = true
  }

  const api = {
    routes,
    walks,
    pins,
    vehicles,
    registerRoute,
    registerWalk,
    registerVehicle,
    beginFrame() {
      for (const r of Object.values(routes)) {
        r.outline.visible = false
        r.core.visible = false
        r.beads.visible = false
      }
      for (const w of Object.values(walks)) {
        w.im.visible = false
        w.im.count = 0
      }
      for (const m of [stopDisc, stopPole, stopSign, cars]) {
        m.visible = false
        m.count = 0
      }
      for (const p of Object.values(pins)) p.gr.visible = false
      for (const v of Object.values(vehicles)) v.root.visible = false
      for (const r of rings) r.visible = false
      if (currentRise !== 1) applyBuildingRise(1)
    },
    update(t) {
      if (city) city.update(t)
      for (const w of waves) {
        w.position.x = w.userData.x + Math.sin(t * w.userData.spd + w.userData.ph) * 8
      }
    },
    setBuildingRise(k, ox = 176, oz = 309) {
      applyBuildingRise(k, ox, oz)
    },
    showRoute(id, prog, alpha = 1, flowTime = null) {
      const r = routes[id]
      if (!r) return
      const pr = Math.max(0, Math.min(1, prog))
      if (pr <= 0.002 || alpha <= 0.01) return
      r.outline.visible = true
      r.core.visible = true
      r.outlineMat.opacity = alpha * 0.9
      r.coreMat.opacity = alpha
      const count = Math.max(1, Math.floor(pr * r.seg)) * r.per
      r.outline.geometry.setDrawRange(0, count)
      r.core.geometry.setDrawRange(0, count)

      if (flowTime !== null && pr > 0.12 && alpha > 0.4) {
        r.beads.visible = true
        r.beads.count = FLOW_BEADS
        for (let i = 0; i < FLOW_BEADS; i++) {
          const u = ((flowTime * 0.22 + i / FLOW_BEADS) % 1) * pr
          const pt = r.path.getPointAt(u)
          dummy.position.set(pt.x, pt.y + r.y + 0.42, pt.z)
          dummy.rotation.set(0, 0, 0)
          const pulse = 0.72 + 0.28 * Math.sin(flowTime * 5 + i)
          dummy.scale.setScalar(pulse)
          dummy.updateMatrix()
          r.beads.setMatrixAt(i, dummy.matrix)
        }
        r.beads.instanceMatrix.needsUpdate = true
      }
    },
    showWalk(id, prog) {
      const w = walks[id]
      if (!w) return
      const c = Math.floor(Math.max(0, Math.min(1, prog)) * WALK_N)
      if (c > 0) {
        w.im.visible = true
        w.im.count = c
      }
    },
    showPin(name, v, pt2d, scaleMul = 1) {
      const p = pins[name]
      if (!p) return
      const x = Math.max(0, Math.min(1, v))
      if (x <= 0.002) return
      p.gr.visible = true
      const e = easeOutBack(x)
      p.gr.position.set(pt2d[0], (1 - x) * 28, pt2d[1])
      p.gr.scale.setScalar(Math.max(0.01, e) * scaleMul)
      p.sp.material.opacity = Math.min(1, x * 2.8)
    },
    pulsePin(name, t) {
      const r = pins[name]?.ring
      if (!r) return
      const k = (t * 0.75) % 1
      r.scale.setScalar(1 + k * 2.2)
      r.material.opacity = 0.6 * (1 - k)
    },
    fitLabelsToCamera(camera, w, h) {
      if (city) city.fitLabels(camera, w, h)
    },
    fitPinsToCamera(camera) {
      for (const p of Object.values(pins)) {
        if (!p.gr.visible) continue
        const d = camera.position.distanceTo(p.gr.position)
        const sc = Math.min(1.05, Math.max(0.38, d / 260))
        p.stem.scale.y = sc
        p.stem.position.y = 6.25 * sc
        p.sp.position.y = 15.8 * sc
        p.sp.scale.set(9.2 * sc, 9.2 * sc, 1)
      }
    },
    showVehicle(vehId, routeId, u, on = true) {
      const v = vehicles[vehId]
      const r = routes[routeId]
      if (!v || !r || !on) return
      const uu = Math.max(0, Math.min(1, u))
      v.root.visible = true
      if (v.modules) {
        // 3 człony przegubowe rozłożone wzdłuż krzywej
        v.root.position.set(0, 0, 0)
        v.root.rotation.set(0, 0, 0)
        const offsets = [0.012, 0, -0.012]
        v.modules.forEach((mod, idx) => {
          const ui = Math.max(0, Math.min(1, uu + offsets[idx]))
          const pt = r.path.getPointAt(ui)
          const tg = r.path.getTangentAt(ui)
          mod.position.set(pt.x / 1.35, 0, pt.z / 1.35)
          mod.rotation.y = Math.atan2(-tg.z, tg.x)
        })
        const centerPt = r.path.getPointAt(uu)
        v.pos.copy(centerPt)
      } else {
        const pt = r.path.getPointAt(uu)
        const tg = r.path.getTangentAt(uu)
        v.root.position.set(pt.x, 0, pt.z)
        v.root.rotation.y = Math.atan2(-tg.z, tg.x)
        v.pos.copy(pt)
      }
    },
    vehicleWorldPos(vehId, h = 5.5) {
      const v = vehicles[vehId]
      if (!v) return new THREE.Vector3(0, h, 0)
      return new THREE.Vector3(v.pos.x, h, v.pos.z)
    },
    routeWorldPos(routeId, u, h = 4.0) {
      const r = routes[routeId]
      if (!r) return new THREE.Vector3(0, h, 0)
      const pt = r.path.getPointAt(Math.max(0, Math.min(1, u)))
      return new THREE.Vector3(pt.x, h, pt.z)
    },
    showStops(pts2d, prog = 1) {
      const n = Math.min(pts2d.length, STOP_MAX)
      const c = Math.floor(Math.max(0, Math.min(1, prog)) * n)
      if (!c) return
      for (let i = 0; i < c; i++) {
        const [sx, sz] = pts2d[i]
        dummy.rotation.set(0, 0, 0)
        dummy.scale.set(1, 1, 1)
        dummy.position.set(sx, 0.35, sz)
        dummy.updateMatrix()
        stopDisc.setMatrixAt(i, dummy.matrix)
        dummy.position.set(sx, 2.2, sz)
        dummy.updateMatrix()
        stopPole.setMatrixAt(i, dummy.matrix)
        dummy.position.set(sx, 4.4, sz)
        dummy.updateMatrix()
        stopSign.setMatrixAt(i, dummy.matrix)
      }
      for (const m of [stopDisc, stopPole, stopSign]) {
        m.count = c
        m.visible = true
        m.instanceMatrix.needsUpdate = true
      }
    },
    showRing(i, pt2d, k, color = COL.cta, maxSize = 14) {
      const r = rings[i]
      if (!r) return
      r.visible = true
      r.position.set(pt2d[0], 0.55, pt2d[1])
      r.scale.setScalar(1.4 + k * maxSize)
      r.material.opacity = 0.65 * (1 - k)
      r.material.color.set(color)
    },
    showTraffic(routeId, prog, uStart = 0.3, uEnd = 0.68) {
      const r = routes[routeId]
      if (!r) return
      const c = Math.floor(Math.max(0, Math.min(1, prog)) * CARS_N)
      if (!c) return
      for (let i = 0; i < c; i++) {
        const u = uStart + (i / CARS_N) * (uEnd - uStart)
        const p = r.path.getPointAt(u)
        const tg = r.path.getTangentAt(u)
        const side = i % 2 ? 1.55 : -1.55
        dummy.position.set(p.x - tg.z * side, 0.72, p.z + tg.x * side)
        dummy.rotation.set(0, Math.atan2(-tg.z, tg.x), 0)
        dummy.scale.set(1, 1, 1)
        dummy.updateMatrix()
        cars.setMatrixAt(i, dummy.matrix)
      }
      cars.count = c
      cars.visible = true
      cars.instanceMatrix.needsUpdate = true
    },
  }

  return api
}
