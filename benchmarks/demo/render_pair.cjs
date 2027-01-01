// Render one-slot and two-slot traces without network access.
// Requires Node 20+, playwright-core, Chrome, FFmpeg, Lato and Noto Sans CJK KR.
const fs = require('node:fs')
const path = require('node:path')
const os = require('node:os')
const { spawnSync } = require('node:child_process')
const { chromium } = require('playwright-core')
const dir = __dirname

// Text-only README replays. Draw only measured output and the rates
// for that recording. All positions and timestamps are client-side.
function setupText({ raw, lang, type }) {
  const single = type === 'decode'
  const ko = lang === 'ko'
  const canvas = document.createElement('canvas')
  canvas.width = 1280
  canvas.height = single ? 398 : 566
  const ctx = canvas.getContext('2d', { alpha: false })
  const colors = ['#b4caff', '#64e9c3']
  const names = [ko ? '기본 Glimmer' : 'Stock Glimmer', 'Turbo v0.7.0']
  const font = (size, weight) => {
    ctx.font = weight + ' ' + size + 'px "Lato", "Noto Sans CJK KR", sans-serif'
  }
  const width = 570
  const spacing = 39
  ctx.textBaseline = 'alphabetic'

  function label(text, x, y, size, weight, color, align = 'left') {
    font(size, weight)
    ctx.fillStyle = color
    ctx.textAlign = align
    ctx.fillText(text, x, y)
    return ctx.measureText(text).width
  }

  // Lay out the full text once. A word never jumps back and forth
  // while its last few tokens are still arriving.
  function wrap(text) {
    font(27, 400)
    const lines = []
    let i = 0
    while (i < text.length) {
      if (text[i] === '\n') {
        i++
        continue
      }
      let end = i,
        space = -1
      while (end < text.length && text[end] !== '\n') {
        const next = end + (text.codePointAt(end) > 65535 ? 2 : 1)
        if (ctx.measureText(text.slice(i, next)).width > width - 4) break
        if (text[end] === ' ') space = next
        end = next
      }
      if (end === i) throw Error('Glyph too wide')
      if (end < text.length && text[end] !== '\n' && space > i) end = space
      lines.push([i, end])
      i = end
    }
    return lines
  }

  function view(row) {
    const origin = single ? -row.chunks[0][0] : row.start_us
    let text = ''
    const events = row.chunks.map((chunk) => {
      text += chunk[chunk.length - 1]
      return [origin + chunk[0], text.length]
    })
    return { text, events, lines: wrap(text), rate: (1000 * (row.generated_tokens - 1)) / row.decode_ms }
  }

  const engines = raw.map((record) => {
    const rows = single ? [record] : record.rows
    const lanes = rows.map(view)
    const us = single
      ? record.finish_us - record.chunks[0][0]
      : Math.max(...rows.map((r) => r.start_us + r.duration_us))
    const rate = single ? lanes[0].rate : (rows.reduce((n, r) => n + r.generated_tokens, 0) * 1e6) / us
    return { us, rate, lanes }
  })

  function showText(lane, x, y, us) {
    let n = 0
    for (const [at, end] of lane.events) {
      if (at > us) break
      n = end
    }
    const rows = lane.lines.filter(([start]) => start < n).slice(single ? -7 : -4)
    for (const [start, end] of rows) {
      const s = lane.text.slice(start, Math.min(end, n)).trimEnd()
      label(s, x, y, 27, 400, '#e1e8f1')
      y += spacing
    }
  }

  window.frame = (us) => {
    ctx.fillStyle = '#0d1117'
    ctx.fillRect(0, 0, canvas.width, canvas.height)
    engines.forEach((engine, i) => {
      const x = 36 + 640 * i,
        right = x + width,
        accent = colors[i]
      const nameWidth = label(names[i], x, 62, 34, 800, '#f6f8fc')
      const unit = label('tok/s', right, 62, 25, 700, accent, 'right')
      const value = label(engine.rate.toFixed(2), right - unit - 10, 62, 48, 900, accent, 'right')
      if (!single) {
        const size = label(ko ? '합산' : 'Total', right - unit - value - 24, 62, 22, 500, accent, 'right')
        if (nameWidth + unit + value + size + 38 > width) throw Error('Overlapping headings')
      }
      engine.lanes.forEach((lane, index) => {
        const top = 119 + index * 231
        if (!single) {
          const title = ko
            ? ['슬롯 1   달의 등대', '슬롯 2   자정 열차']
            : ['Slot 1   Lunar lighthouse', 'Slot 2   Midnight train']
          label(title[index], x, top, 25, 700, accent)
          label(lane.rate.toFixed(1) + ' tok/s', right, top, 25, 700, accent, 'right')
        }
        showText(lane, x, single ? 123 : top + 47, us)
      })
    })
    return canvas.toDataURL('image/png').split(',')[1]
  }
  return Math.max(...engines.map((e) => e.us))
}

// The original fixed-length token count chart is kept in the benchmark appendix.
function setupFixed({ raw, lang }) {
  const ko = lang === 'ko'
  const str = (en, kr) => (ko ? kr : en)
  const W = 1280,
    H = 836
  const canvas = document.createElement('canvas')
  canvas.width = W
  canvas.height = H
  const ctx = canvas.getContext('2d', { alpha: false })
  const c = {
    bg: '#090f1b',
    card: '#111d2e',
    strip: '#162436',
    muted: '#a9bcd1',
    white: '#f0f5ff',
    line: '#2a394e',
    track: '#2b3b50',
    text: '#e0e9f7',
    stock: '#a5bbff',
    turbo: '#57edc0',
    faint: '#71879f',
  }
  const clr = [c.stock, c.turbo],
    wash = ['#233459', '#123d3c']
  const family = '"Lato", "Noto Sans CJK KR", sans-serif'
  ctx.textBaseline = 'middle'
  const font = (size, weight = 700, mono = false) =>
    (ctx.font = weight + ' ' + size + 'px ' + (mono ? '"DejaVu Sans Mono"' : family))
  function label(s, x, y, size, color = c.white, weight = 700, alignment = 'left', mono = false) {
    font(size, weight, mono)
    ctx.fillStyle = color
    ctx.textAlign = alignment
    ctx.fillText(s, x, y)
    return ctx.measureText(s).width
  }
  function box(x, y, w, h, r, fill, stroke) {
    ctx.beginPath()
    ctx.roundRect(x, y, w, h, r)
    if (fill) {
      ctx.fillStyle = fill
      ctx.fill()
    }
    if (stroke) {
      ctx.strokeStyle = stroke
      ctx.lineWidth = 1.5
      ctx.stroke()
    }
  }
  function line(x, y, X, Y, col, width = 2) {
    ctx.beginPath()
    ctx.moveTo(x, y)
    ctx.lineTo(X, Y)
    ctx.strokeStyle = col
    ctx.lineWidth = width
    ctx.stroke()
  }
  function disk(x, y, r, col) {
    ctx.beginPath()
    ctx.arc(x, y, r, 0, Math.PI * 2)
    ctx.fillStyle = col
    ctx.fill()
  }
  function polygon(points, col) {
    ctx.beginPath()
    points.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)))
    ctx.closePath()
    ctx.fillStyle = col
    ctx.fill()
  }
  function glint(x, y, r, col) {
    ctx.beginPath()
    ctx.moveTo(x, y - r)
    for (let q = 0; q < 4; q++) {
      const a = (q * Math.PI) / 2
      ctx.quadraticCurveTo(
        x + (Math.sin(a) + Math.cos(a)) * r * 0.18,
        y + (Math.sin(a) - Math.cos(a)) * r * 0.18,
        x + Math.cos(a) * r,
        y + Math.sin(a) * r,
      )
    }
    ctx.closePath()
    ctx.fillStyle = col
    ctx.fill()
  }
  function icon(x, y, accent) {
    ctx.save()
    ctx.translate(x, y)
    ctx.lineJoin = 'round'
    ctx.lineCap = 'round'
    for (const s of [-1, 1]) {
      line(s * 10, -7, s * 17, 0, accent, 3)
      line(s * 10, 7, s * 17, 0, accent, 3)
    }
    line(-3, 11, 3, -11, accent, 3)
    ctx.restore()
  }
  const format = (v) => (v / 1e6).toFixed(2) + 's'
  const score = raw.map((r) => {
    const us = Math.max(...r.rows.map((s) => s.start_us + s.duration_us))
    const total = r.rows.reduce((n, s) => n + s.generated_tokens, 0)
    return { us, total, rate: (total * 1e6) / us }
  })
  const longest = Math.max(...score.map((m) => m.us))
  function headline(t) {
    ctx.fillStyle = c.bg
    ctx.fillRect(0, 0, W, H)
    glint(52, 48, 22, c.turbo)
    glint(71, 30, 8, c.stock)
    glint(34, 64, 6, c.stock)
    const first = label('Glimmer', 92, 45, 38, c.white, 900)
    line(113 + first, 29, 113 + first, 62, c.track, 2)
    label(str('Two slots · equal token counts', '2슬롯 · 동일한 토큰 수'), 135 + first, 46, 32, c.white, 800)
    label('TITAN RTX   /   30B INT4   /   DFlash2', 1242, 47, 22, c.muted, 700, 'right')
  }
  function panel(i, t) {
    const x = 26 + i * 626,
      w = 602,
      accent = clr[i],
      ink = wash[i],
      stats = score[i],
      m = raw[i]
    box(x, 94, w, 664, 21, c.card, i ? '#30514f' : '#2b3b57')
    box(x + 1, 95, w - 2, 153, [20, 20, 0, 0], i ? '#102a2d' : '#16233b')
    const name = i ? 'Turbo v0.7.0' : str('Stock Glimmer', '기본 Glimmer')
    label(name, x + 26, 130, 32, c.white, 900)
    if (i === 1) {
      const factor = (score[1].rate / score[0].rate).toFixed(2)
      const tag = str(factor + '× throughput', '처리량 ' + factor + '배')
      font(21, 800)
      const bw = Math.ceil(ctx.measureText(tag).width) + 30
      box(x + w - 26 - bw, 110, bw, 39, 10, accent)
      label(tag, x + w - 26 - bw / 2, 129, 21, '#072724', 800, 'center')
    }
    const num = label(stats.rate.toFixed(1), x + 23, 192, 68, accent, 900)
    label(str('Combined', '합산'), x + 33 + num, 173, 18, c.muted, 600)
    label('tok/s', x + 33 + num, 207, 28, accent, 700)
    label(str('Tokens', '생성 토큰'), x + 360, 176, 20, c.muted, 600, 'center')
    label(stats.total.toLocaleString('en-US'), x + 360, 211, 34, c.white, 900, 'center')
    label(str('Both done', '두 요청 완료'), x + w - 25, 176, 20, c.muted, 600, 'right')
    label(format(stats.us), x + w - 25, 211, 35, c.white, 900, 'right')
    line(x + 1, 248, x + w - 1, 248, i ? '#264843' : '#2b3b57')
    for (let j = 0; j < 2; j++) {
      const top = 248 + j * 254,
        y = top + 37,
        r = m.rows[j],
        tt = t - r.start_us
      const end = tt >= r.duration_us
      const first = r.first_us
      const active = tt >= first
      let position = 0
      while (position < r.arrival_us.length && r.arrival_us[position] <= tt) position++
      const fraction = position / r.generated_tokens
      if (j) line(x + 24, top, x + w - 24, top, c.line, 1.5)
      box(x + 26, y - 17, 99, 34, 8, ink)
      label('SLOT ' + (j + 1), x + 75, y, 19, accent, 700, 'center', true)
      icon(x + 156, y, accent)
      const name = str('Code task ', '코드 생성 ') + (j ? 'B' : 'A')
      label(name, x + 184, y, 24, c.white, 800)
      const state = end
        ? str('Done', '완료')
        : tt < 0
          ? str('Queued', '대기')
          : !active
            ? str('Waiting', '대기 중')
            : str('Streaming', '생성 중')
      font(21, 700)
      const width = ctx.measureText(state).width
      const a = x + w - 26 - width - 16
      if (end) {
        line(a - 8, y, a - 2, y + 6, accent, 3)
        line(a - 2, y + 6, a + 8, y - 6, accent, 3)
      } else disk(a, y, 5, active ? accent : c.faint)
      label(state, x + w - 26, y, 21, end || active ? accent : c.muted, 700, 'right')
      const size = label(String(position), x + 24, top + 117, 54, active ? c.white : c.muted, 900)
      label('/ 512', x + 38 + size, top + 125, 28, c.muted, 600)
      label(str('tokens', '토큰'), x + 32, top + 160, 19, c.muted, 500)
      const left = x + 270,
        span = 302
      for (let b = 0; b < 32; b++) {
        const start = b / 32,
          high = (b + 1) / 32
        const px = left + span * start,
          ph = 12 + 60 * high
        box(px, top + 160 - ph, 6, ph, 2, high <= fraction ? accent : c.track)
      }
      box(x + 26, top + 201, w - 52, 6, 3, c.track)
      if (fraction > 0) box(x + 26, top + 201, Math.max(4, Math.round((w - 52) * fraction)), 6, 3, accent)
      const firstLabel = str('First token', '첫 토큰')
      label(firstLabel + ' ' + format(first), x + 26, top + 228, 19, c.muted, 600)
      label(
        str(format(r.duration_us) + ' total', '완료 ' + format(r.duration_us)),
        x + w / 2,
        top + 228,
        19,
        c.muted,
        600,
        'center',
      )
      label(
        str('Decode ', '생성 ') + (((r.generated_tokens - 1) * 1000) / r.decode_ms).toFixed(1) + ' tok/s',
        x + w - 26,
        top + 228,
        20,
        accent,
        800,
        'right',
      )
    }
  }
  function bottom(t) {
    const mid = 797
    polygon(
      [
        [31, mid - 9],
        [31, mid + 9],
        [45, mid],
      ],
      c.turbo,
    )
    label(str('1× replay', '1× 원속도'), 57, mid, 21, c.white, 700)
    const desc = str('512 in + 512 out per slot', '슬롯당 입력 512 · 출력 512토큰')
    label(desc, 1247, mid, 20, c.muted, 600, 'right')
    const left = 233,
      len = 482
    box(left, mid - 3, len, 6, 3, c.track)
    const pos = Math.round((len * t) / longest)
    if (pos) box(left, mid - 3, pos, 6, 3, c.turbo)
    disk(left + pos, mid, 6, c.turbo)
    label(
      (t / 1e6).toFixed(1) + ' / ' + (longest / 1e6).toFixed(1) + 's',
      741,
      mid,
      20,
      c.white,
      700,
      'left',
      true,
    )
  }
  window.frame = (us) => {
    const t = Math.min(us, longest)
    headline(t)
    panel(0, t)
    panel(1, t)
    bottom(t)
    return canvas.toDataURL('image/png').split(',')[1]
  }
  return longest
}

async function render() {
  const lang = process.argv[2] || 'en',
    type = process.argv[3] || 'story'
  if (!['en', 'ko'].includes(lang) || !['fixed', 'story', 'decode'].includes(type))
    throw Error('Use en|ko decode|story|fixed')
  const name = type === 'fixed' ? 'fixed' : lang
  const source = type === 'decode' ? 'decode-' : 'pair-'
  const raw = ['stock', 'turbo'].map((n) =>
    JSON.parse(fs.readFileSync(path.join(dir, n + '-' + source + name + '.json'))),
  )
  const out = path.join(dir, source + (type === 'fixed' ? 'fixed-' : '') + lang + '.gif')
  const browser = await chromium.launch({
    executablePath: process.env.CHROME || '/usr/bin/google-chrome',
    headless: true,
    args: ['--disable-gpu', '--disable-background-networking', '--disable-dev-shm-usage'],
  })
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'glimmer-render-'))
  try {
    const page = await browser.newPage({ offline: true, locale: lang === 'ko' ? 'ko-KR' : 'en-US' })
    const duration = await page.evaluate(type === 'fixed' ? setupFixed : setupText, { raw, lang, type })
    const fps = type === 'fixed' ? 10 : 20
    const toPNG = async (ts) => Buffer.from(await page.evaluate((t) => window.frame(t), ts), 'base64')
    if (process.env.STILLS) {
      for (const t of [0, 0.22, 0.46, 0.73, 1]) {
        fs.writeFileSync(
          path.join(process.env.STILLS, [lang, type, t].join('-') + '.png'),
          await toPNG(t * duration),
        )
      }
      return
    }
    const frameCount = Math.ceil((duration * fps) / 1e6) + 1
    for (let i = 0; i < frameCount; i++) {
      fs.writeFileSync(path.join(tmp, String(i).padStart(5, '0') + '.png'), await toPNG((i * 1e6) / fps))
    }
    function encode(args) {
      const command = [
        '-v',
        'error',
        '-nostdin',
        '-y',
        '-filter_threads',
        '1',
        '-filter_complex_threads',
        '1',
        '-threads',
        '2',
        '-framerate',
        String(fps),
        '-i',
        '%05d.png',
        ...args,
      ]
      const r = spawnSync('ffmpeg', command, { cwd: tmp, stdio: 'inherit' })
      if (r.status !== 0) throw Error('FFmpeg failed')
    }
    encode(['-vf', 'palettegen=stats_mode=diff', '-frames:v', '1', '-threads', '1', 'palette.png'])
    encode([
      '-i',
      'palette.png',
      '-lavfi',
      'paletteuse=dither=none:diff_mode=rectangle',
      '-loop',
      '0',
      '-final_delay',
      '200',
      out,
    ])
    console.log(
      path.basename(out),
      frameCount,
      'frames /',
      duration / 1e6,
      's + 2s hold /',
      fs.statSync(out).size,
      'bytes',
    )
  } finally {
    await browser.close()
    fs.rmSync(tmp, { recursive: true, force: true })
  }
}
render().catch((e) => {
  console.error(e)
  process.exitCode = 1
})
