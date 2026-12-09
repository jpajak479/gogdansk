import test from 'node:test'
import assert from 'node:assert/strict'
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { execFileSync } from 'node:child_process'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { pathToFileURL } from 'node:url'
import * as THREE from 'three'
import {
  LEAD,
  TAIL,
  audioPath,
  alignPath,
  buildAudioPlan,
  buildTimeline,
  chunkCaption,
  computeTimeline,
  buildAlignedCaptions,
  remapAudioTime,
  sceneLead,
  sceneTail,
} from '../timeline.mjs'
import { evalCameraTrack, pickActiveCaption, projectToScreen, clamp, smooth } from '../src/camera.js'
import { buildTtsRequestBody, normalizeAlignment, parseCliArgs } from '../tts.mjs'
import { XELERIT_SHAPES } from '../src/xelerit-shapes.js'

test('chunkCaption zwraca pustą tablicę dla pustego tekstu i zachowuje krótkie zdania', () => {
  assert.deepEqual(chunkCaption('   '), [])
  assert.deepEqual(chunkCaption('Krótkie zdanie w Gdańsku.'), ['Krótkie zdanie w Gdańsku.'])
})

test('chunkCaption dzieli długie zdania na granicach zdań i przecinków', () => {
  const text =
    'Algorytm RAPTOR szuka połączeń do dwóch przesiadek, porównuje rozkłady jazdy, uwzględnia realne ścieżki piesze w OpenStreetMap, oraz wybiera cztery najlepsze warianty.'
  const parts = chunkCaption(text, 75)
  assert.ok(parts.length >= 2)
  for (const part of parts) {
    assert.ok(part.length <= 75, `Za długi napis (${part.length}): ${part}`)
  }
  assert.equal(parts.join(' ').replace(/\s+/g, ' '), text)
})

test('computeTimeline w trybie bez lektora respektuje LEAD, TAIL, min oraz kolejne przedziały', () => {
  const miniScript = {
    scenes: [
      { id: 'a', min: 5.0, text: 'Pierwsze krótkie zdanie.' },
      { id: 'b', min: 1.0, text: 'Drugie zdanie testowe z kilkoma słowami dla sprawdzenia czasu trwania.' },
    ],
  }
  const tl = computeTimeline(miniScript, { audioExists: () => false })
  assert.equal(tl.hasVoice, false)
  assert.equal(tl.scenes.length, 2)
  assert.equal(tl.scenes[0].start, 0)
  assert.equal(tl.scenes[0].dur, 5.0)
  assert.equal(tl.scenes[0].voiceStart, LEAD)
  assert.equal(tl.scenes[1].start, tl.scenes[0].end)
  assert.equal(tl.total, tl.scenes[1].end)
  for (const sc of tl.scenes) {
    assert.ok(sc.dur >= LEAD + sc.speech + TAIL - 1e-9 || sc.dur === sc.min)
    for (const cap of sc.captions) {
      assert.ok(cap.a >= sc.voiceStart - 1e-9)
      assert.ok(cap.b <= sc.end - TAIL + 1e-9)
      assert.ok(!/[,;]$/.test(cap.text))
    }
  }
})

test('computeTimeline z lektorem korzysta z czasu trwania zwróconego przez probe', () => {
  const miniScript = {
    scenes: [
      { id: 'intro', min: 3.0, text: 'GoGdańsk. Planer podróży.' },
      { id: 'outro', min: 2.0, text: 'Do zobaczenia na trasie.' },
    ],
  }
  const durations = { intro: 6.2, outro: 4.1 }
  const tl = computeTimeline(miniScript, {
    audioExists: () => true,
    probe: (file) => (file.endsWith('intro.mp3') ? durations.intro : durations.outro),
    audioDir: new URL('file:///tmp/fake-audio/'),
  })
  assert.equal(tl.hasVoice, true)
  assert.equal(tl.scenes[0].voiced, true)
  assert.equal(tl.scenes[0].speech, 6.2)
  assert.ok(Math.abs(tl.scenes[0].dur - (LEAD + 6.2 + TAIL)) < 1e-9)
  assert.ok(Math.abs(tl.scenes[1].start - tl.scenes[0].end) < 1e-9)
})

test('script.json zawiera komplet 14 scen z wymaganymi polami', () => {
  const script = JSON.parse(readFileSync(new URL('../script.json', import.meta.url), 'utf8'))
  assert.equal(script.scenes.length, 14)
  const ids = new Set()
  for (const sc of script.scenes) {
    assert.ok(typeof sc.id === 'string' && sc.id.length > 0)
    assert.ok(!ids.has(sc.id), `Duplikat sceny: ${sc.id}`)
    ids.add(sc.id)
    assert.ok(typeof sc.kicker === 'string' && sc.kicker.length > 0)
    assert.ok(typeof sc.title === 'string' && sc.title.length > 0)
    assert.ok(typeof sc.text === 'string' && sc.text.length > 0)
    assert.ok(typeof sc.min === 'number' && sc.min > 0)
  }
})

test('evalCameraTrack interpoluje klatki kluczowe, zaciska krańce i obsługuje pojedynczą klatkę', () => {
  const single = [{ t: 0, tx: 10, ty: 2, tz: -20, dist: 100, yaw: 0, pitch: 45, fov: 35, shift: 120 }]
  const pSingle = evalCameraTrack(single, 0.5)
  assert.equal(pSingle.tgt.x, 10)
  assert.equal(pSingle.tgt.y, 2)
  assert.equal(pSingle.tgt.z, -20)
  assert.equal(pSingle.fov, 35)
  assert.equal(pSingle.shift, 120)

  const multi = [
    { t: 0.0, tx: 0, tz: 0, dist: 200, yaw: 0, pitch: 40, fov: 38, shift: 0 },
    { t: 0.5, tx: 50, tz: -100, dist: 150, yaw: 15, pitch: 50, fov: 34, shift: 140 },
    { t: 1.0, tx: 100, tz: -200, dist: 100, yaw: 30, pitch: 60, fov: 30, shift: 240 },
  ]
  const startPose = evalCameraTrack(multi, -0.5)
  const midPose = evalCameraTrack(multi, 0.5)
  const endPose = evalCameraTrack(multi, 1.5)

  assert.equal(startPose.tgt.x, 0)
  assert.equal(startPose.fov, 38)
  assert.equal(midPose.tgt.x, 50)
  assert.equal(midPose.tgt.z, -100)
  assert.equal(midPose.fov, 34)
  assert.equal(endPose.tgt.x, 100)
  assert.equal(endPose.shift, 240)
  assert.ok(midPose.pos.distanceTo(midPose.tgt) < startPose.pos.distanceTo(startPose.tgt))
  assert.ok(endPose.pos.distanceTo(endPose.tgt) < midPose.pos.distanceTo(midPose.tgt))
  assert.equal(clamp(2, 0, 1), 1)
  assert.equal(smooth(0.5), 0.5)
})

test('projectToScreen obsługuje zarówno THREE.Vector3, jak i tablicę współrzędnych', () => {
  const cam = new THREE.PerspectiveCamera(40, 1920 / 1080, 1, 1000)
  cam.position.set(0, 10, 50)
  cam.lookAt(0, 0, 0)
  cam.updateMatrixWorld()
  const fromVec = projectToScreen(new THREE.Vector3(0, 0, 0), cam, 1920, 1080)
  const fromArr = projectToScreen([0, 0, 0], cam, 1920, 1080)
  assert.ok(Math.abs(fromVec.x - fromArr.x) < 1e-6)
  assert.ok(Math.abs(fromVec.y - fromArr.y) < 1e-6)
  assert.ok(Math.abs(fromVec.x - 960) < 1)
  assert.ok(Math.abs(fromVec.y - 540) < 1)
})

test('script.json używa centralnych przejść logo i nie wspomina firmy w napisach', () => {
  const script = JSON.parse(readFileSync(new URL('../script.json', import.meta.url), 'utf8'))
  const validTransitions = new Set(['none', 'glass', 'logo', 'swoop', 'iris'])
  assert.ok(script.scenes.some((sc) => sc.transition === 'logo'))
  for (const sc of script.scenes) {
    assert.ok(validTransitions.has(sc.transition), `Nieznane przejście: ${sc.transition}`)
    const combined = `${sc.kicker} ${sc.title} ${sc.text}`.toLowerCase()
    assert.equal(combined.includes('xelerit'), false)
  }
})

test('sceny i szablon HTML spełniają wymagania końcówki, legendy i nakładki logo', () => {
  const scenesSrc = readFileSync(new URL('../src/scenes.js', import.meta.url), 'utf8')
  const indexHtml = readFileSync(new URL('../src/index.html', import.meta.url), 'utf8')
  assert.ok(scenesSrc.includes('github.com/jpajak479/gogdansk'))
  assert.equal(scenesSrc.includes('jpajak479.pl/gogdansk'), false)
  assert.equal(scenesSrc.includes('realtime · na żywo'), false)
  assert.equal(scenesSrc.includes('estimated · szacunek'), false)
  assert.ok(indexHtml.includes('id="wipe-logo"'))
})

test('logo Xelerit ma wektorowe kształty 3D z otworami w „e” i jest osadzone na Olivia Star', () => {
  assert.equal(XELERIT_SHAPES.dark.length, 5)
  assert.equal(XELERIT_SHAPES.light.length, 3)
  assert.deepEqual(
    XELERIT_SHAPES.dark.map((g) => g.holes.length),
    [0, 1, 0, 1, 0],
  )
  assert.ok(XELERIT_SHAPES.aspect > 0.25 && XELERIT_SHAPES.aspect < 0.4)
  assert.ok(XELERIT_SHAPES.redBox[2] > 0.2 && XELERIT_SHAPES.redBox[3] > 0.2)

  for (const glyph of [...XELERIT_SHAPES.dark, ...XELERIT_SHAPES.light]) {
    const shape = new THREE.Shape(glyph.outer.map(([x, y]) => new THREE.Vector2(x, y)))
    for (const hole of glyph.holes) {
      shape.holes.push(new THREE.Path(hole.map(([x, y]) => new THREE.Vector2(x, y))))
    }
    const geo = new THREE.ExtrudeGeometry(shape, { depth: 0.05, bevelEnabled: false })
    assert.ok(geo.attributes.position.count > 12)
    geo.dispose()
  }

  const worldSrc = readFileSync(new URL('../src/world.js', import.meta.url), 'utf8')
  assert.ok(worldSrc.includes('buildXelerit3DSculpture'))
  assert.equal(worldSrc.includes('signBack'), false)
  assert.equal(worldSrc.includes('xelerit-logo.png'), false)
  const obcIdx = worldSrc.indexOf('places.obc')
  const starIdx = worldSrc.indexOf('places.olivia_star')
  const sculptureMountIdx = worldSrc.indexOf('buildXelerit3DSculpture(')
  assert.ok(obcIdx !== -1 && starIdx !== -1)
  assert.ok(sculptureMountIdx > starIdx)
})

test('computeTimeline i buildAlignedCaptions wyrównują napisy dokładnie do znaków audio (.align.json)', () => {
  const text = 'GoGdańsk. Planer podróży.'
  const spoken = 'Go Gdańsk. Planer podróży.'
  const chars = [...spoken]
  // Pierwsze zdanie („Go Gdańsk.”, indeksy 0..9) zajmuje 0.10..1.40s, potem pauza do 2.00s, drugie zdanie 2.00..4.20s
  const starts = chars.map((_, i) => (i <= 9 ? 0.1 + i * 0.12 : i === 10 ? 1.4 : 2.0 + (i - 11) * 0.14))
  const ends = chars.map((ch, i) => (i <= 9 ? (i === 9 ? 1.4 : 0.22 + i * 0.12) : ch === ' ' ? 2.0 : 2.14 + (i - 11) * 0.14))
  const fakeScript = { scenes: [{ id: 'intro', min: 4.5, text, spoken }] }
  const fakeAlign = { alignment: { characters: chars, character_start_times_seconds: starts, character_end_times_seconds: ends } }

  const tl = computeTimeline(fakeScript, {
    audioExists: () => true,
    alignExists: () => true,
    readAlign: () => fakeAlign,
    probe: () => 4.5,
  })
  assert.equal(tl.hasVoice, true)
  assert.equal(tl.hasAlignedCaptions, true)
  assert.equal(tl.scenes[0].aligned, true)
  assert.equal(tl.scenes[0].captions.length, 2)
  assert.equal(tl.scenes[0].captions[0].text, 'GoGdańsk.')
  assert.equal(tl.scenes[0].captions[1].text, 'Planer podróży.')
  assert.ok(Math.abs(tl.scenes[0].captions[0].a - (LEAD + 0.1)) < 1e-6)
  assert.ok(Math.abs(tl.scenes[0].captions[0].b - (LEAD + 1.4)) < 1e-6)
  assert.ok(Math.abs(tl.scenes[0].captions[1].a - (LEAD + 2.0)) < 1e-6)

  const bad = buildAlignedCaptions(['A', 'B'], ['A'], fakeAlign, LEAD, 4.5)
  assert.equal(bad, null)

  const camelNorm = normalizeAlignment({ characters: chars, characterStartTimesSeconds: starts, characterEndTimesSeconds: ends })
  assert.deepEqual(camelNorm.character_start_times_seconds, starts)
  assert.deepEqual(camelNorm.character_end_times_seconds, ends)
})

test('script.json zachowuje spójną liczbę kwestii między text a spoken oraz ustawienia emocjonalnego głosu', () => {
  const script = JSON.parse(readFileSync(new URL('../script.json', import.meta.url), 'utf8'))
  assert.ok(script.voice.stability <= 0.45)
  assert.ok(script.voice.style >= 0.3)
  assert.equal(script.voice.use_speaker_boost, true)
  const zrodla = script.scenes.find((s) => s.id === 'zrodla')
  assert.ok(zrodla.text.includes('czas rzeczywisty'))

  for (let i = 0; i < script.scenes.length; i++) {
    const s = script.scenes[i]
    const visualChunks = chunkCaption(s.text)
    const spokenChunks = chunkCaption(s.spoken || s.text)
    assert.equal(visualChunks.length, spokenChunks.length, `Niezgodna liczba napisów dla sceny ${s.id}`)
    const req = buildTtsRequestBody(script.scenes, i, script.voice)
    assert.equal(req.modelId, 'eleven_multilingual_v2')
    assert.equal(req.languageCode, undefined)
    assert.equal(req.voiceSettings.useSpeakerBoost, true)
    assert.equal(req.text, (s.spoken || s.text).trim())
    if (i > 0) assert.ok(req.previousText.length > 0)
    if (i + 1 < script.scenes.length) assert.ok(req.nextText.length > 0)
    const reqV3 = buildTtsRequestBody(script.scenes, i, script.voice, 'eleven_v3')
    assert.equal(reqV3.languageCode, 'pl')
  }

  const parsed = parseCliArgs([
    '--voice', 'v123', '--only', 'intro,outro', '--out-dir', 'audio/test',
    '--stability', '0.68', '--style', '0.08', '--no-next', '--force',
  ])
  assert.equal(parsed.voiceOverride, 'v123')
  assert.equal(parsed.outDirRel, 'audio/test')
  assert.equal(parsed.stabilityOverride, 0.68)
  assert.equal(parsed.styleOverride, 0.08)
  assert.equal(parsed.noNext, true)
  assert.equal(parsed.force, true)
  assert.deepEqual([...parsed.only], ['intro', 'outro'])

  const calmReq = buildTtsRequestBody(script.scenes, 3, script.voice, '', {
    noNext: true,
    stability: 0.68,
    style: 0.08,
  })
  assert.equal(calmReq.voiceSettings.stability, 0.68)
  assert.equal(calmReq.voiceSettings.style, 0.08)
  assert.equal(calmReq.nextText, undefined)
})

test('pickActiveCaption mostkuje krótkie pauzy wewnątrz sceny i nie opóźnia kolejnego napisu', () => {
  const caps = [
    { text: 'Pierwsze zdanie.', a: 1.0, b: 2.5 },
    { text: 'Drugie zdanie.', a: 2.8, b: 4.5 },
    { text: 'Nowa scena.', a: 6.2, b: 7.5 },
  ]
  // W krótkiej pauzie (0.30s) napis pozostaje stabilny bez migotania
  const midPause = pickActiveCaption(caps, 2.65)
  assert.equal(midPause.text, 'Pierwsze zdanie.')
  assert.equal(midPause.opacity, 1)

  // Dokładnie na 0.04s przed drugim zdaniem przełącza się od razu na drugie
  const handoff = pickActiveCaption(caps, 2.76)
  assert.equal(handoff.text, 'Drugie zdanie.')
  assert.equal(handoff.opacity, 1)

  // Na granicy scen (>0.48s przerwy) znika czysto przed kolejną sceną
  assert.equal(pickActiveCaption(caps, 5.2), null)
})

test('script.json używa fonetycznego Goł Gdańsk w spoken przy zachowaniu GoGdańsk na ekranie', () => {
  const script = JSON.parse(readFileSync(new URL('../script.json', import.meta.url), 'utf8'))
  const gogdanskScenes = script.scenes.filter((s) => s.text.includes('GoGdańsk'))
  assert.ok(gogdanskScenes.length >= 3)
  for (const s of gogdanskScenes) {
    assert.ok(s.spoken.includes('Goł Gdańsk'), `Brak fonetycznego "Goł Gdańsk" w scenie ${s.id}`)
    assert.ok(!s.spoken.includes('GoGdańsk'), `Napis "GoGdańsk" pozostał w spoken sceny ${s.id}`)
    assert.ok(!/\bGo Gdańsk\b/.test(s.spoken), `Niefonetyczne "Go Gdańsk" pozostało w spoken sceny ${s.id}`)
  }
})

test('buildTimeline oraz audioPath obsługują niestandardowy katalog audioDir bez względu na końcowy ukośnik', () => {
  assert.ok(audioPath('intro', 'audio/pawel').endsWith('/video-v2/audio/pawel/intro.mp3'))
  assert.ok(alignPath('intro', new URL('../audio/pawel', import.meta.url)).endsWith('/video-v2/audio/pawel/intro.align.json'))

  const dir = mkdtempSync(join(tmpdir(), 'tl-audio-'))
  try {
    const scriptPath = join(dir, 'script.json')
    writeFileSync(
      scriptPath,
      JSON.stringify({
        scenes: [{ id: 's1', min: 1, text: 'GoGdańsk.', spoken: 'Goł Gdańsk.' }],
      })
    )
    writeFileSync(join(dir, 's1.mp3'), 'stub')
    writeFileSync(
      join(dir, 's1.align.json'),
      JSON.stringify({
        characters: [...'Goł Gdańsk.'],
        character_start_times_seconds: [0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0],
        character_end_times_seconds: [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.2],
      })
    )
    const tl = buildTimeline(pathToFileURL(scriptPath), {
      audioDir: dir,
      probe: () => 1.5,
    })
    assert.equal(tl.hasVoice, true)
    assert.equal(tl.hasAlignedCaptions, true)
    assert.equal(tl.scenes[0].captions[0].text, 'GoGdańsk.')
  } finally {
    rmSync(dir, { recursive: true, force: true })
  }
})

test('pierwsza i ostatnia scena mają zaktualizowane kwestie, a przejścia planszy GoGdańsk są wydłużone o +0.5 s', () => {
  const script = JSON.parse(readFileSync(new URL('../script.json', import.meta.url), 'utf8'))
  const intro = script.scenes[0]
  const outro = script.scenes[script.scenes.length - 1]
  assert.equal(intro.id, 'intro')
  assert.equal(intro.text, 'GoGdańsk to planer podróży komunikacją miejską oparty na prawdziwych rozkładach.')
  assert.equal(intro.spoken, 'Goł Gdańsk to planer podróży komunikacją miejską oparty na prawdziwych rozkładach.')
  assert.equal(outro.id, 'outro')
  assert.equal(outro.text, 'GoGdańsk - wyjdź w najlepszym momencie')
  assert.equal(outro.spoken, 'Goł Gdańsk, wyjdź w najlepszym momencie.')
  assert.equal(/fastapi|react|oracle/i.test(outro.spoken), false)

  assert.equal(sceneLead({ transition: 'logo' }), 0.74)
  assert.equal(sceneLead({ transition: 'glass' }), 0.74)
  assert.equal(sceneTail({ id: 'zrodla' }, { transition: 'logo' }, false), 0.56)

  const mainSrc = readFileSync(new URL('../src/main.js', import.meta.url), 'utf8')
  assert.ok(mainSrc.includes('dt > -0.58 && dt < 0.7'))
  assert.ok(mainSrc.includes('activeLogo <= 0.35'))
  assert.ok(mainSrc.includes('speechEndRel + 0.04'))
  execFileSync(process.execPath, ['--check', new URL('../src/main.js', import.meta.url).pathname])
})

test('buildAudioPlan skraca pusty ogon i długie pauzy w środku oraz zachowuje synchronizację napisów', () => {
  const spoken = 'Pierwsze zdanie. Drugie zdanie.'
  const chars = [...spoken]
  // 0..15 ('Pierwsze zdanie.') kończy się o 2.0s, pauza 2.0..3.1s (1.1s), 17..30 ('Drugie zdanie') 3.1..5.0s, cisza końcowa 5.0..6.2s
  const starts = chars.map((_, i) => (i <= 15 ? 0.12 + i * 0.11 : i === 16 ? 2.0 : 3.1 + (i - 17) * 0.13))
  const ends = chars.map((_, i) =>
    i <= 14 ? 0.23 + i * 0.11 : i === 15 ? 2.0 : i === 16 ? 3.1 : i === chars.length - 1 ? 6.2 : 3.23 + (i - 17) * 0.13
  )
  const align = { alignment: { characters: chars, character_start_times_seconds: starts, character_end_times_seconds: ends } }
  const rawSilences = [
    { start: 0, end: 0.11 },
    { start: 1.98, end: 3.09 },
    { start: 5.01, end: 5.45 },
    { start: 5.46, end: 6.2 }, // 10ms trzask wewnątrz ogona powinien zostać scalony
  ]
  const plan = buildAudioPlan(6.2, align, rawSilences)
  assert.ok(plan.trimStart > 0.05 && plan.trimStart < 0.1)
  assert.ok(plan.trimEnd > 4.85 && plan.trimEnd < 5.2, `Nieoczekiwany trimEnd: ${plan.trimEnd}`)
  assert.equal(plan.cuts.length, 1)
  assert.ok(plan.cuts[0].end - plan.cuts[0].start > 0.7)
  assert.ok(plan.effectiveSpeech < 4.5)

  const mappedStart2 = remapAudioTime(3.1, plan)
  assert.ok(Math.abs(mappedStart2 - (3.1 - plan.trimStart - (plan.cuts[0].end - plan.cuts[0].start))) < 1e-6)

  const tl = computeTimeline(
    { scenes: [{ id: 's1', min: 2.0, text: spoken, spoken }] },
    {
      audioExists: () => true,
      alignExists: () => true,
      readAlign: () => align,
      probe: () => 6.2,
      audioSilences: () => rawSilences,
    }
  )
  assert.equal(tl.scenes[0].captions.length, 2)
  assert.ok(tl.scenes[0].captions[0].b <= tl.scenes[0].captions[1].a + 1e-6)
  assert.ok(tl.scenes[0].captions[1].b <= tl.scenes[0].voiceStart + tl.scenes[0].speech + 1e-6)
})
