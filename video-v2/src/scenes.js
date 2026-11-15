// Definicje wszystkich 14 scen GoGdańsk w stylu Szałwia z prawdziwymi trasami, kamerą splajnową i opisami funkcji.
import * as THREE from 'three'
import { COL } from './world.js'
import { clamp, easeOutCubic, lerp } from './camera.js'

const win = (p, a, b) => clamp((p - a) / Math.max(1e-6, b - a))
const typed = (text, k) => text.slice(0, Math.floor(clamp(k) * text.length + 1e-6))
const kf = (x, pts) => {
  for (let i = 1; i < pts.length; i++) {
    if (x <= pts[i][0]) {
      const [a, va] = pts[i - 1]
      const [b, vb] = pts[i]
      return lerp(va, vb, (x - a) / (b - a))
    }
  }
  return pts[pts.length - 1][1]
}

const lineBadge = (kind, num) => `<span class="line ${kind}">${num}</span>`
const CH = {
  sch: '<span class="chip">rozkład</span>',
  live: '<span class="chip live">na żywo</span>',
  est: '<span class="chip est">szacunek</span>',
  rule: '<span class="chip rule">reguła</span>',
}

const panelHeader = (tab) => `
  <div class="panel-header">
    <div class="brand">
      <img src="/assets/gogdansk-logo.webp" alt="">
      <span><b>Go</b>Gdańsk</span>
    </div>
    <div class="nav-group">
      <div class="nav-pills">
        <span class="${tab === 'map' ? 'on' : ''}">Mapa</span>
        <span class="${tab === 'routes' ? 'on' : ''}">Moje trasy</span>
      </div>
      <div class="mic-pill" aria-hidden="true">
        <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2">
          <rect x="9" y="3" width="6" height="11" rx="3"/>
          <path d="M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21M8.5 21h7"/>
        </svg>
      </div>
    </div>
  </div>
`

export function setupWorldData(world, data) {
  const j = data.journeys
  // Prawdziwe kształty tras ZTM Gdańsk (GTFS shapes.sqlite) dla przejazdów ze Śródmieścia
  world.registerRoute('tram6Dw', j.dworzec_obc[0].legs[1].shape, COL.tram, { radius: 1.25, y: 0.78 })
  world.registerRoute('tram9Dw', j.dworzec_obc[1].legs[1].shape, COL.tram, { radius: 1.25, y: 0.8 })
  world.registerRoute('bus262', j.dworzec_obc[1].legs[3].shape, COL.bus, { radius: 1.25, y: 0.84 })
  world.registerRoute('tram6Via', j.dworzec_via_galeria_obc[0].legs[1].shape, COL.tram, { radius: 1.25, y: 0.76 })
  world.registerRoute('bus262Via', j.dworzec_via_galeria_obc[0].legs[3].shape, COL.bus, { radius: 1.25, y: 0.82 })
  world.registerRoute('tram6Dl', j.dlugi_obc[0].legs[1].shape, COL.amber, { radius: 1.05, y: 0.68 })
  world.registerRoute('tram6DlGreen', j.dlugi_obc[0].legs[1].shape, COL.tram, { radius: 1.25, y: 0.78 })
  world.registerRoute('tram9Dl', j.dlugi_obc_rule6[0].legs[1].shape, COL.tram, { radius: 1.28, y: 0.8 })
  world.registerRoute('bus199Dl', j.dlugi_obc_rule6[0].legs[3].shape, COL.bus, { radius: 1.32, y: 0.84 })
  world.registerRoute('tram3Dl', j.dlugi_brzezno[0].legs[1].shape, COL.tram, { radius: 1.25, y: 0.78 })
  world.registerRoute('tram2Jel', j.dlugi_jelitkowo[0].legs[1].shape, COL.tram, { radius: 1.25, y: 0.8 })
  world.registerRoute('tram3Dworzec', j.dworzec_brzezno[0].legs[1].shape, COL.tram, { radius: 1.05, y: 0.65 })
  world.registerRoute('tram3NpLater', j.dlugi_nowyport[0].legs[1].shape, COL.tram, { radius: 1.25, y: 0.78 })
  world.registerRoute('tram3NpEarly', j.dlugi_nowyport[1].legs[1].shape, COL.amber, { radius: 1.15, y: 0.68 })
  world.registerRoute('tram7Live', j.solidarnosci_siedlce[1].legs[1].shape, COL.tram, { radius: 1.25, y: 0.8 })
  world.registerRoute('tram10Live', j.solidarnosci_siedlce[1].legs[2].shape, COL.tram, { radius: 1.25, y: 0.84 })

  // Porównanie linia prosta vs prawdziwe ulice (scena `ulice`): Długi Targ -> Brama Wyżynna -> Bażyńskiego
  const bw01 = j.dlugi_obc[0].legs[1].board.pt
  const baz01 = j.dlugi_obc[0].legs[1].alight.pt
  world.registerRoute('straightWalk', [data.places.dlugi_targ.pt, bw01], COL.red, { radius: 0.55, y: 1.1 })
  world.registerRoute('straightRide', [bw01, baz01], COL.red, { radius: 0.85, y: 1.0 })

  // Prawdziwe ścieżki piesze OSM (`walk.sqlite`)
  world.registerWalk('walkDtSkm', j.dlugi_nowyport[1].legs[0].path, COL.amber)
  world.registerWalk('walkDtBwLater', j.dlugi_nowyport[0].legs[0].path, COL.walk)
  world.registerWalk('walkDtBw', j.dlugi_obc[0].legs[0].path, COL.walk)
  world.registerWalk('walkDw', j.dworzec_obc[0].legs[0].path, COL.walk)
  world.registerWalk('walkJd', j.dworzec_obc[1].legs[2].path, COL.walk)
  world.registerWalk('walkPrzObc', j.dworzec_obc[1].legs[4].path, COL.walk)
  world.registerWalk('walkDtZk', j.dlugi_obc_rule6[0].legs[0].path, COL.walk)
  world.registerWalk('walkWp', j.dlugi_obc_rule6[0].legs[2].path, COL.walk)
  world.registerWalk('walkPrzObc2', j.dlugi_obc_rule6[0].legs[4].path, COL.walk)

  // Pojazdy 3D
  world.registerVehicle('tram2', 'tram', COL.tram)
  world.registerVehicle('tram7', 'tram', COL.tram)
  world.registerVehicle('tram10', 'tram', COL.tram)
  world.registerVehicle('tram6', 'tram', COL.tram)
  world.registerVehicle('tram9', 'tram', COL.tram)
  world.registerVehicle('tram3', 'tram', COL.tram)
  world.registerVehicle('tram2J', 'tram', COL.tram)
  world.registerVehicle('bus262', 'bus', COL.bus)
  world.registerVehicle('bus199', 'bus', COL.bus)
}

export function buildSceneRegistry(world, data) {
  const P = data.places
  const j = data.journeys
  const DT = P.dlugi_targ.pt
  const D = P.dworzec.pt
  const G = P.galeria.pt
  const OBC = P.obc.pt
  const NP = P.nowy_port.pt
  const DG02 = j.solidarnosci_siedlce[1].legs[1].alight.pt
  const PS02 = j.solidarnosci_siedlce[1].legs[1].board.pt
  const B = P.brzezno.pt
  const B2 = P.jelitkowo.pt
  const DG01 = j.dworzec_obc[0].legs[1].board.pt
  const BAZ01 = j.dworzec_obc[0].legs[1].alight.pt
  const JD03 = j.dworzec_obc[1].legs[3].board.pt
  const PSKM = j.dworzec_obc[1].legs[3].alight.pt
  const BW01 = j.dlugi_obc[0].legs[1].board.pt
  const ZK02 = j.dlugi_obc_rule6[0].legs[1].board.pt
  const WP03 = j.dlugi_obc_rule6[0].legs[3].board.pt
  const SKM01 = j.dlugi_nowyport[1].legs[1].board.pt
  const GB01 = j.dworzec_via_galeria_obc[0].legs[1].alight.pt
  const BRZ = j.dlugi_brzezno[0].legs[1].alight.pt
  const HERO_STOPS = [DG01, BW01, ZK02, GB01, JD03, BAZ01, BRZ]

  return {
    // 01. INTRO: Gdańsk budzi się nad Głównym Miastem i rusza w stronę Zatoki
    intro(s) {
      s.cam = [
        { t: 0, tx: 208, ty: 4, tz: 372, dist: 185, yaw: -30, pitch: 32, fov: 38, shift: 220 },
        { t: 0.5, tx: 228, ty: 4, tz: 365, dist: 165, yaw: -18, pitch: 31, fov: 38, shift: 220 },
        { t: 1, tx: 252, ty: 4, tz: 356, dist: 140, yaw: -6, pitch: 30, fov: 37, shift: 215 },
      ]
      s.noHead = true
      s.add(
        `<div class="hero-card" style="width:52rem">
          <div style="display:flex;align-items:center;gap:1.6rem">
            <img src="/assets/gogdansk-logo.webp" alt="" style="width:8.5rem;height:8.5rem;filter:drop-shadow(0 8px 16px rgb(24 35 21/.24))">
            <div>
              <div style="font-size:5.2rem;font-weight:800;letter-spacing:-0.03em;line-height:1">
                <span style="background:var(--sz-green-cta);color:#fff;padding:0.05rem 0.9rem;border-radius:0.9rem;margin-right:0.35rem">Go</span>Gdańsk
              </div>
              <div style="font-size:1.85rem;font-weight:700;color:var(--sz-forest);margin-top:0.55rem">
                Planer podróży komunikacją miejską ZTM Gdańsk
              </div>
            </div>
          </div>
          <div style="display:flex;gap:0.7rem;flex-wrap:wrap">
            <span class="chip" style="font-size:1.15rem;padding:0.42rem 1rem">Autobusy i tramwaje ZTM</span>
            <span class="chip" style="font-size:1.15rem;padding:0.42rem 1rem">Graf pieszy OSM</span>
            <span class="chip live" style="font-size:1.15rem;padding:0.42rem 1rem">Dane na żywo</span>
            <span class="chip rule" style="font-size:1.15rem;padding:0.42rem 1rem">Styl: Szałwia</span>
          </div>
        </div>`,
        { left: '4.5rem', top: '12rem', a: 0.04, b: 0.92, d: 0.06, fx: 'pop' }
      )
      s.tick = (p, l) => {
        world.setBuildingRise(win(p, 0.0, 0.55), DT[0], DT[1])
        world.showRoute('tram3NpLater', win(p, 0.12, 0.6), 0.95, l)
        world.showRoute('tram6Dw', win(p, 0.2, 0.7), 0.9, l)
        world.showRoute('tram2Jel', win(p, 0.28, 0.78), 0.85, l)
        world.showStops(HERO_STOPS, win(p, 0.4, 0.75))
        world.showVehicle('tram3', 'tram3NpLater', (0.01 + l * 0.004) % 1)
        world.showVehicle('tram6', 'tram6Dw', (0.02 + l * 0.004) % 1)
        world.showVehicle('tram2J', 'tram2Jel', (0.02 + l * 0.004) % 1)
      }
    },

    // 02. PROBLEM: Najbliższy odjazd nie zawsze wygrywa (Długi Targ -> Nowy Port 7:46 vs 7:51, ten sam tramwaj 3)
    problem(s) {
      s.cam = [
        { t: 0, tx: 205, ty: 0, tz: 370, dist: 200, yaw: -14, pitch: 50, fov: 36, shift: 195 },
        { t: 0.42, tx: 205, ty: 0, tz: 200, dist: 300, yaw: -4, pitch: 46, fov: 35, shift: 195 },
        { t: 1, tx: 245, ty: 0, tz: -170, dist: 300, yaw: 8, pitch: 44, fov: 35, shift: 185 },
      ]
      s.demo = true
      const c1 = s.add(
        `<div class="variant" style="width:27rem">
          <div class="vtag vtag--warn">Najbliższy odjazd · 7:46</div>
          <div class="vrow"><span class="vtime">7:46 → 8:39</span><span class="vdur">53 min</span></div>
          <div class="vrow"><span>${lineBadge('tram', '3')} z Śródmieście SKM 01</span><span class="muted st1">13 min dojścia</span></div>
        </div>`,
        { left: '4.5rem', top: '14rem', a: 0.02, b: 0.93, d: 0.05, fx: 'left' }
      )
      const c2 = s.add(
        `<div class="variant sel" style="width:27rem">
          <div class="vtag">Wyjdź później · dojedziesz tak samo</div>
          <div class="vrow"><span class="vtime">7:51 → 8:39</span><span class="vdur">48 min</span></div>
          <div class="vrow"><span>${lineBadge('tram', '3')} z Brama Wyżynna 01</span><span class="muted st2">10 min dojścia</span></div>
        </div>`,
        { left: '4.5rem', top: '24rem', a: 0.05, b: 0.93, d: 0.05, fx: 'left' }
      )
      s.add(
        `<div class="banner" style="width:27rem">
          <div class="h5" style="color:var(--sz-ink)">Wnioski planera</div>
          <h4 style="font-size:1.65rem">Wyjdź 5 min później</h4>
          <p>Na miejscu o 8:39 tym samym kursem - krótsze dojście i 5 min dłużej w domu.</p>
        </div>`,
        { left: '4.5rem', top: '34rem', a: 0.56, b: 0.93, d: 0.05, fx: 'up' }
      )
      const lab1 = s.label('wyjście 7:46', 'lab--w', () => new THREE.Vector3(SKM01[0], 8, SKM01[1]), 0.14, 0.9)
      const lab2 = s.label('wyjście 7:51', 'lab--g', () => new THREE.Vector3(BW01[0], 12, BW01[1]), 0.28, 0.9)
      const st1 = c1.querySelector('.st1')
      const st2 = c2.querySelector('.st2')

      s.tick = (p, l) => {
        world.showPin('A', win(p, 0, 0.1), DT)
        world.showPin('B', win(p, 0.02, 0.12), NP)
        world.showRoute('tram3NpEarly', win(p, 0.03, 0.18), 0.85, l)
        world.showRoute('tram3NpLater', win(p, 0.05, 0.2), 1.0, l)
        world.showStops([SKM01, BW01], 1)

        const q = clamp((p - 0.12) / 0.78)
        world.showWalk('walkDtSkm', clamp(q / 0.4))
        world.showWalk('walkDtBwLater', clamp((q - 0.12) / 0.3))
        // Ten sam kurs linii 3: najpierw Śródmieście SKM 01 (7:59), potem Brama Wyżynna 01 (8:01)
        world.showVehicle('tram3', 'tram3NpEarly', clamp((q - 0.38) / 0.6), q > 0.38)
        st1.textContent = q < 0.4 ? 'długie dojście…' : q < 0.96 ? 'ten sam tramwaj 3' : 'przyjazd 8:39'
        st2.textContent = q < 0.12 ? 'jeszcze w domu' : q < 0.96 ? 'oszczędzasz 5 min' : 'przyjazd 8:39'
        lab1.textContent = q > 0.96 ? '8:39 · 53 min' : q > 0.4 ? 'wsiada 7:59' : 'wyjście 7:46'
        lab2.textContent = q > 0.96 ? '8:39 · 48 min ✓' : q > 0.44 ? 'wsiada 8:01' : 'wyjście 7:51'
      }
    },

    // 03. MAPA I WYBÓR CELU (Photon OSM + kliknięcie w mapę)
    mapa(s) {
      s.cam = [
        { t: 0, tx: 215, ty: 0, tz: 370, dist: 195, yaw: -22, pitch: 46, fov: 36, shift: 215 },
        { t: 0.45, tx: 20, ty: 0, tz: 80, dist: 380, yaw: -4, pitch: 46, fov: 36, shift: 185 },
        { t: 0.72, tx: -270, ty: 0, tz: -205, dist: 235, yaw: 10, pitch: 44, fov: 35, shift: 150 },
        { t: 1, tx: -285, ty: 0, tz: -215, dist: 215, yaw: 14, pitch: 43, fov: 34, shift: 145 },
      ]
      const panel = s.add(
        `<div class="panel">
          ${panelHeader('map')}
          <div class="body">
            <div class="composer">
              <div class="field"><span class="dot dot--from"></span><span class="lbl">Skąd</span><span>Twoja lokalizacja · Główne Miasto</span></div>
              <div class="field to"><span class="dot dot--to"></span><span class="lbl">Dokąd</span><span class="txt caret"></span></div>
            </div>
            <div class="sugg">
              <div>Olivia Business Centre <small>biurowiec · OSM</small></div>
              <div>Olivia Star <small>Al. Grunwaldzka 472</small></div>
              <div>Bażyńskiego <small>przystanek ZTM</small></div>
            </div>
            <div class="seg"><span class="on">Teraz</span><span>Za 15 min</span><span>Dowolna</span></div>
            <div class="btn go">Szukaj trasy</div>
          </div>
        </div>`,
        { left: '4.5rem', top: '12.5rem', a: 0.02, b: 0.93, d: 0.05, fx: 'left' }
      )
      const txt = panel.querySelector('.txt')
      const toField = panel.querySelector('.field.to')
      const sugg = panel.querySelector('.sugg')
      const btn = panel.querySelector('.go')
      const clickHint = s.add(
        `<div class="chip" style="font-size:1.15rem;padding:0.45rem 1.1rem;background:#fff;box-shadow:var(--sz-shadow-soft)">albo kliknij bezpośrednio w mapę</div>`,
        {
          follow: () => new THREE.Vector3(OBC[0], 35, OBC[1] + 4),
          a: 0.54,
          b: 0.92,
          d: 0.05,
          fx: 'pop',
        }
      )
      s.add(
        `<div><svg class="cursor" style="transform:translate(15px, 40px)" viewBox="0 0 24 24"><path d="M4 2l15 9-6.5 1.6L9.6 19z" fill="#182315" stroke="#fff" stroke-width="1.6" stroke-linejoin="round"/></svg></div>`,
        {
          follow: (p) => {
            const k = easeOutCubic(win(p, 0.52, 0.66))
            return new THREE.Vector3(lerp(OBC[0] + 45, OBC[0], k), 2, lerp(OBC[1] + 55, OBC[1], k))
          },
          a: 0.52,
          b: 0.92,
          d: 0.04,
          fx: 'fade',
        }
      )
      s.tick = (p, l) => {
        world.showPin('A', win(p, 0.02, 0.14), DT)
        if (p > 0.14) world.pulsePin('A', l)
        world.showRing(0, DT, (l * 0.55) % 1, COL.forest, 16)
        world.showPin('B', win(p, 0.66, 0.78), OBC)
        txt.textContent = typed('Olivia Business Centre', win(p, 0.14, 0.44))
        toField.classList.toggle('act', p > 0.12 && p < 0.88)
        sugg.style.display = p > 0.24 && p < 0.58 ? '' : 'none'
        btn.classList.toggle('btn--lit', p > 0.8)
        clickHint.style.opacity = p > 0.54 && p < 0.9 ? '1' : '0'
      }
    },

    // 04. WARIANTY Z PRZESIADKAMI (Dworzec Główny -> Olivia: tramwaj 6 albo 9 + autobus 262)
    warianty(s) {
      s.cam = [
        { t: 0, tx: 30, ty: 0, tz: 120, dist: 420, yaw: -12, pitch: 47, fov: 36, shift: 195 },
        { t: 0.45, tx: -20, ty: 0, tz: 70, dist: 360, yaw: 10, pitch: 44, fov: 35, shift: 195 },
        { t: 1, tx: -60, ty: 0, tz: 40, dist: 250, yaw: 20, pitch: 42, fov: 33, shift: 185 },
      ]
      s.demo = true
      const wrap = s.add(
        `<div class="panel">
          ${panelHeader('map')}
          <div class="body">
            <div class="variant v0">
              <div class="vtag">Najbliższy odjazd · Najmniej przesiadek</div>
              <div class="vrow"><span class="vtime">8:02 → 8:38</span><span class="vdur">36 min</span></div>
              <div class="fusion"><i class="w" style="width:8%"></i><i class="t" style="width:67%"></i><i class="w" style="width:25%"></i></div>
              <div class="vrow"><span>${lineBadge('tram', '6')} <span class="muted">bez przesiadek</span></span>${CH.sch}</div>
            </div>
            <div class="variant v1 sel">
              <div class="vtag">Inna trasa · 1 przesiadka</div>
              <div class="vrow"><span class="vtime">8:04 → 8:41</span><span class="vdur">37 min</span></div>
              <div class="fusion"><i class="w" style="width:8%"></i><i class="t" style="width:35%"></i><i class="w" style="width:14%"></i><i class="b" style="width:24%"></i><i class="w" style="width:19%"></i></div>
              <div class="vrow"><span>${lineBadge('tram', '9')} → ${lineBadge('bus', '262')}</span>${CH.live}</div>
              <div class="explain">Przesiadka na Jaśkowej Dolinie (3 min zapasu): wyjście 2 min później, przyjazd 3 min później.</div>
            </div>
          </div>
        </div>`,
        { left: '4.5rem', top: '12rem', a: 0.02, b: 0.93, d: 0.05, fx: 'left' }
      )
      s.add(
        `<div class="stat-pill" style="width:24.5rem">
          RAPTOR · okno 45 min (do 4 h)
          <small>Filtr pareto: wyjście ↑ · przyjazd ↓ · przesiadki ↓</small>
        </div>`,
        { right: '3.5rem', top: '49.5rem', a: 0.08, b: 0.93, d: 0.05, fx: 'right' }
      )
      const v0 = wrap.querySelector('.v0')
      const v1 = wrap.querySelector('.v1')
      s.label('Przesiadka: Jaśkowa Dolina 03', 'lab--g', () => new THREE.Vector3(JD03[0], 10, JD03[1]), 0.48, 0.92)

      s.tick = (p, l) => {
        const pickTransfer = p > 0.38
        v0.classList.toggle('sel', !pickTransfer)
        v1.classList.toggle('sel', pickTransfer)
        world.showPin('A', 1, D)
        world.showPin('B', 1, OBC)
        const draw = win(p, 0.02, 0.22)
        world.showRoute('tram6Dw', draw, pickTransfer ? 0.24 : 1.0, pickTransfer ? null : l)
        world.showRoute('tram9Dw', draw, pickTransfer ? 1.0 : 0.24, pickTransfer ? l : null)
        world.showRoute('bus262', draw, pickTransfer ? 1.0 : 0.24, pickTransfer ? l : null)
        world.showStops([DG01, JD03, BAZ01, PSKM], 1)
        if (pickTransfer) {
          const k = clamp((p - 0.38) / 0.56)
          if (k < 0.56) world.showVehicle('tram9', 'tram9Dw', k / 0.56)
          else world.showVehicle('bus262', 'bus262', (k - 0.56) / 0.44)
          world.showRing(0, JD03, (l * 0.8) % 1, COL.cta, 16)
        } else {
          world.showVehicle('tram6', 'tram6Dw', (l * 0.14) % 1)
        }
      }
    },

    // 05. KIEDY WYJŚĆ (głęboki zoom na Dworzec Główny i dojście do przystanku)
    kiedy(s) {
      s.cam = [
        { t: 0, tx: 172, ty: 0, tz: 312, dist: 185, yaw: -16, pitch: 48, fov: 36, shift: 225 },
        { t: 0.5, tx: 176, ty: 0, tz: 308, dist: 105, yaw: 4, pitch: 44, fov: 34, shift: 215 },
        { t: 1, tx: 178, ty: 0, tz: 306, dist: 72, yaw: 18, pitch: 40, fov: 31, shift: 200 },
      ]
      s.demo = true
      const ban = s.add(
        `<div class="banner" style="width:28.5rem">
          <div class="h5" style="color:var(--sz-ink)">Rekomendacja wyjścia</div>
          <h4>Wyjdź o 8:02</h4>
          <p>Dojedziesz o 8:38. Dojście do przystanku Dworzec Główny 01: 3 min ${CH.est}</p>
          <span class="pill cd">za 11 min</span>
        </div>`,
        { left: '4.5rem', top: '14.5rem', a: 0.03, b: 0.93, d: 0.05, fx: 'left' }
      )
      const cd = ban.querySelector('.cd')
      s.label('3 min pieszo (po ulicach)', '', () => new THREE.Vector3(DG01[0] + 4, 5.5, DG01[1] - 4), 0.34, 0.92)
      s.tick = (p, l) => {
        world.showPin('A', 1, D)
        world.pulsePin('A', l)
        world.showRoute('tram6Dw', 1, 0.95, l)
        world.showStops([DG01], 1)
        world.showWalk('walkDw', win(p, 0.25, 0.78))
        const left = Math.ceil(11 * (1 - win(p, 0.2, 0.8)))
        cd.textContent = left > 0 ? `za ${left} min` : 'wyjdź teraz!'
        world.showVehicle('tram6', 'tram6Dw', 0.01 + 0.06 * win(p, 0.68, 0.95), p > 0.65)
      }
    },

    // 06. UCZCIWE ŹRÓDŁA CZASU
    zrodla(s) {
      s.cam = [
        { t: 0, tx: 20, ty: 0, tz: 110, dist: 400, yaw: 8, pitch: 48, fov: 36, shift: 0 },
        { t: 1, tx: -10, ty: 0, tz: 60, dist: 360, yaw: -10, pitch: 45, fov: 35, shift: 0 },
      ]
      s.demo = true
      const card = s.add(
        `<div class="panel" style="width:27.5rem">
          <div class="body">
            <div class="vtag">Wariant · 8:04 → 8:41 (37 min)</div>
            <div class="fusion"><i class="w" style="width:8%"></i><i class="t" style="width:35%"></i><i class="w" style="width:14%"></i><i class="b" style="width:24%"></i><i class="w" style="width:19%"></i></div>
            <div class="rule-row r0"><span>🚶 Dojście pieszo · 3 min</span>${CH.est}</div>
            <div class="rule-row r1"><span>${lineBadge('tram', '9')} 8:07 → 8:20</span>${CH.sch}</div>
            <div class="rule-row r2"><span>${lineBadge('bus', '262')} 8:25 → 8:35 <em>+1 min</em></span>${CH.live}</div>
            <div class="rule-row r3"><span>${lineBadge('tram', '9')} +10 min (moja reguła)</span>${CH.rule}</div>
          </div>
        </div>`,
        { left: '4.5rem', top: '13.5rem', a: 0.02, b: 0.93, d: 0.05, fx: 'left' }
      )
      const legendItems = [
        ['est', 'dojście pieszo lub prognoza po opóźnieniu - nigdy nie udaje pomiaru'],
        ['sch', 'godzina bezpośrednio z oficjalnego rozkładu GTFS ZTM'],
        ['live', 'pomiar z nadajnika pojazdu przez API ZTM Gdańsk'],
        ['rule', 'czas skorygowany własną regułą użytkownika'],
      ]
      const leg = s.add(
        `<div class="panel" style="width:28.5rem">
          <div class="body">
            ${legendItems
              .map(
                (d, i) => `
              <div class="rule-row l${i}" style="flex-direction:column;align-items:flex-start;gap:0.25rem">
                <div>${CH[d[0]]}</div>
                <div style="font-size:0.9rem;font-weight:600">${d[1]}</div>
              </div>`
              )
              .join('')}
          </div>
        </div>`,
        { right: '3.5rem', top: '13.5rem', a: 0.05, b: 0.93, d: 0.05, fx: 'right' }
      )
      const rEls = ['.r0', '.r1', '.r2', '.r3'].map((q) => card.querySelector(q))
      const lEls = ['.l0', '.l1', '.l2', '.l3'].map((q) => leg.querySelector(q))

      s.tick = (p, l) => {
        world.showPin('A', 1, D)
        world.showPin('B', 1, OBC)
        world.showWalk('walkDw', 1)
        world.showWalk('walkJd', 1)
        world.showWalk('walkPrzObc', 1)
        world.showRoute('tram9Dw', 1, 0.95, l)
        world.showRoute('bus262', 1, 0.95, l)
        world.showVehicle('tram9', 'tram9Dw', (l * 0.14) % 1)
        world.showVehicle('bus262', 'bus262', (0.25 + l * 0.12) % 1)
        const hi = p < 0.22 ? 0 : p < 0.45 ? 1 : p < 0.7 ? 2 : 3
        rEls.forEach((el, i) => el.classList.toggle('active', i === hi))
        lEls.forEach((el, i) => el.classList.toggle('active', i === hi))
      }
    },

    // 07. DANE NA ŻYWO I TRYB „TYLKO ROZKŁAD” (przesiadka 7 -> 10 na Dworcu Głównym 02)
    live(s) {
      s.cam = [
        { t: 0, tx: 185, ty: 0, tz: 290, dist: 165, yaw: 150, pitch: 42, fov: 35, shift: 220 },
        { t: 0.58, tx: 182, ty: 0, tz: 300, dist: 120, yaw: 172, pitch: 40, fov: 32, shift: 220 },
        { t: 1, tx: 165, ty: 0, tz: 315, dist: 200, yaw: 196, pitch: 44, fov: 36, shift: 230 },
      ]
      s.demo = true
      s.add(
        `<div class="notice warn" style="width:27.5rem">
          <span style="font-size:1.5rem">⚠</span>
          <div><b>Przesiadka zagrożona</b><br>Tramwaj 7 ma +6 min opóźnienia. Zapas 5 min na Dworcu Głównym znika - zerwane połączenia są automatycznie pomijane.</div>
        </div>`,
        { left: '4.5rem', top: '14rem', a: 0.12, b: 0.56, d: 0.05, fx: 'left' }
      )
      s.add(
        `<div class="notice info" style="width:27.5rem">
          <span style="font-size:1.5rem">🛈</span>
          <div><b>Tryb „tylko rozkład”</b><br>Gdy feed ZTM nie odpowiada, aplikacja nie zgaduje - jasno oznacza wszystkie godziny jako ${CH.sch}</div>
        </div>`,
        { left: '4.5rem', top: '14rem', a: 0.62, b: 0.93, d: 0.05, fx: 'left' }
      )
      s.label('7 · +6 min (na żywo)', 'lab--w', () => world.vehicleWorldPos('tram7', 6.5), 0.08, 0.56)
      s.label('10 · o czasie', 'lab--g', () => world.vehicleWorldPos('tram10', 6.5), 0.1, 0.56)
      s.label('przesiadka zagrożona!', 'lab--r', () => new THREE.Vector3(DG02[0], 11, DG02[1]), 0.22, 0.56)
      s.label('tylko rozkład GTFS', '', () => world.vehicleWorldPos('tram7', 6.5), 0.64, 0.92)

      s.tick = (p, l) => {
        world.showRoute('tram7Live', 1, 0.95, p < 0.58 ? l : null)
        world.showRoute('tram10Live', 1, 0.95, p < 0.58 ? l : null)
        world.showStops([PS02, DG02], 1)
        // Spóźniony tramwaj 7 wolno dojeżdża do Dworca, a 10 odjeżdża zgodnie z rozkładem
        world.showVehicle('tram7', 'tram7Live', 0.08 + 0.55 * clamp(p / 0.95))
        world.showVehicle('tram10', 'tram10Live', 0.02 + 0.2 * clamp((p - 0.3) / 0.65))
        if (p > 0.2 && p < 0.58) world.showRing(0, DG02, (l * 0.85) % 1, COL.amber, 16)
      }
    },

    // 08. PUNKT POŚREDNI „PRZEZ” (Dworzec Główny -> Galeria Bałtycka -> Olivia Business Centre)
    przez(s) {
      s.cam = [
        { t: 0, tx: 150, ty: 0, tz: 290, dist: 230, yaw: -22, pitch: 44, fov: 36, shift: 215 },
        { t: 0.5, tx: -60, ty: 0, tz: 40, dist: 330, yaw: 0, pitch: 48, fov: 37, shift: 205 },
        { t: 1, tx: -150, ty: 0, tz: -90, dist: 360, yaw: 18, pitch: 46, fov: 36, shift: 200 },
      ]
      s.demo = true
      const panel = s.add(
        `<div class="panel">
          ${panelHeader('map')}
          <div class="body">
            <div class="composer">
              <div class="field"><span class="dot dot--from"></span><span class="lbl">Skąd</span><span>Dworzec Główny</span></div>
              <div class="field via"><span class="dot dot--via"></span><span class="lbl">Przez</span><span class="txt caret"></span></div>
              <div class="field"><span class="dot dot--to"></span><span class="lbl">Dokąd</span><span>Olivia Business Centre</span></div>
            </div>
            <div class="variant sel">
              <div class="vtag">Najwcześniej na miejscu · 1 przesiadka w C</div>
              <div class="vrow"><span class="vtime">8:02 → 8:41</span><span class="vdur">39 min</span></div>
              <div class="vrow"><span>${lineBadge('tram', '6')} → ${lineBadge('bus', '262')}</span><span class="muted">przez Galerię</span></div>
            </div>
          </div>
        </div>`,
        { left: '4.5rem', top: '12.5rem', a: 0.02, b: 0.93, d: 0.05, fx: 'left' }
      )
      const txt = panel.querySelector('.txt')
      const via = panel.querySelector('.via')
      s.label('Punkt C: Galeria Bałtycka', 'lab--g', () => new THREE.Vector3(G[0], 27, G[1]), 0.36, 0.92)
      s.tick = (p, l) => {
        world.showPin('A', 1, D)
        world.showPin('B', 1, OBC)
        txt.textContent = typed('Galeria Bałtycka', win(p, 0.1, 0.35))
        via.classList.toggle('act', p > 0.08 && p < 0.55)
        world.showPin('C', win(p, 0.32, 0.45), G)
        world.showRoute('tram6Via', win(p, 0.4, 0.65), 1, l)
        world.showRoute('bus262Via', win(p, 0.6, 0.85), 1, l)
        if (p > 0.45 && p < 0.72) world.showVehicle('tram6', 'tram6Via', win(p, 0.45, 0.72))
        if (p >= 0.72) world.showVehicle('bus262', 'bus262Via', win(p, 0.72, 0.98))
      }
    },

    // 09. PO ULICACH, NIE PO PROSTEJ (zoom do bruku Głównego Miasta: Długi Targ -> Brama Wyżynna)
    ulice(s) {
      s.cam = [
        { t: 0, tx: 215, ty: 0, tz: 365, dist: 165, yaw: -20, pitch: 52, fov: 36, shift: 220 },
        { t: 0.4, tx: 205, ty: 0, tz: 372, dist: 72, yaw: 10, pitch: 42, fov: 31, shift: 185 },
        { t: 1, tx: 150, ty: 0, tz: 300, dist: 165, yaw: 24, pitch: 44, fov: 35, shift: 215 },
      ]
      s.demo = true
      s.add(
        `<div class="panel" style="width:27rem">
          <div class="body">
            <div class="vtag">Dojście pieszo · graf OSM</div>
            <div class="vrow"><span class="vtime">Długi Targ → Brama Wyżynna 01</span>${CH.est}</div>
            <div class="muted" style="text-wrap:pretty">Algorytm trasuje chodnikami i przejściami (4,5 km/h, schody ×2), omijając budynki i prywatne skróty.</div>
          </div>
        </div>`,
        { left: '4.5rem', top: '13.5rem', a: 0.34, b: 0.93, d: 0.05, fx: 'left' }
      )
      s.add(
        `<div class="panel" style="width:27rem">
          <div class="body">
            <div class="vtag">Przebieg pojazdu · GTFS shapes</div>
            <div class="vrow"><span class="vtime">Trasa wzdłuż ulic</span>${lineBadge('tram', '6')}</div>
            <div class="muted" style="text-wrap:pretty">Pojazdy jadą po prawdziwej geometrii torów i jezdni, a nie odcinkami między przystankami.</div>
          </div>
        </div>`,
        { left: '4.5rem', top: '26.5rem', a: 0.56, b: 0.93, d: 0.05, fx: 'left' }
      )
      s.label('linia prosta (przez kamienice)', 'lab--r', () => world.routeWorldPos('straightWalk', 0.5, 5), 0.08, 0.38)
      s.label('po prawdziwych chodnikach', 'lab--g', () => {
        const pt = j.dlugi_obc[0].legs[0].path
        const m = pt[Math.floor(pt.length / 2)]
        return new THREE.Vector3(m[0], 6, m[1])
      }, 0.4, 0.9)
      s.tick = (p, l) => {
        world.showPin('A', 1, DT)
        world.showStops([BW01], 1)
        const redAlpha = 1 - 0.85 * win(p, 0.36, 0.5)
        world.showRoute('straightWalk', win(p, 0.05, 0.25), redAlpha)
        world.showRoute('straightRide', win(p, 0.08, 0.28), redAlpha * 0.7)
        world.showWalk('walkDtBw', win(p, 0.35, 0.65))
        world.showRoute('tram6DlGreen', win(p, 0.52, 0.82), 1, l)
        world.showVehicle('tram6', 'tram6DlGreen', clamp((p - 0.6) / 0.35) * 0.3, p > 0.6)
      }
    },

    // 10. MOJE TRASY I TWOJE REGUŁY (Długi Targ → Al. Grunwaldzka 472 / Olivia Star)
    trasy(s) {
      s.cam = [
        { t: 0, tx: -20, ty: 0, tz: 60, dist: 520, yaw: 18, pitch: 46, fov: 36, shift: 185 },
        { t: 0.34, tx: -215, ty: 2.0, tz: -214, dist: 155, yaw: 62, pitch: 33, fov: 35, shift: 115 },
        { t: 0.56, tx: -292, ty: 8.0, tz: -208, dist: 74, yaw: 76, pitch: 20, fov: 37, shift: 0 },
        { t: 0.80, tx: -306.5, ty: 14.5, tz: -229.5, dist: 62, yaw: 96, pitch: 11, fov: 38, shift: 0 },
        { t: 1, tx: -305.5, ty: 18.0, tz: -229.5, dist: 46, yaw: 105, pitch: 7, fov: 37, shift: 0 },
      ]
      s.demo = true
      const panel = s.add(
        `<div class="panel">
          ${panelHeader('routes')}
          <div class="body">
            <div class="route-item sel r1"><div><b>Długi Targ → Al. Grunwaldzka 472</b><div class="muted r1sub">wyjście 8:03 · 6 · 45 min</div></div>${lineBadge('tram', '9')}</div>
            <div class="route-item r2"><div><b>Dworzec → Przez Galerię → Olivia</b><div class="muted">wyjście 8:02 · z punktem „Przez”</div></div>${lineBadge('tram', '6')}</div>
            <div class="h5" style="margin-top:0.25rem">Twoje reguły (przed wyszukiwaniem)</div>
            <div class="rule-row ru1"><div>Dolicz +10 min · linia 6<em>korek na Al. Grunwaldzkiej · poranny szczyt</em></div><span class="tog tg1"></span></div>
            <div class="rule-row ru2 active"><div>Unikaj · linia N1<em>nocna przesiadka</em></div><span class="tog on"></span></div>
            <div class="rule-row ru3 active"><div>Preferuj · linia 9<em>tramwaj przez Wrzeszcz</em></div><span class="tog on"></span></div>
            <div style="display:flex;justify-content:space-between;align-items:center"><span class="btn btn--ghost" style="padding:0.48rem 1rem;font-size:0.9rem">+ Dodaj regułę</span>${CH.rule}</div>
          </div>
        </div>`,
        { left: '4.5rem', top: '11.8rem', a: 0.02, b: 0.54, d: 0.05, fx: 'left' }
      )
      const ru1 = panel.querySelector('.ru1')
      const tg1 = panel.querySelector('.tg1')
      const r1sub = panel.querySelector('.r1sub')
      s.label('reguła +10 min wygrywa trasę 9 → 199', 'lab--g', () => world.routeWorldPos('bus199Dl', 0.85, 7), 0.24, 0.5)
      s.label("McDonald's", 'lab--b', () => [P.mcdonalds.pt[0], 6.4, P.mcdonalds.pt[1]], 0.52, 0.71)
      s.label('Hala Olivia', 'lab--w', () => [P.hala_olivia.pt[0], 7.8, P.hala_olivia.pt[1]], 0.54, 0.71)
      s.label('Olivia Star', 'lab--g', () => [P.olivia_star.pt[0], 10.6, P.olivia_star.pt[1]], 0.52, 0.71)
      s.tick = (p, l) => {
        const ruleOn = p > 0.22
        ru1.classList.toggle('active', ruleOn)
        tg1.classList.toggle('on', ruleOn)
        r1sub.textContent = ruleOn ? 'wyjście 8:05 · 9 → 199 · 46 min' : 'wyjście 8:03 · 6 · 45 min'
        world.showPin('A', 1, DT)
        world.showPin('B', 1 - win(p, 0.44, 0.56), OBC)
        world.showWalk('walkDtZk', 1)
        world.showRoute('tram6Dl', 1, ruleOn ? 0.16 : 0.9, ruleOn ? null : l)
        world.showRoute('tram9Dl', 1, ruleOn ? 0.95 : 0.35, ruleOn && p < 0.45 ? l : null)
        world.showWalk('walkWp', ruleOn ? 1 : 0.4)
        world.showRoute('bus199Dl', ruleOn ? win(p, 0.22, 0.38) : 0.25, ruleOn ? 1 : 0.3, ruleOn && p < 0.78 ? l : null)
        world.showWalk('walkPrzObc2', ruleOn ? 1 : 0.35)
        world.showVehicle('tram9', 'tram9Dl', clamp(p / 0.3), p < 0.34)
        const busU = clamp((p - 0.2) / 0.65) * 0.9
        world.showVehicle('bus199', 'bus199Dl', busU, p >= 0.2 && p < 0.9)
      }
    },

    // 11. ASYSTENT GŁOSOWY AI (Gemini: z Długiego Targu nad morze, porównanie dwóch plaż)
    glos(s) {
      s.cam = [
        { t: 0, tx: 220, ty: 0, tz: 370, dist: 165, yaw: -16, pitch: 44, fov: 36, shift: 210 },
        { t: 0.45, tx: 60, ty: 0, tz: 10, dist: 470, yaw: 4, pitch: 48, fov: 37, shift: 95 },
        { t: 1, tx: 10, ty: 0, tz: -150, dist: 560, yaw: 10, pitch: 48, fov: 38, shift: 45 },
      ]
      s.demo = true
      const barsArr = [12, 24, 38, 54, 42, 26, 36, 22, 12, 6]
      const card = s.add(
        `<div class="voice-card">
          <div class="vtag">Asystent głosowy Gemini</div>
          <div class="voice-stage">
            <div class="voice-wing voice-wing--left">${barsArr.map((h) => `<span class="voice-bar" style="height:${h}px"></span>`).join('')}</div>
            <div class="voice-mic voice-mic--rec">
              <svg viewBox="0 0 24 24" width="38" height="38" fill="none" stroke="currentColor" stroke-width="2">
                <rect x="9" y="3" width="6" height="11" rx="3" fill="currentColor"/>
                <path d="M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21M8.5 21h7"/>
              </svg>
            </div>
            <div class="voice-wing voice-wing--right">${barsArr.map((h) => `<span class="voice-bar" style="height:${h}px"></span>`).join('')}</div>
          </div>
          <div class="voice-status"><span class="voice-dot"></span><span class="vt">0:03</span><span>Nagrywam…</span></div>
          <div class="voice-heard"><span class="muted" style="display:block;font-size:0.78rem">USŁYSZAŁEM</span><span class="tx caret"></span></div>
          <div class="explain" style="width:100%">Godziny liczy nasz planer RAPTOR, nigdy model językowy.</div>
        </div>`,
        { left: '4.5rem', top: '12.5rem', a: 0.02, b: 0.93, d: 0.05, fx: 'left' }
      )
      const proposals = s.add(
        `<div style="display:flex;flex-direction:column;gap:0.85rem;width:25.5rem">
          <div class="variant sel">
            <div class="vtag">Propozycja 1 · Plaża w Brzeźnie</div>
            <div class="vrow"><span class="vtime">8:01 → 8:40</span><span class="vdur">39 min</span></div>
            <div class="vrow"><span>${lineBadge('tram', '3')} bezpośrednio</span>${CH.sch}</div>
          </div>
          <div class="variant">
            <div class="vtag">Propozycja 2 · Plaża w Jelitkowie</div>
            <div class="vrow"><span class="vtime">8:05 → 8:52</span><span class="vdur">47 min</span></div>
            <div class="vrow"><span>${lineBadge('tram', '2')} bezpośrednio</span>${CH.sch}</div>
          </div>
        </div>`,
        { right: '3.5rem', bottom: '9.5rem', a: 0.44, b: 0.93, d: 0.05, fx: 'right' }
      )
      const bars = [...card.querySelectorAll('.voice-bar')]
      const mic = card.querySelector('.voice-mic')
      const vt = card.querySelector('.vt')
      const tx = card.querySelector('.tx')

      s.label('Brzeźno · 39 min', 'lab--g', () => new THREE.Vector3(B[0], 22, B[1]), 0.46, 0.92)
      s.label('Jelitkowo · 47 min', 'lab--g', () => new THREE.Vector3(B2[0], 22, B2[1]), 0.5, 0.92)

      s.tick = (p, l) => {
        const rec = p < 0.46
        mic.classList.toggle('voice-mic--rec', rec)
        vt.textContent = `0:0${Math.min(4, Math.floor(l))}`
        bars.forEach((b, i) => {
          const sY = rec ? 0.35 + 0.85 * Math.abs(Math.sin(l * 6.5 + i * 0.7)) : 0.28
          b.style.transform = `scaleY(${sY.toFixed(3)})`
        })
        tx.textContent = typed('Jestem na Długim Targu, chcę nad morze', win(p, 0.06, 0.42))
        proposals.style.opacity = win(p, 0.44, 0.52)
        world.showPin('A', 1, DT)
        world.showPin('B', win(p, 0.44, 0.56), B)
        world.showPin('B2', win(p, 0.48, 0.6), B2)
        world.showRoute('tram3Dl', win(p, 0.46, 0.72), 1, l)
        world.showRoute('tram2Jel', win(p, 0.5, 0.76), 1, l)
        world.showVehicle('tram3', 'tram3Dl', clamp((p - 0.58) / 0.38), p > 0.58)
        world.showVehicle('tram2J', 'tram2Jel', clamp((p - 0.58) / 0.38), p > 0.58)
      }
    },

    // 12. PRZYSTANKI W POBLIŻU (Długi Targ: Żabi Kruk, Targ Chlebowy, Żuraw)
    pobliskie(s) {
      s.cam = [
        { t: 0, tx: 228, ty: 0, tz: 384, dist: 105, yaw: -22, pitch: 44, fov: 35, shift: 215 },
        { t: 1, tx: 228, ty: 0, tz: 384, dist: 78, yaw: 24, pitch: 42, fov: 33, shift: 210 },
      ]
      s.demo = true
      const rows = data.nearby
      s.add(
        `<div class="panel">
          ${panelHeader('map')}
          <div class="body">
            <div class="h5">Przystanki w pobliżu · Długi Targ</div>
            ${rows
              .slice(0, 4)
              .map((st, idx) => {
                const dep = st.departures[0]
                return `
              <div class="nearby-stop">
                <div class="nearby-head"><b>${st.name}</b><span class="muted">${st.distance_m} m · ${st.walk_minutes} min pieszo</span></div>
                <div class="nearby-dep">
                  ${lineBadge(dep.kind, dep.line)}
                  <span>→ ${dep.headsign}</span>
                  <span class="nearby-cd">za ${dep.minutes_until} min</span>
                  ${idx % 2 === 0 ? CH.live : CH.sch}
                </div>
              </div>`
              })
              .join('')}
          </div>
        </div>`,
        { left: '4.5rem', top: '12rem', a: 0.02, b: 0.93, d: 0.05, fx: 'left' }
      )
      const pts = rows.map((r) => r.pt)
      const offsets = [
        [6, 6.5, -4],
        [9, 3.2, 6],
        [-6, 3.5, 6],
      ]
      rows.slice(0, 3).forEach((r, i) => {
        const [ox, oy, oz] = offsets[i]
        s.label(`${r.distance_m} m · za ${r.departures[0].minutes_until} min`, i === 0 ? 'lab--g' : '', () => new THREE.Vector3(r.pt[0] + ox, oy, r.pt[1] + oz), 0.14 + i * 0.08, 0.92)
      })
      s.tick = (p, l) => {
        world.showPin('A', 1, DT)
        world.pulsePin('A', l)
        world.showStops(pts, win(p, 0.05, 0.25))
        pts.forEach((pt, i) => world.showRing(i, pt, (l * 0.65 + i * 0.25) % 1, COL.cta, 12))
        world.showRoute('tram9Dl', 1, 0.45)
        world.showRoute('tram2Jel', 1, 0.45)
        world.showVehicle('tram9', 'tram9Dl', clamp((p - 0.15) / 0.8) * 0.06)
      }
    },

    // 13. TRZY STYLE WYGLĄDU (Szałwia domyślny, Grafit, Krem)
    motywy(s) {
      s.cam = [
        { t: 0, tx: 120, ty: 0, tz: 250, dist: 300, yaw: 14, pitch: 46, fov: 36, shift: 0 },
        { t: 1, tx: 150, ty: 0, tz: 300, dist: 330, yaw: -14, pitch: 48, fov: 36, shift: 0 },
      ]
      s.add(
        `<div class="theme-grid">
          <div class="theme-card theme-card--szalwia">
            <div style="display:flex;justify-content:space-between;align-items:center">
              <strong style="font-size:1.45rem">Szałwia</strong>
              <span class="chip rule">Domyślny</span>
            </div>
            <p style="font-size:0.95rem;opacity:0.86">Złamana biel, szałwiowa zieleń i wysoki kontrast dla mapy w świetle dziennym.</p>
            <div class="theme-swatch-row">
              <span class="theme-swatch" style="background:#f7f5ef"></span>
              <span class="theme-swatch" style="background:#9caf88"></span>
              <span class="theme-swatch" style="background:#1f6338"></span>
              <span class="theme-swatch" style="background:#269e58"></span>
            </div>
          </div>
          <div class="theme-card theme-card--grafit">
            <div style="display:flex;justify-content:space-between;align-items:center">
              <strong style="font-size:1.45rem">Grafit</strong>
              <span class="chip" style="background:#202933;color:#cbd5e1;border-color:#334155">Ciemny</span>
            </div>
            <p style="font-size:0.95rem;opacity:0.86">Ciemny HUD z przyciemnionymi kafelkami mapy i czytelną nocną paletą.</p>
            <div class="theme-swatch-row">
              <span class="theme-swatch" style="background:#14191f"></span>
              <span class="theme-swatch" style="background:#1e293b"></span>
              <span class="theme-swatch" style="background:#38bdf8"></span>
              <span class="theme-swatch" style="background:#34d399"></span>
            </div>
          </div>
          <div class="theme-card theme-card--krem">
            <div style="display:flex;justify-content:space-between;align-items:center">
              <strong style="font-size:1.45rem">Krem</strong>
              <span class="chip" style="background:#e7dac7;color:#3b2418;border-color:#6c4f3e">Ciepły</span>
            </div>
            <p style="font-size:0.95rem;opacity:0.86">Kremowy papier, espresso dla autobusów i karmelowy akcent tramwajowy.</p>
            <div class="theme-swatch-row">
              <span class="theme-swatch" style="background:#f2e8da"></span>
              <span class="theme-swatch" style="background:#3b2418"></span>
              <span class="theme-swatch" style="background:#aa5a16"></span>
              <span class="theme-swatch" style="background:#6c4f3e"></span>
            </div>
          </div>
        </div>`,
        { left: '4.5rem', top: '16.5rem', a: 0.03, b: 0.92, d: 0.05, fx: 'pop' }
      )
      s.tick = (p, l) => {
        world.showRoute('tram6Dw', 1, 0.9, l)
        world.showRoute('tram3Dworzec', 1, 0.9, l)
        world.showRoute('tram2Jel', 1, 0.85, l)
        world.showVehicle('tram6', 'tram6Dw', (l * 0.05) % 1)
        world.showVehicle('tram3', 'tram3Dworzec', (0.05 + l * 0.05) % 1)
      }
    },

    // 14. OUTRO: Podsumowanie i inżynieria jakości
    outro(s) {
      s.cam = [
        { t: 0, tx: 190, ty: 0, tz: 330, dist: 240, yaw: -16, pitch: 40, fov: 36, shift: 245 },
        { t: 1, tx: 60, ty: 0, tz: 60, dist: 560, yaw: 20, pitch: 40, fov: 37, shift: 255 },
      ]
      s.noHead = true
      s.add(
        `<div class="hero-card" style="width:52rem">
          <div style="display:flex;align-items:center;gap:1.4rem">
            <img src="/assets/gogdansk-logo.webp" alt="" style="width:7rem;height:7rem">
            <div>
              <div style="font-size:4.5rem;font-weight:800;letter-spacing:-0.03em;line-height:1">
                <span style="background:var(--sz-green-cta);color:#fff;padding:0.05rem 0.78rem;border-radius:0.8rem;margin-right:0.3rem">Go</span>Gdańsk
              </div>
              <div style="font-size:1.75rem;font-weight:700;color:var(--sz-forest);margin-top:0.35rem">
                Wyjdź w najlepszym momencie.
              </div>
            </div>
          </div>
          <div style="display:grid;grid-template-columns:repeat(2,1fr);gap:0.85rem">
            <div class="stat-pill">FastAPI · React 19 · TS<small>architektura warstwowa + SQLite</small></div>
            <div class="stat-pill">1071 testów backendu<small>pokrycie 99,7% · oracle 20 tys. · mutanty</small></div>
            <div class="stat-pill">224 testy frontendu<small>Vitest · oxlint · mypy --strict</small></div>
            <div class="stat-pill">RAPTOR + OSM + GTFS<small>ulice, kształty i dane na żywo ZTM</small></div>
          </div>
          <div style="font-size:1.65rem;font-weight:800;color:var(--sz-green-cta)">github.com/jpajak479/gogdansk</div>
        </div>`,
        { left: '4.5rem', top: '10.5rem', a: 0.04, b: 0.94, d: 0.06, fx: 'pop' }
      )
      s.tick = (p, l) => {
        world.showRoute('tram3Dworzec', 1, 0.9, l)
        world.showRoute('tram6Dw', 1, 0.95, l)
        world.showRoute('tram9Dl', 1, 0.9, l)
        world.showRoute('tram2Jel', 1, 0.9, l)
        world.showStops(HERO_STOPS, 1)
        world.showPin('A', 1, DT)
        world.showPin('B', 1, OBC)
        world.showVehicle('tram3', 'tram3Dworzec', (0.1 + l * 0.06) % 1)
        world.showVehicle('tram6', 'tram6Dw', (0.05 + l * 0.06) % 1)
        world.showVehicle('tram9', 'tram9Dl', (0.2 + l * 0.07) % 1)
        world.showVehicle('tram2J', 'tram2Jel', (0.5 + l * 0.07) % 1)
      }
    },
  }
}
