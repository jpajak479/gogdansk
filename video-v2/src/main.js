// Główny silnik deterministycznego renderu: łączy world.js, camera.js, scenes.js, napisy i przejścia.
import * as THREE from 'three'
import { createWorld } from './world.js'
import { applyCameraPose, clamp, easeOutCubic, pickActiveCaption, projectToScreen, smooth } from './camera.js'
import { buildSceneRegistry, setupWorldData } from './scenes.js'

const W = 1920
const H = 1080
const easeOutBack = (x) => {
  const c1 = 1.70158
  const c3 = c1 + 1
  return 1 + c3 * Math.pow(x - 1, 3) + c1 * Math.pow(x - 1, 2)
}

const mk = (html) => {
  const d = document.createElement('div')
  d.innerHTML = html.trim()
  return d.firstElementChild
}

const canvas = document.getElementById('gl')
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, preserveDrawingBuffer: true })
renderer.setPixelRatio(1)
renderer.setSize(W, H, false)
renderer.shadowMap.enabled = true
renderer.shadowMap.type = THREE.PCFSoftShadowMap

const threeScene = new THREE.Scene()
const camera = new THREE.PerspectiveCamera(36, W / H, 8, 2800)
const uiRoot = document.getElementById('ui')

class SceneController {
  constructor(info, n, total) {
    Object.assign(this, info)
    this.n = n
    this.total = total
    this.items = []
    this.cam = []
    this.el = document.createElement('section')
    this.el.className = 'scene'
    this.el.style.display = 'none'
    uiRoot.appendChild(this.el)
  }

  add(html, opts = {}) {
    const el = typeof html === 'string' ? mk(html) : html
    el.classList.add('it')
    if (opts.follow) {
      el.classList.add('it--follow')
    } else {
      for (const k of ['left', 'top', 'right', 'bottom']) {
        if (opts[k] !== undefined) el.style[k] = typeof opts[k] === 'number' ? `${opts[k]}px` : opts[k]
      }
    }
    this.el.appendChild(el)
    this.items.push({
      el,
      a: opts.a ?? 0.03,
      b: opts.b ?? 0.93,
      d: opts.d ?? 0.05,
      fx: opts.fx ?? 'up',
      follow: opts.follow || null,
    })
    return el
  }

  head(kicker, title) {
    this.add(
      `<div class="scene-head"><div class="kicker">${kicker}</div><h1 class="title">${title}</h1></div>`,
      { left: '4.5rem', top: '3.25rem', a: 0.01, b: 0.93, d: 0.04, fx: 'left' }
    )
  }

  label(text, cls, follow, a = 0.1, b = 0.92) {
    return this.add(`<div class="lab ${cls}">${text}</div>`, { a, b, d: 0.04, fx: 'pop', follow })
  }
}

function applyItemMotion(it, p, sceneObj, isLastScene) {
  const vin = easeOutCubic(clamp((p - it.a) / it.d))
  let vout = 1 - smooth(clamp((p - it.b) / it.d))
  // Elementy zamykające scenę podążają za realnym końcem mowy (ani za wcześnie, ani z pustą zwłoką).
  if (it.b >= 0.88) {
    if (isLastScene) {
      vout = 1
    } else if (sceneObj?.voiced) {
      const speechEndRel = sceneObj.voiceStart - sceneObj.start + sceneObj.speech
      const exitStartRel = Math.min(sceneObj.dur - 0.22, Math.max(speechEndRel + 0.04, it.b * sceneObj.dur))
      const exitP = exitStartRel / sceneObj.dur
      const exitD = Math.max(0.015, 0.24 / sceneObj.dur)
      vout = 1 - smooth(clamp((p - exitP) / exitD))
    }
  }
  const alpha = vin * vout
  if (alpha <= 0.002) {
    it.el.style.display = 'none'
    return
  }
  let tx = 0
  let ty = 0
  let sc = 1
  const ke = 1 - vin
  const kx = 1 - vout
  switch (it.fx) {
    case 'up':
      ty = 34 * ke - 16 * kx
      break
    case 'left':
      tx = -80 * ke - 30 * kx
      break
    case 'right':
      tx = 80 * ke + 30 * kx
      break
    case 'pop':
      sc = 0.78 + 0.22 * easeOutBack(clamp((p - it.a) / it.d)) - 0.08 * kx
      break
    default:
      break
  }

  let followShift = ''
  if (it.follow) {
    const q = projectToScreen(it.follow(p), camera, W, H)
    if (q.z > 1) {
      it.el.style.display = 'none'
      return
    }
    followShift = `translate3d(${q.x.toFixed(1)}px, ${q.y.toFixed(1)}px, 0) translate(-50%, -100%) `
  }
  it.el.style.display = ''
  it.el.style.opacity = alpha.toFixed(3)
  it.el.style.transform = `${followShift}translate3d(${tx.toFixed(1)}px, ${ty.toFixed(1)}px, 0) scale(${sc.toFixed(4)})`
}

let TL = null
let world = null
let scenes = []
let captions = []

const capEl = document.getElementById('caption')
const wmEl = document.getElementById('watermark')
const fineEl = document.getElementById('fine')
const progBar = document.querySelector('#progress i')
const fadeEl = document.getElementById('fade')
const wgBack = document.querySelector('#wipe-glass .wg-back')
const wgFront = document.querySelector('#wipe-glass .wg-front')
const wgMark = document.querySelector('#wipe-glass .wg-mark')
const wlRoot = document.getElementById('wipe-logo')
const wlVeil = document.querySelector('#wipe-logo .wl-veil')
const wlHalo = document.querySelector('#wipe-logo .wl-halo')
const irisEl = document.getElementById('iris-ring')

async function loadTexture(url) {
  const img = new Image()
  img.src = url
  await img.decode()
  const tex = new THREE.Texture(img)
  tex.colorSpace = THREE.SRGBColorSpace
  tex.needsUpdate = true
  return tex
}

window.__init = async (timeline, data) => {
  TL = timeline
  await document.fonts.load('800 40px "Inter Variable"')
  await document.fonts.load('650 32px "Inter Variable"')
  await document.fonts.ready
  await Promise.all([...document.images].map((img) => img.decode().catch(() => {})))

  const xeleritLogo = await loadTexture('/assets/xelerit-logo.png').catch(() => null)
  world = createWorld(threeScene, data, { xeleritLogo })
  setupWorldData(world, data)
  const builders = buildSceneRegistry(world, data)

  scenes = []
  captions = []
  uiRoot.innerHTML = ''

  TL.scenes.forEach((info, i) => {
    const sc = new SceneController(info, i, TL.scenes.length)
    const buildFn = builders[info.id]
    if (!buildFn) throw new Error(`Brak definicji sceny: ${info.id}`)
    buildFn(sc)
    if (!sc.noHead) sc.head(info.kicker, info.title)
    scenes.push(sc)
    captions.push(...info.captions)
  })
  return scenes.length
}

function updateTransitions(t) {
  // Przejście diagonalne 'glass' (z marką GoGdańsk), centralna plansza 'logo' (+0.5s dłużej na ekranie) oraz irys 'iris'
  let activeGlass = null
  let activeLogo = null
  let activeIris = null
  for (let i = 1; i < scenes.length; i++) {
    const dt = t - scenes[i].start
    if (scenes[i].transition === 'glass' && dt > -0.58 && dt < 0.7) {
      activeGlass = dt
    } else if (scenes[i].transition === 'logo' && dt > -0.58 && dt < 0.7) {
      activeLogo = dt
    } else if (scenes[i].transition === 'iris' && dt > -0.42 && dt < 0.58) {
      activeIris = dt
    }
  }

  if (activeGlass === null) {
    wgBack.style.transform = 'translate3d(-135%, 0, 0)'
    wgFront.style.transform = 'translate3d(-135%, 0, 0)'
    if (wgMark) wgMark.style.transform = 'scale(0.92)'
  } else {
    const x1 =
      activeGlass < -0.25
        ? -135 + 135 * smooth((activeGlass + 0.58) / 0.33)
        : activeGlass <= 0.35
          ? 0
          : 135 * smooth((activeGlass - 0.35) / 0.35)
    const x2 =
      activeGlass < -0.24
        ? -135 + 135 * smooth((activeGlass + 0.56) / 0.32)
        : activeGlass <= 0.35
          ? 0
          : 135 * smooth((activeGlass - 0.35) / 0.35)
    wgBack.style.transform = `translate3d(${x1.toFixed(2)}%, 0, 0)`
    wgFront.style.transform = `translate3d(${x2.toFixed(2)}%, 0, 0)`
    if (wgMark) {
      const k = 1 - clamp(Math.abs(activeGlass - 0.05) / 0.6)
      wgMark.style.transform = `scale(${(0.9 + 0.14 * smooth(k)).toFixed(3)})`
    }
  }

  if (activeLogo === null || !wlRoot) {
    if (wlRoot) wlRoot.style.opacity = '0'
  } else if (activeLogo < -0.25) {
    const k = clamp((activeLogo + 0.58) / 0.33)
    const r = 82 * easeOutCubic(k)
    wlRoot.style.opacity = String(clamp(k * 1.7))
    wlVeil.style.opacity = '1'
    wlVeil.style.clipPath = `circle(${r.toFixed(1)}% at 50% 50%)`
    wlHalo.style.transform = `scale(${(0.68 + 0.34 * easeOutBack(k)).toFixed(3)})`
  } else if (activeLogo <= 0.35) {
    const k = (activeLogo + 0.25) / 0.6
    wlRoot.style.opacity = '1'
    wlVeil.style.opacity = '1'
    wlVeil.style.clipPath = 'circle(82% at 50% 50%)'
    wlHalo.style.transform = `scale(${(1.02 - 0.02 * k).toFixed(3)})`
  } else {
    const k = smooth((activeLogo - 0.35) / 0.35)
    wlRoot.style.opacity = String(1 - k)
    wlVeil.style.opacity = String(1 - k)
    wlVeil.style.clipPath = 'circle(82% at 50% 50%)'
    wlHalo.style.transform = `scale(${(1 + 0.08 * k).toFixed(3)})`
  }

  if (activeIris === null) {
    irisEl.style.opacity = '0'
  } else {
    const k = clamp((activeIris + 0.42) / 1.0)
    const radius = 15 + k * 95
    irisEl.style.opacity = String(Math.sin(Math.PI * k) * 0.85)
    irisEl.style.clipPath = `circle(${radius.toFixed(1)}% at 56% 52%)`
  }
}

window.__frame = (t) => {
  const ct = clamp(t, 0, TL.total - 0.001)
  let idx = scenes.findIndex((s) => ct >= s.start && ct < s.end)
  if (idx < 0) idx = scenes.length - 1
  const sc = scenes[idx]
  const localT = ct - sc.start
  const p = localT / sc.dur

  world.beginFrame()
  world.update(ct)
  applyCameraPose(camera, scenes, idx, p, localT, W, H)
  sc.tick(p, localT, ct)
  world.fitPinsToCamera(camera)
  world.fitLabelsToCamera(camera, W, H)
  renderer.render(threeScene, camera)

  scenes.forEach((s, j) => {
    s.el.style.display = j === idx ? '' : 'none'
  })
  const isLastScene = idx === scenes.length - 1
  for (const it of sc.items) applyItemMotion(it, p, sc, isLastScene)

  const cap = pickActiveCaption(captions, ct)
  if (cap) {
    if (capEl.textContent !== cap.text) capEl.textContent = cap.text
    capEl.style.opacity = cap.opacity.toFixed(3)
  } else {
    capEl.style.opacity = '0'
  }

  wmEl.style.opacity = idx === 0 || idx === scenes.length - 1 ? '0' : '1'
  fineEl.style.opacity = sc.demo ? Math.min(1, clamp(localT / 0.45), clamp((sc.dur - localT) / 0.45)).toFixed(3) : '0'
  progBar.style.transform = `scaleX(${(ct / TL.total).toFixed(5)})`

  updateTransitions(ct)
  fadeEl.style.opacity = Math.max(1 - clamp(ct / 0.45), clamp((ct - (TL.total - 0.65)) / 0.65)).toFixed(3)
  return idx
}

window.__ready = true
