// Przycina ciszę na początku i końcu nagrań lektora (granice z alignmentu ElevenLabs) i przesuwa znaczniki czasu.
// Dzięki temu przerwy między scenami zależą tylko od LEAD/TAIL w timeline.mjs, a nie od ciszy doklejonej przez TTS.
import { readFileSync, writeFileSync, existsSync, mkdirSync, copyFileSync, renameSync } from 'node:fs'
import { execFileSync } from 'node:child_process'
import { join, dirname } from 'node:path'
import { probeDuration } from './timeline.mjs'

const PAD_START = 0.04
const PAD_END = 0.15


function shiftAlignment(aln, by) {
  if (!aln?.characters) return aln
  const s = (aln.character_start_times_seconds ?? []).map((t) => Math.max(0, +(t - by).toFixed(3)))
  const e = (aln.character_end_times_seconds ?? []).map((t) => Math.max(0, +(t - by).toFixed(3)))
  return { ...aln, character_start_times_seconds: s, character_end_times_seconds: e }
}

/** Przycina jeden plik mp3 w miejscu (oryginał ląduje w <dir>/untrimmed/). Zwraca {before, after} w sekundach. */
export function trimSceneAudio(mp3File, alignFile) {
  const payload = JSON.parse(readFileSync(alignFile, 'utf8'))
  const aln = payload.alignment
  if (!aln?.character_start_times_seconds?.length) return null
  const before = probeDuration(mp3File)
  const cutStart = Math.max(0, Number(aln.character_start_times_seconds[0]) - PAD_START)

  const backupDir = join(dirname(mp3File), 'untrimmed')
  mkdirSync(backupDir, { recursive: true })
  const name = mp3File.split('/').pop()
  const aName = alignFile.split('/').pop()
  if (!existsSync(join(backupDir, name))) copyFileSync(mp3File, join(backupDir, name))
  if (!existsSync(join(backupDir, aName))) copyFileSync(alignFile, join(backupDir, aName))

  // Koniec mowy = koniec ostatniej litery (znak interpunkcji w alignmencie sięga do końca pliku, więc go pomijamy).
  let lastLetter = aln.characters.length - 1
  while (lastLetter > 0 && !/\p{L}/u.test(aln.characters[lastLetter])) lastLetter--
  const cutEnd = Math.min(before, Number(aln.character_end_times_seconds[lastLetter]) + PAD_END)
  const tmp = `${mp3File}.tmp.mp3`
  execFileSync('ffmpeg', [
    '-y', '-loglevel', 'error', '-i', mp3File,
    '-ss', cutStart.toFixed(3), '-t', (cutEnd - cutStart).toFixed(3),
    '-c:a', 'libmp3lame', '-q:a', '2', '-ar', '44100', tmp,
  ])
  renameSync(tmp, mp3File)
  payload.alignment = shiftAlignment(aln, cutStart)
  if (payload.normalized_alignment) payload.normalized_alignment = shiftAlignment(payload.normalized_alignment, cutStart)
  writeFileSync(alignFile, JSON.stringify(payload, null, 2))
  return { before, after: probeDuration(mp3File) }
}

if (process.argv[1] === new URL(import.meta.url).pathname) {
  const dir = new URL(`./${process.argv[2] || 'audio'}/`, import.meta.url).pathname
  const script = JSON.parse(readFileSync(new URL('./script.json', import.meta.url), 'utf8'))
  for (const sc of script.scenes) {
    const r = trimSceneAudio(join(dir, `${sc.id}.mp3`), join(dir, `${sc.id}.align.json`))
    if (r) console.log(`${sc.id}: ${r.before.toFixed(2)} s → ${r.after.toFixed(2)} s`)
  }
}
