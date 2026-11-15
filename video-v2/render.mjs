// Deterministyczny renderer wideo 1920x1080: Chromium (Puppeteer) + window.__frame(t) + ffmpeg.
import http from 'node:http'
import { readFileSync, existsSync, mkdirSync, rmSync, writeFileSync } from 'node:fs'
import { extname, join, normalize } from 'node:path'
import { spawn, execFileSync } from 'node:child_process'
import { pathToFileURL } from 'node:url'
import puppeteer from 'puppeteer-core'
import { buildTimeline, audioPath } from './timeline.mjs'

const ROOT = new URL('.', import.meta.url).pathname
const args = process.argv.slice(2)
const arg = (name, def) => {
  const idx = args.indexOf(`--${name}`)
  return idx < 0 ? def : args[idx + 1]
}
const preview = args.includes('--preview')
const FPS = +arg('fps', preview ? 15 : 30)
const WORKERS = +arg('workers', 6)
const audioDirArg = arg('audio-dir', 'audio').replace(/\/+$/, '') || 'audio'
const audioDirAbs = normalize(join(ROOT, audioDirArg))
if (!audioDirAbs.startsWith(ROOT)) {
  console.error(`Nieprawidłowy --audio-dir poza video-v2/: ${audioDirArg}`)
  process.exit(1)
}
const audioBaseUrl = pathToFileURL(`${audioDirAbs}/`)

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.mjs': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.png': 'image/png',
  '.webp': 'image/webp',
  '.woff2': 'font/woff2',
  '.json': 'application/json; charset=utf-8',
}

function serve() {
  return new Promise((resolve) => {
    const srv = http.createServer((req, res) => {
      let reqPath = decodeURIComponent((req.url || '/').split('?')[0])
      if (reqPath === '/') reqPath = '/src/index.html'
      const allowRoot =
        reqPath.startsWith('/src/') ||
        reqPath.startsWith('/node_modules/') ||
        reqPath.startsWith('/assets/') ||
        reqPath.startsWith('/data/')
      const fullPath = normalize(join(ROOT, allowRoot ? reqPath : `/src${reqPath}`))
      if (!fullPath.startsWith(ROOT) || !existsSync(fullPath)) {
        res.writeHead(404)
        res.end()
        return
      }
      res.writeHead(200, { 'Content-Type': MIME[extname(fullPath)] || 'application/octet-stream' })
      res.end(readFileSync(fullPath))
    })
    srv.listen(0, '127.0.0.1', () => resolve(srv))
  })
}

async function openBrowser(tl, gdanskData, port) {
  const browser = await puppeteer.launch({
    executablePath: '/usr/bin/chromium',
    headless: true,
    args: [
      '--no-sandbox',
      '--ignore-gpu-blocklist',
      '--enable-unsafe-swiftshader',
      '--force-device-scale-factor=1',
      '--hide-scrollbars',
    ],
  })
  const page = await browser.newPage()
  await page.setViewport({ width: 1920, height: 1080, deviceScaleFactor: 1 })
  page.on('pageerror', (err) => console.error('PAGEERROR:', err.message))
  page.on('console', (msg) => {
    if (['error', 'warning'].includes(msg.type())) console.error('CONSOLE:', msg.text())
  })
  await page.goto(`http://127.0.0.1:${port}/src/index.html`, { waitUntil: 'networkidle0' })
  await page.waitForFunction('Boolean(window.__init)', { timeout: 25000 })
  await page.evaluate((timeline, data) => window.__init(timeline, data), tl, gdanskData)
  return { browser, page }
}

const dataPath = join(ROOT, 'data/gdansk.json')
if (!existsSync(dataPath)) {
  console.error('Brak data/gdansk.json — uruchom najpierw `npm run extract`.')
  process.exit(1)
}
const gdanskData = JSON.parse(readFileSync(dataPath, 'utf8'))
// Prawdziwe budynki, wody i obrysy landmarków z OSM (opcjonalne)
const cityPath = join(ROOT, 'data/buildings.json')
if (existsSync(cityPath)) gdanskData.city = JSON.parse(readFileSync(cityPath, 'utf8'))
const tl = buildTimeline(undefined, { audioDir: audioBaseUrl })
mkdirSync(join(ROOT, 'out'), { recursive: true })
writeFileSync(join(ROOT, 'out/timeline.json'), JSON.stringify(tl, null, 2))
const totalFrames = Math.ceil(tl.total * FPS)

if (arg('worker')) {
  const srv = await serve()
  const { browser, page } = await openBrowser(tl, gdanskData, srv.address().port)
  const from = +arg('from', 0)
  const to = +arg('to', totalFrames)
  const framesDir = join(ROOT, 'out/frames')
  for (let f = from; f < to; f++) {
    await page.evaluate((t) => window.__frame(t), f / FPS)
    await page.screenshot({
      path: join(framesDir, `${String(f).padStart(6, '0')}.jpg`),
      type: 'jpeg',
      quality: 94,
    })
  }
  await browser.close()
  srv.close()
  process.exit(0)
}

if (arg('stills')) {
  const srv = await serve()
  const { browser, page } = await openBrowser(tl, gdanskData, srv.address().port)
  const stillsDir = join(ROOT, 'out/stills')
  mkdirSync(stillsDir, { recursive: true })
  const mode = arg('stills')
  let stamps = []
  if (mode === 'scenes') {
    for (const s of tl.scenes) {
      stamps.push({ name: `${String(s.index + 1).padStart(2, '0')}_${s.id}_early`, t: s.start + s.dur * 0.32 })
      stamps.push({ name: `${String(s.index + 1).padStart(2, '0')}_${s.id}_main`, t: s.start + s.dur * 0.72 })
    }
  } else {
    stamps = mode.split(',').map((val) => {
      const t = Number(val)
      return { name: `t${t.toFixed(1).padStart(6, '0')}`, t }
    })
  }
  for (const item of stamps) {
    await page.evaluate((t) => window.__frame(t), item.t)
    await page.screenshot({ path: join(stillsDir, `${item.name}.png`) })
    console.log('still:', item.name, `@ ${item.t.toFixed(2)}s`)
  }
  await browser.close()
  srv.close()
  process.exit(0)
}

const framesDir = join(ROOT, 'out/frames')
const muxOnly = args.includes('--mux-only')
if (!muxOnly) {
  rmSync(framesDir, { recursive: true, force: true })
  mkdirSync(framesDir, { recursive: true })
}
console.log(
  `Renderuję ${totalFrames} klatek (${tl.total.toFixed(1)} s @ ${FPS} fps), ` +
    `procesów: ${WORKERS}, lektor: ${
      tl.hasVoice ? (tl.hasAlignedCaptions ? 'tak (napisy zsynchronizowane)' : 'tak') : 'nie (napisy)'
    }`
)
const perWorker = Math.ceil(totalFrames / WORKERS)
const t0 = Date.now()
if (!muxOnly) {
  await Promise.all(
    Array.from({ length: WORKERS }, (_, k) => {
      const from = k * perWorker
      const to = Math.min(totalFrames, from + perWorker)
      if (from >= to) return Promise.resolve()
      return new Promise((resolve, reject) => {
        const child = spawn(
          process.execPath,
          [
            new URL(import.meta.url).pathname,
            '--worker',
            '1',
            '--from',
            String(from),
            '--to',
            String(to),
            '--fps',
            String(FPS),
            '--audio-dir',
            audioDirArg,
          ],
          { stdio: 'inherit' }
        )
        child.on('exit', (code) => (code === 0 ? resolve() : reject(new Error(`worker ${k} exited with ${code}`))))
      })
    })
  )
}
console.log(`Klatki gotowe w ${((Date.now() - t0) / 1000).toFixed(1)} s, składam MP4…`)

const outFile = join(ROOT, arg('out', preview ? 'out/gogdansk-preview.mp4' : 'out/gogdansk-szalwia.mp4'))
const inputs = ['-framerate', String(FPS), '-i', join(framesDir, '%06d.jpg')]
let maps = []
const voiced = tl.scenes.filter((s) => s.voiced)
if (voiced.length) {
  const filt = []
  voiced.forEach((s, i) => {
    inputs.push('-i', audioPath(s.id, audioBaseUrl))
    const delayMs = Math.round(s.voiceStart * 1000)
    const segs = s.audioPlan?.segments?.length ? s.audioPlan.segments : [{ start: 0, end: s.speech }]
    if (segs.length === 1) {
      const seg = segs[0]
      const segDur = Math.max(0.05, seg.end - seg.start)
      const fadeOutAt = Math.max(0, segDur - 0.03).toFixed(4)
      filt.push(
        `[${i + 1}:a]aformat=sample_rates=44100:channel_layouts=stereo,` +
          `atrim=start=${seg.start.toFixed(4)}:end=${seg.end.toFixed(4)},asetpts=PTS-STARTPTS,` +
          `afade=t=in:st=0:d=0.015,afade=t=out:st=${fadeOutAt}:d=0.03,` +
          `adelay=${delayMs}:all=1[a${i}]`
      )
    } else {
      filt.push(
        `[${i + 1}:a]aformat=sample_rates=44100:channel_layouts=stereo,` +
          `asplit=${segs.length}${segs.map((_, k) => `[s${i}_${k}]`).join('')}`
      )
      segs.forEach((seg, k) => {
        const segDur = Math.max(0.05, seg.end - seg.start)
        const outDur = k === segs.length - 1 ? 0.03 : 0.015
        const fadeOutAt = Math.max(0, segDur - outDur).toFixed(4)
        filt.push(
          `[s${i}_${k}]atrim=start=${seg.start.toFixed(4)}:end=${seg.end.toFixed(4)},asetpts=PTS-STARTPTS,` +
            `afade=t=in:st=0:d=0.015,afade=t=out:st=${fadeOutAt}:d=${outDur}[p${i}_${k}]`
        )
      })
      filt.push(
        `${segs.map((_, k) => `[p${i}_${k}]`).join('')}concat=n=${segs.length}:v=0:a=1,adelay=${delayMs}:all=1[a${i}]`
      )
    }
  })
  filt.push(
    `${voiced.map((_, i) => `[a${i}]`).join('')}amix=inputs=${voiced.length}:normalize=0,` +
      `loudnorm=I=-16:TP=-1.5:LRA=11,aresample=44100,apad=whole_dur=${tl.total.toFixed(2)}[aout]`
  )
  maps = ['-filter_complex', filt.join(';'), '-map', '0:v', '-map', '[aout]', '-c:a', 'aac', '-b:a', '192k']
}

execFileSync(
  'ffmpeg',
  [
    '-y',
    '-loglevel',
    'error',
    ...inputs,
    ...maps,
    '-c:v',
    'libx264',
    '-preset',
    preview ? 'fast' : 'slow',
    '-crf',
    preview ? '22' : '17',
    '-pix_fmt',
    'yuv420p',
    '-movflags',
    '+faststart',
    ...(muxOnly ? [] : ['-t', tl.total.toFixed(2)]),
    outFile,
  ],
  { stdio: 'inherit' }
)
console.log('Gotowe:', outFile)
