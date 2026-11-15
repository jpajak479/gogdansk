// Buduje deterministyczną oś czasu ze scenariusza i opcjonalnych plików audio (.mp3 + .align.json) oraz dzieli napisy na wygodne kwestie.
import { readFileSync, existsSync, writeFileSync, mkdirSync } from 'node:fs'
import { execFileSync, spawnSync } from 'node:child_process'

export const LEAD = 0.3 // oddech wizualny przed startem lektora
export const TAIL = 0.5 // oddech po zakończeniu kwestii

const silencesCache = new Map()

export function sceneLead(scene) {
  if (!scene) return LEAD
  if (scene.transition === 'logo' || scene.transition === 'glass') return 0.74
  if (scene.transition === 'iris') return 0.54
  if (scene.transition === 'none') return 0.4
  return LEAD
}

export function sceneTail(scene, nextScene, isLast = false) {
  if (isLast) return 0.75
  if (nextScene?.transition === 'logo' || nextScene?.transition === 'glass') return 0.56
  if (nextScene?.transition === 'iris') return 0.48
  return TAIL
}

export function detectSilences(file) {
  if (!existsSync(file)) return []
  if (silencesCache.has(file)) return silencesCache.get(file)
  const res = spawnSync(
    'ffmpeg',
    ['-i', file, '-af', 'silencedetect=noise=-44dB:d=0.05', '-f', 'null', '-'],
    { encoding: 'utf8' }
  )
  const raw = []
  let s0 = null
  for (const line of (res.stderr || '').split('\n')) {
    const m1 = line.match(/silence_start:\s*([0-9.-]+)/)
    const m2 = line.match(/silence_end:\s*([0-9.-]+)/)
    if (m1) s0 = Math.max(0, parseFloat(m1[1]))
    if (m2) {
      raw.push({ start: s0 ?? 0, end: parseFloat(m2[1]) })
      s0 = null
    }
  }
  if (s0 !== null) raw.push({ start: s0, end: Infinity })
  silencesCache.set(file, raw)
  return raw
}

/** Wyznacza bezpieczne przycięcie ciszy na końcach oraz kompresję długich pauz (>0.44s → 0.32s) bez naruszania słów. */
export function buildAudioPlan(rawDur, alignPayload, rawSilences = []) {
  const al = alignPayload?.alignment?.characters ? alignPayload.alignment : alignPayload
  const chars = al?.characters
  const starts = al?.character_start_times_seconds ?? al?.characterStartTimesSeconds
  const ends = al?.character_end_times_seconds ?? al?.characterEndTimesSeconds

  let wordEnd = rawDur
  if (Array.isArray(chars) && Array.isArray(ends) && chars.length === ends.length && chars.length > 0) {
    let wi1 = chars.length - 1
    while (wi1 > 0 && !/[\p{L}\p{N}]/u.test(chars[wi1])) wi1--
    if (Number.isFinite(Number(ends[wi1]))) wordEnd = Number(ends[wi1])
  }

  const merged = []
  for (const s of rawSilences) {
    const start = Math.max(0, Math.min(rawDur, s.start))
    const end = Math.max(start, Math.min(rawDur, Number.isFinite(s.end) ? s.end : rawDur))
    const prev = merged[merged.length - 1]
    if (prev && start - prev.end < 0.035) {
      prev.end = Math.max(prev.end, end)
    } else if (end > start) {
      merged.push({ start, end })
    }
  }

  let trimStart = 0
  if (merged.length && merged[0].start <= 0.03) {
    const cand = Math.max(0, merged[0].end - 0.025)
    if (cand >= 0.04) trimStart = cand
  }

  let trimEnd = rawDur
  const lastSil = merged[merged.length - 1]
  if (lastSil && lastSil.end >= rawDur - 0.04 && lastSil.end - lastSil.start >= 0.08) {
    const safeEnd = Math.max(wordEnd, lastSil.start) + 0.09
    if (rawDur - safeEnd >= 0.06) trimEnd = Math.min(rawDur, safeEnd)
  }

  const cuts = []
  for (const s of merged) {
    if (s.start <= trimStart + 0.12 || s.end >= trimEnd - 0.12) continue
    if (s.end - s.start > 0.44) {
      const cs = s.start + 0.1
      const ce = s.end - 0.22
      if (ce - cs >= 0.08) cuts.push({ start: cs, end: ce })
    }
  }

  const segments = []
  let cur = trimStart
  for (const c of cuts) {
    segments.push({ start: cur, end: c.start })
    cur = c.end
  }
  segments.push({ start: cur, end: trimEnd })

  const effectiveSpeech = Math.max(0.2, segments.reduce((acc, sg) => acc + (sg.end - sg.start), 0))
  const needsFilter = cuts.length > 0 || trimStart > 0 || trimEnd < rawDur - 0.001
  return { rawDur, trimStart, trimEnd, cuts, segments, effectiveSpeech, needsFilter }
}

export function remapAudioTime(t, plan) {
  if (!plan || !plan.needsFilter) return t
  let x = Math.min(Math.max(Number(t), plan.trimStart), plan.trimEnd)
  let shift = plan.trimStart
  for (const c of plan.cuts) {
    if (x <= c.start) break
    if (x < c.end) {
      x = c.start
      break
    }
    shift += c.end - c.start
  }
  return Math.max(0, Math.min(plan.effectiveSpeech, x - shift))
}

function normalizeAudioDir(baseDir = new URL('./audio/', import.meta.url)) {
  if (baseDir instanceof URL) return baseDir.href.endsWith('/') ? baseDir : new URL(`${baseDir.href}/`)
  const trimmed = String(baseDir).replace(/\/+$/, '') || '.'
  return new URL(`${trimmed}/`, import.meta.url)
}

export function audioPath(id, baseDir) {
  return new URL(`${id}.mp3`, normalizeAudioDir(baseDir)).pathname
}

export function alignPath(id, baseDir) {
  return new URL(`${id}.align.json`, normalizeAudioDir(baseDir)).pathname
}

export function probeDuration(file) {
  const out = execFileSync('ffprobe', [
    '-v', 'error',
    '-show_entries', 'format=duration',
    '-of', 'csv=p=0',
    file,
  ])
  const parsed = parseFloat(out.toString().trim())
  if (!Number.isFinite(parsed) || parsed <= 0) {
    throw new Error(`Nieprawidłowy czas trwania pliku audio: ${file}`)
  }
  return parsed
}

/** Dzieli tekst sceny na napisy ≤ maxLen znaków na granicach zdań i przecinków. */
export function chunkCaption(text, maxLen = 82) {
  const clean = text.trim()
  if (!clean) return []
  const sentences = (clean.match(/[^.!?]+[.!?]?/g) || []).map((x) => x.trim()).filter(Boolean)
  const chunks = []
  for (const sentence of sentences) {
    if (sentence.length <= maxLen) {
      chunks.push(sentence)
      continue
    }
    let cur = ''
    for (const part of sentence.split(/(?<=,)\s+/)) {
      if (cur && `${cur} ${part}`.length > maxLen) {
        chunks.push(cur)
        cur = part
      } else {
        cur = cur ? `${cur} ${part}` : part
      }
    }
    if (cur) chunks.push(cur)
  }
  return chunks
}

function findSpanInAlignment(alignedStr, nonWsMap, denseAligned, chunk, searchState) {
  const exact = alignedStr.indexOf(chunk, searchState.pos)
  if (exact !== -1) {
    const start = exact
    const end = exact + chunk.length
    searchState.pos = end
    const denseBefore = alignedStr.slice(0, end).replace(/\s+/g, '').length
    searchState.densePos = Math.max(searchState.densePos, denseBefore)
    return [start, end]
  }
  const denseChunk = chunk.replace(/\s+/g, '')
  if (!denseChunk) return null
  const dIdx = denseAligned.indexOf(denseChunk, searchState.densePos)
  if (dIdx === -1) return null
  const start = nonWsMap[dIdx]
  const end = nonWsMap[dIdx + denseChunk.length - 1] + 1
  searchState.densePos = dIdx + denseChunk.length
  searchState.pos = end
  return [start, end]
}

/** Wyznacza dokładne czasy [a, b] każdego napisu na podstawie tablicy znaków ElevenLabs. */
export function buildAlignedCaptions(textParts, spokenParts, alignPayload, voiceStart, speech, audioPlan = null) {
  if (!textParts.length || textParts.length !== spokenParts.length) return null
  const alignment = alignPayload?.alignment?.characters ? alignPayload.alignment : alignPayload
  const chars = alignment?.characters
  const starts = alignment?.character_start_times_seconds ?? alignment?.characterStartTimesSeconds
  const ends = alignment?.character_end_times_seconds ?? alignment?.characterEndTimesSeconds
  if (!Array.isArray(chars) || !Array.isArray(starts) || !Array.isArray(ends)) return null
  if (!chars.length || chars.length !== starts.length || chars.length !== ends.length) return null

  const alignedStr = chars.join('')
  const nonWsMap = []
  let denseAligned = ''
  for (let i = 0; i < alignedStr.length; i++) {
    if (!/\s/.test(alignedStr[i])) {
      nonWsMap.push(i)
      denseAligned += alignedStr[i]
    }
  }

  const searchState = { pos: 0, densePos: 0 }
  const spans = spokenParts.map((sp) => findSpanInAlignment(alignedStr, nonWsMap, denseAligned, sp, searchState))
  if (spans.some((s) => !s)) return null

  const rawWindows = spans.map(([startIdx, endIdx]) => {
    let i0 = startIdx
    let i1 = endIdx - 1
    while (i0 <= i1 && /\s/.test(alignedStr[i0])) i0++
    while (i1 >= i0 && /\s/.test(alignedStr[i1])) i1--
    if (i0 > i1) return null
    let j1 = i1
    while (j1 > i0 && !/[\p{L}\p{N}]/u.test(alignedStr[j1])) j1--
    const mappedEndFull = remapAudioTime(Number(ends[i1]), audioPlan)
    const mappedEndWord = remapAudioTime(Number(ends[j1]), audioPlan)
    const cleanRelB = mappedEndFull - mappedEndWord > 0.35 ? mappedEndWord + 0.1 : mappedEndFull
    const relA = Math.max(0, remapAudioTime(Number(starts[i0]), audioPlan))
    const relB = Math.min(speech, Math.max(relA + 0.08, cleanRelB))
    return { relA, relB }
  })
  if (rawWindows.some((w) => !w || !Number.isFinite(w.relA) || !Number.isFinite(w.relB))) return null

  return textParts.map((raw, i) => {
    const cur = rawWindows[i]
    const next = rawWindows[i + 1]
    const a = voiceStart + cur.relA
    const cappedRelB = next ? Math.min(cur.relB, Math.max(cur.relA + 0.08, next.relA)) : cur.relB
    const b = Math.max(a + 0.08, voiceStart + cappedRelB)
    return { text: raw.replace(/[,;]$/, ''), a, b }
  })
}

function buildProportionalCaptions(parts, voiceStart, speech) {
  const totalChars = Math.max(1, parts.reduce((sum, p) => sum + p.length, 0))
  let capCursor = voiceStart
  return parts.map((raw) => {
    const partDur = speech * (raw.length / totalChars)
    const cap = { text: raw.replace(/[,;]$/, ''), a: capCursor, b: capCursor + partDur }
    capCursor += partDur
    return cap
  })
}

/** Wylicza czasy startu i końca wszystkich scen oraz przedziały wyświetlania napisów. */
export function computeTimeline(
  script,
  {
    audioExists = existsSync,
    probe = probeDuration,
    alignExists = existsSync,
    readAlign = (f) => JSON.parse(readFileSync(f, 'utf8')),
    audioSilences = detectSilences,
    audioDir,
  } = {}
) {
  let cursor = 0
  let hasVoice = true
  let hasAlignedCaptions = true
  const scenes = script.scenes.map((scene, index) => {
    const nextScene = script.scenes[index + 1]
    const isLast = index === script.scenes.length - 1
    const lead = sceneLead(scene)
    const tail = sceneTail(scene, nextScene, isLast)

    const file = audioPath(scene.id, audioDir)
    const aFile = alignPath(scene.id, audioDir)
    const voiced = Boolean(audioExists(file))
    if (!voiced) hasVoice = false
    const spokenText = (scene.spoken || scene.text).trim()
    const words = spokenText.split(/\s+/).filter(Boolean).length
    const alignPayload = voiced && alignExists(aFile) ? readAlign(aFile) : null
    const rawSpeech = voiced ? probe(file) : Math.max(2.6, words / 2.45)
    const sils = voiced ? audioSilences(file) : []
    const audioPlan = voiced && (alignPayload || sils.length) ? buildAudioPlan(rawSpeech, alignPayload, sils) : null
    const speech = audioPlan ? audioPlan.effectiveSpeech : rawSpeech
    const minDur = voiced ? Math.min(scene.min ?? 3.8, 3.8) : (scene.min ?? 4.5)
    const dur = Math.max(minDur, lead + speech + tail)
    const voiceStart = cursor + lead
    const textParts = chunkCaption(scene.text)
    const spokenParts = chunkCaption(spokenText)

    let captions = null
    if (alignPayload) {
      captions = buildAlignedCaptions(textParts, spokenParts, alignPayload, voiceStart, speech, audioPlan)
    }
    const aligned = Boolean(captions)
    if (!aligned) {
      hasAlignedCaptions = false
      captions = buildProportionalCaptions(textParts, voiceStart, speech)
    }

    const out = {
      ...scene,
      index,
      start: cursor,
      end: cursor + dur,
      dur,
      lead,
      tail,
      speech,
      voiced,
      aligned,
      voiceStart,
      audioPlan,
      captions,
    }
    cursor += dur
    return out
  })
  return { scenes, total: cursor, hasVoice, hasAlignedCaptions }
}

export function buildTimeline(scriptUrl = new URL('./script.json', import.meta.url), opts = {}) {
  const script = JSON.parse(readFileSync(scriptUrl, 'utf8'))
  return computeTimeline(script, opts)
}

if (process.argv[1] === new URL(import.meta.url).pathname) {
  const tl = buildTimeline()
  mkdirSync(new URL('./out', import.meta.url), { recursive: true })
  writeFileSync(new URL('./out/timeline.json', import.meta.url), JSON.stringify(tl, null, 2))
  console.log(
    `Oś czasu: ${tl.scenes.length} scen, ${tl.total.toFixed(1)} s, lektor: ${
      tl.hasVoice ? (tl.hasAlignedCaptions ? 'tak (synchronizacja znakowa)' : 'tak (proporcjonalnie)') : 'brak (tryb napisów)'
    }`
  )
}
