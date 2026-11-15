// Generator narracji ElevenLabs (@elevenlabs/elevenlabs-js, /with-timestamps) z ciągłością prozodii i cache SHA-1.
import { ElevenLabsClient } from '@elevenlabs/elevenlabs-js'
import { readFileSync, existsSync, writeFileSync, mkdirSync } from 'node:fs'
import { createHash } from 'node:crypto'
import { join, normalize } from 'node:path'
import { audioPath, alignPath } from './timeline.mjs'
import { trimSceneAudio } from './trim.mjs'

const ROOT_DIR = new URL('.', import.meta.url).pathname
const DEFAULT_VOICE_ID = 'iCzRDxXsrROcDYzWimM9'

export function sceneSpokenText(scene) {
  return (scene.spoken || scene.text).trim()
}

export function parseCliArgs(argv = process.argv.slice(2)) {
  const val = (flag) => {
    const idx = argv.indexOf(flag)
    return idx >= 0 ? argv[idx + 1] : undefined
  }
  const num = (flag) => {
    const raw = val(flag)
    if (raw === undefined) return undefined
    const parsed = parseFloat(raw)
    return Number.isFinite(parsed) ? parsed : undefined
  }
  const onlyRaw = val('--only')
  return {
    force: argv.includes('--force'),
    listVoices: argv.includes('--list-voices'),
    query: val('--query') || '',
    addVoice: val('--add-voice') || '',
    voiceOverride: val('--voice') || '',
    modelOverride: val('--model') || '',
    outDirRel: val('--out-dir') || 'audio',
    noNext: argv.includes('--no-next'),
    stabilityOverride: num('--stability'),
    styleOverride: num('--style'),
    only: onlyRaw ? new Set(onlyRaw.split(',').map((s) => s.trim()).filter(Boolean)) : null,
  }
}

export function buildTtsRequestBody(scenes, idx, voiceCfg, modelOverride = '', extra = {}) {
  const cur = scenes[idx]
  const prev = idx > 0 ? sceneSpokenText(scenes[idx - 1]).slice(-220) : ''
  const next = !extra.noNext && idx + 1 < scenes.length ? sceneSpokenText(scenes[idx + 1]).slice(0, 220) : ''
  const modelId = modelOverride || voiceCfg.model || 'eleven_multilingual_v2'

  const mergedVoice = {
    ...voiceCfg,
    ...(extra.stability !== undefined ? { stability: extra.stability } : {}),
    ...(extra.style !== undefined ? { style: extra.style } : {}),
  }
  const voiceSettings = {}
  const settingsMap = {
    stability: 'stability',
    similarity_boost: 'similarityBoost',
    style: 'style',
    use_speaker_boost: 'useSpeakerBoost',
    speed: 'speed',
  }
  for (const [srcKey, dstKey] of Object.entries(settingsMap)) {
    if (mergedVoice[srcKey] !== undefined) voiceSettings[dstKey] = mergedVoice[srcKey]
  }

  const body = {
    text: sceneSpokenText(cur),
    modelId,
    outputFormat: 'mp3_44100_128',
    voiceSettings,
  }
  if (modelId !== 'eleven_multilingual_v2') body.languageCode = 'pl'
  if (prev) body.previousText = prev
  if (next) body.nextText = next
  return body
}

export function normalizeAlignment(aln) {
  if (!aln?.characters) return null
  const starts = aln.character_start_times_seconds ?? aln.characterStartTimesSeconds
  const ends = aln.character_end_times_seconds ?? aln.characterEndTimesSeconds
  if (!Array.isArray(starts) || !Array.isArray(ends)) return null
  return {
    characters: aln.characters,
    character_start_times_seconds: starts,
    character_end_times_seconds: ends,
  }
}

async function listFemalePolishVoices(client, key, query) {
  const ownJson = await client.voices.getAll()
  console.log('=== Głosy na koncie (/v1/voices) ===')
  for (const v of ownJson.voices || []) {
    const id = v.voiceId ?? v.voice_id
    const preview = v.previewUrl ?? v.preview_url ?? '-'
    const lbl = v.labels ? Object.values(v.labels).join(', ') : ''
    console.log(`- ${v.name} | id=${id} | category=${v.category || '-'} | ${lbl} | preview=${preview}`)
  }

  const libRes = await fetch(
    `https://api.elevenlabs.io/v1/shared-voices?language=pl&gender=female&page_size=40${
      query ? `&search=${encodeURIComponent(query)}` : ''
    }`,
    { headers: { 'xi-api-key': key } }
  )
  if (!libRes.ok) {
    console.warn(`GET /v1/shared-voices -> ${libRes.status}`)
    return
  }
  const libJson = await libRes.json()
  console.log('\n=== Biblioteka polska kobieca (/v1/shared-voices) ===')
  for (const v of libJson.voices || []) {
    const meta = [v.accent, v.age, v.descriptive, v.use_case].filter(Boolean).join(', ')
    console.log(
      `- ${v.name} | id=${v.voice_id} | owner=${v.public_owner_id} | ${meta} | preview=${v.preview_url || '-'}`
    )
  }
}

async function addSharedVoice(key, spec) {
  const [publicUserId, voiceId, ...rest] = spec.split(':')
  const newName = rest.join(':') || 'GoGdansk Lektorka'
  if (!publicUserId || !voiceId) {
    throw new Error('Użyj formatu: --add-voice <public_owner_id>:<voice_id>:<nazwa>')
  }
  const res = await fetch(`https://api.elevenlabs.io/v1/voices/add/${publicUserId}/${voiceId}`, {
    method: 'POST',
    headers: { 'xi-api-key': key, 'Content-Type': 'application/json' },
    body: JSON.stringify({ new_name: newName, bookmarked: true }),
  })
  if (!res.ok) throw new Error(`POST /v1/voices/add -> ${res.status}: ${(await res.text()).slice(0, 240)}`)
  const data = await res.json()
  console.log(`Dodano głos „${newName}” na konto: ELEVENLABS_VOICE_ID=${data.voice_id}`)
}

async function runCli() {
  const opts = parseCliArgs()
  const key = process.env.ELEVENLABS_API_KEY
  if (!key) {
    console.error('Brak ELEVENLABS_API_KEY w środowisku (uruchom z --env-file=../.env.local).')
    process.exit(1)
  }

  const client = new ElevenLabsClient()

  if (opts.listVoices) {
    await listFemalePolishVoices(client, key, opts.query)
    return
  }
  if (opts.addVoice) {
    await addSharedVoice(key, opts.addVoice)
    return
  }

  const outDir = normalize(join(ROOT_DIR, opts.outDirRel))
  if (!outDir.startsWith(ROOT_DIR)) {
    throw new Error(`Nieprawidłowy katalog docelowy poza video-v2: ${opts.outDirRel}`)
  }
  const baseUrl = new URL(`file://${outDir.endsWith('/') ? outDir : `${outDir}/`}`)
  const voiceId = opts.voiceOverride || process.env.ELEVENLABS_VOICE_ID || DEFAULT_VOICE_ID
  const script = JSON.parse(readFileSync(new URL('./script.json', import.meta.url), 'utf8'))
  mkdirSync(outDir, { recursive: true })
  const cacheFile = new URL('.cache.json', baseUrl)
  const cache = existsSync(cacheFile) ? JSON.parse(readFileSync(cacheFile, 'utf8')) : {}

  for (let i = 0; i < script.scenes.length; i++) {
    const scene = script.scenes[i]
    if (opts.only && !opts.only.has(scene.id)) continue

    const mp3File = audioPath(scene.id, baseUrl)
    const alnFile = alignPath(scene.id, baseUrl)
    const body = buildTtsRequestBody(script.scenes, i, script.voice, opts.modelOverride, {
      noNext: opts.noNext,
      stability: opts.stabilityOverride,
      style: opts.styleOverride,
    })
    const hash = createHash('sha1').update(voiceId + JSON.stringify(body)).digest('hex')

    if (!opts.force && cache[scene.id] === hash && existsSync(mp3File) && existsSync(alnFile)) {
      console.log(`${scene.id}: bez zmian, pomijam`)
      continue
    }

    const payload = await client.textToSpeech.convertWithTimestamps(voiceId, body)
    const audioB64 = payload.audioBase64 ?? payload.audio_base64
    if (!audioB64) {
      throw new Error(`${scene.id}: odpowiedź ElevenLabs nie zawiera audioBase64`)
    }
    writeFileSync(mp3File, Buffer.from(audioB64, 'base64'))
    writeFileSync(
      alnFile,
      JSON.stringify(
        {
          id: scene.id,
          voiceId,
          modelId: body.modelId,
          text: scene.text,
          spoken: body.text,
          alignment: normalizeAlignment(payload.alignment),
          normalized_alignment: normalizeAlignment(payload.normalizedAlignment ?? payload.normalized_alignment),
        },
        null,
        2
      )
    )
    const trimmed = trimSceneAudio(mp3File, alnFile)
    if (trimmed) console.log(`${scene.id}: przycięto ciszę ${trimmed.before.toFixed(2)} s → ${trimmed.after.toFixed(2)} s`)
    cache[scene.id] = hash
    writeFileSync(cacheFile, JSON.stringify(cache, null, 2))
    console.log(`${scene.id}: zapisano mp3 + align (${i + 1}/${script.scenes.length})`)
  }
}

if (process.argv[1] === new URL(import.meta.url).pathname) {
  runCli().catch((err) => {
    console.error(err?.body || err?.message || err)
    process.exit(1)
  })
}
