import { useAuth } from '@clerk/clerk-react'
import { useInView, useReducedMotion } from 'motion/react'
import { useEffect, useRef } from 'react'
import { Link } from 'react-router-dom'

// ── Hero: the first screen ──────────────────────────────────────────────────────────────────────────────────────────────
// Text on the left (headline, pitch, buttons, one line of proof). On the right, a "knowledge map" drawn on one 2D canvas:
// files (green for documents, amber for code) joined by lines, with the KnowledgeOS hub in the middle.
//   * it plays by itself: every few seconds light leaves the hub, runs to the exact files that answer a question, and those
//     files light up with a numbered citation and a small card saying where in the file the answer is;
//   * small dots flow along the lines and rings spread out from the hub, so the map is always alive;
//   * the files drift and move out of the way of the mouse; the lines near the cursor light up;
//   * hover a file to see its name; click one and light runs from the hub to it and its two nearest neighbours.
// No WebGL, no text outside the picture. With "reduce motion" it is drawn once and stands still.

const NODES = [
  { label: 'Handbook_2026.pdf', ext: 'PDF', kind: 'doc', x: 0.12, y: 0.15 },
  { label: 'Leave_policy.docx', ext: 'DOC', kind: 'doc', x: 0.3, y: 0.07 },
  { label: 'Onboarding.pptx', ext: 'PPT', kind: 'doc', x: 0.68, y: 0.07 },
  { label: 'Budget_Q3.xlsx', ext: 'XLS', kind: 'doc', x: 0.9, y: 0.19 },
  { label: 'notes.md', ext: 'MD', kind: 'doc', x: 0.06, y: 0.43 },
  { label: 'Contracts.pdf', ext: 'PDF', kind: 'doc', x: 0.93, y: 0.46 },
  { label: 'README.md', ext: 'MD', kind: 'doc', x: 0.1, y: 0.82 },
  { label: 'config.py', ext: 'PY', kind: 'code', x: 0.27, y: 0.29 },
  { label: 'rate_limit.py', ext: 'PY', kind: 'code', x: 0.73, y: 0.29 },
  { label: 'document.py', ext: 'PY', kind: 'code', x: 0.77, y: 0.63 },
  { label: 'files.js', ext: 'JS', kind: 'code', x: 0.91, y: 0.82 },
  { label: 'errors.js', ext: 'JS', kind: 'code', x: 0.62, y: 0.86 },
  { label: 'policy.py', ext: 'PY', kind: 'code', x: 0.37, y: 0.88 },
  { label: 'secrets.py', ext: 'PY', kind: 'code', x: 0.22, y: 0.64 },
  { label: 'chunker.py', ext: 'PY', kind: 'code', x: 0.3, y: 0.47 },
]
const HUB = { x: 0.5, y: 0.5 }
const at = (name) => NODES.findIndex((n) => n.label === name)

// What the map "answers", one question after the other: the files that hold the answer, and where in each.
const STORIES = [
  [
    { node: at('Handbook_2026.pdf'), where: 'Handbook_2026.pdf · p.2' },
    { node: at('Leave_policy.docx'), where: 'Leave_policy.docx · 4.2' },
  ],
  [
    { node: at('config.py'), where: 'config.py · lines 55-57' },
    { node: at('rate_limit.py'), where: 'rate_limit.py · limit_ask' },
  ],
  [
    { node: at('document.py'), where: 'document.py · MAX_FILE_SIZE' },
    { node: at('files.js'), where: 'files.js · MAX_FILE_BYTES' },
    { node: at('errors.js'), where: 'errors.js · 413 message' },
  ],
]
const PERIOD = 6.5 // seconds per story

// every file is joined to its two nearest neighbours (computed once)
const EDGES = (() => {
  const seen = new Set()
  const out = []
  NODES.forEach((a, i) => {
    NODES.map((b, j) => ({ j, d: (a.x - b.x) ** 2 + ((a.y - b.y) * 0.85) ** 2 }))
      .filter((o) => o.j !== i)
      .sort((p, q) => p.d - q.d)
      .slice(0, 2)
      .forEach(({ j }) => {
        const key = i < j ? `${i}-${j}` : `${j}-${i}`
        if (!seen.has(key)) {
          seen.add(key)
          out.push([i, j])
        }
      })
  })
  return out
})()

const DOC = '#0f6b5c'
const CODE = '#d99a0b'
const GLOW = '#f5b82e'
const MINT = '#7fd8c8'
const clamp = (v, lo = 0, hi = 1) => Math.min(hi, Math.max(lo, v))
const ease = (t) => 1 - (1 - t) ** 3

// Draws the map until the returned function is called. `live` is a ref: { start, custom, mouse, pos }.
function startMap(canvas, probe, live, reduced) {
  const ctx = canvas.getContext('2d')
  let w = 0
  let h = 0
  let raf = 0
  const offset = NODES.map(() => ({ x: 0, y: 0 }))

  function resize() {
    const dpr = Math.min(window.devicePixelRatio || 1, 2)
    const rect = canvas.getBoundingClientRect()
    w = rect.width
    h = rect.height
    canvas.width = Math.round(w * dpr)
    canvas.height = Math.round(h * dpr)
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
  }

  function card(x, y, ht, lines, strong, alpha, ink, surface) {
    ctx.save()
    ctx.globalAlpha = alpha
    ctx.font = '700 10.5px ui-sans-serif, system-ui, sans-serif'
    let pw = ctx.measureText(lines[0]).width
    if (lines[1]) {
      ctx.font = '500 10px ui-sans-serif, system-ui, sans-serif'
      pw = Math.max(pw, ctx.measureText(lines[1]).width)
    }
    pw += 16
    const ph = lines[1] ? 31 : 21
    const px = clamp(x, pw / 2 + 4, w - pw / 2 - 4)
    const above = y - ht / 2 - 10 - ph > 4
    const py = above ? y - ht / 2 - 10 - ph : y + ht / 2 + 10
    ctx.fillStyle = surface
    ctx.strokeStyle = strong ? GLOW : ink
    ctx.globalAlpha = alpha * (strong ? 1 : 0.9)
    ctx.lineWidth = strong ? 1.5 : 1
    ctx.beginPath()
    ctx.roundRect(px - pw / 2, py, pw, ph, 8)
    ctx.fill()
    ctx.stroke()
    ctx.globalAlpha = alpha
    ctx.fillStyle = ink
    ctx.textAlign = 'center'
    ctx.textBaseline = 'alphabetic'
    ctx.font = '700 10.5px ui-sans-serif, system-ui, sans-serif'
    ctx.fillText(lines[0], px, py + 13.5)
    if (lines[1]) {
      ctx.globalAlpha = alpha * 0.7
      ctx.font = '500 10px ui-sans-serif, system-ui, sans-serif'
      ctx.fillText(lines[1], px, py + 25.5)
    }
    ctx.restore()
  }

  function frame(now) {
    const run = live.current
    const t = now / 1000
    const css = getComputedStyle(probe.current)
    const ink = css.color
    const surface = css.backgroundColor
    ctx.clearRect(0, 0, w, h)
    const mouse = run.mouse

    // which story is playing, and how far into it we are (a clicked file starts its own)
    let cites
    let since
    if (reduced) {
      cites = STORIES[0]
      since = 5
    } else if (run.custom && now - run.custom.t0 < PERIOD * 1000) {
      cites = run.custom.cites
      since = (now - run.custom.t0) / 1000
    } else {
      if (run.custom) {
        run.custom = null
        run.start = now
      }
      const clock = (now - run.start) / 1000
      const k = Math.floor(clock / PERIOD)
      cites = STORIES[k % STORIES.length]
      since = clock - k * PERIOD
    }
    const fade = reduced ? 1 : clamp((PERIOD - since) / 0.7) // everything softens just before the next story

    // where every file is now: its place, a slow drift, and a push away from the mouse
    const pos = NODES.map((n, i) => {
      const o = offset[i]
      const bx = n.x * (w - 70) + 35 + (reduced ? 0 : Math.sin(t * 0.6 + i) * 5)
      const by = n.y * (h - 60) + 30 + (reduced ? 0 : Math.cos(t * 0.5 + i * 1.3) * 5)
      let tx = 0
      let ty = 0
      if (mouse && !reduced) {
        const dx = bx - mouse.x
        const dy = by - mouse.y
        const d = Math.hypot(dx, dy)
        if (d < 120 && d > 0.1) {
          const push = (120 - d) * 0.35
          tx = (dx / d) * push
          ty = (dy / d) * push
        }
      }
      o.x += (tx - o.x) * 0.12
      o.y += (ty - o.y) * 0.12
      return { x: bx + o.x, y: by + o.y }
    })
    run.pos = pos
    const hub = { x: HUB.x * w, y: HUB.y * h }

    // rings that spread out from the hub
    if (!reduced) {
      for (let r = 0; r < 3; r++) {
        const p = ((t / 3.2 + r / 3) % 1)
        ctx.globalAlpha = (1 - p) * 0.28
        ctx.strokeStyle = MINT
        ctx.lineWidth = 1.5
        ctx.beginPath()
        ctx.arc(hub.x, hub.y, 26 + p * 120, 0, Math.PI * 2)
        ctx.stroke()
      }
    }

    // faint spokes from the hub to every file, then the lines between files (those near the mouse light up)
    ctx.lineWidth = 1
    ctx.strokeStyle = ink
    ctx.globalAlpha = 0.05
    pos.forEach((p) => {
      ctx.beginPath()
      ctx.moveTo(hub.x, hub.y)
      ctx.lineTo(p.x, p.y)
      ctx.stroke()
    })
    EDGES.forEach(([i, j], e) => {
      let near = 0
      if (mouse && !reduced) {
        const mx = (pos[i].x + pos[j].x) / 2
        const my = (pos[i].y + pos[j].y) / 2
        near = clamp(1 - Math.hypot(mx - mouse.x, my - mouse.y) / 150)
      }
      ctx.globalAlpha = 0.16 + near * 0.4
      ctx.strokeStyle = near > 0.2 ? DOC : ink
      ctx.beginPath()
      ctx.moveTo(pos[i].x, pos[i].y)
      ctx.lineTo(pos[j].x, pos[j].y)
      ctx.stroke()
      if (!reduced) {
        // a small dot flows along the line
        const ph = (t * 0.1 + e * 0.37) % 1
        ctx.globalAlpha = 0.55
        ctx.fillStyle = MINT
        ctx.beginPath()
        ctx.arc(pos[i].x + (pos[j].x - pos[i].x) * ph, pos[i].y + (pos[j].y - pos[i].y) * ph, 1.8, 0, Math.PI * 2)
        ctx.fill()
      }
    })

    // light from the hub to each file that answers
    const arrive = cites.map((c, k) => {
      const p = reduced ? 1 : clamp((since - 0.25 - k * 0.25) / 0.9)
      const to = pos[c.node]
      const sign = to.x < hub.x ? -1 : 1
      const cx = (hub.x + to.x) / 2 + sign * 26
      const cy = (hub.y + to.y) / 2 - 26
      const point = (s) => {
        const u = 1 - s
        return { x: u * u * hub.x + 2 * u * s * cx + s * s * to.x, y: u * u * hub.y + 2 * u * s * cy + s * s * to.y }
      }
      if (p > 0) {
        ctx.globalAlpha = 0.55 * fade
        ctx.strokeStyle = GLOW
        ctx.lineWidth = 2
        ctx.lineCap = 'round'
        ctx.beginPath()
        for (let s = 0; s <= 24; s++) {
          const pt = point((s / 24) * ease(p))
          if (s === 0) ctx.moveTo(pt.x, pt.y)
          else ctx.lineTo(pt.x, pt.y)
        }
        ctx.stroke()
        if (p < 1) {
          const head = point(ease(p))
          ctx.globalAlpha = 1
          ctx.fillStyle = GLOW
          ctx.shadowColor = GLOW
          ctx.shadowBlur = 16
          ctx.beginPath()
          ctx.arc(head.x, head.y, 4, 0, Math.PI * 2)
          ctx.fill()
          ctx.shadowBlur = 0
        }
      }
      return p >= 1 ? clamp((since - 0.25 - k * 0.25 - 0.9) / 0.4) * fade : 0 // how "arrived" the file is, 0 to 1
    })

    // the hub: the KnowledgeOS mark
    ctx.save()
    ctx.globalAlpha = 1
    ctx.shadowColor = MINT
    ctx.shadowBlur = 24
    ctx.fillStyle = '#0f2b27'
    ctx.beginPath()
    ctx.roundRect(hub.x - 22, hub.y - 22, 44, 44, 12)
    ctx.fill()
    ctx.shadowBlur = 0
    ctx.fillStyle = GLOW
    ctx.fillRect(hub.x - 11, hub.y - 9, 22, 4)
    ctx.fillStyle = MINT
    ctx.fillRect(hub.x - 11, hub.y - 2, 15, 4)
    ctx.fillStyle = '#ffffff'
    ctx.fillRect(hub.x - 11, hub.y + 5, 19, 4)
    ctx.restore()

    // the files
    let hover = -1
    if (mouse) {
      let best = 26
      pos.forEach((p, i) => {
        const d = Math.hypot(p.x - mouse.x, p.y - mouse.y)
        if (d < best) {
          best = d
          hover = i
        }
      })
    }
    run.hover = hover
    NODES.forEach((n, i) => {
      const k = cites.findIndex((c) => c.node === i)
      const lit = k >= 0 ? arrive[k] : 0
      const hot = hover === i
      const s = 1 + lit * 0.22 + (hot ? 0.18 : 0)
      const { x, y } = pos[i]
      const wd = 34 * s
      const ht = 40 * s
      ctx.save()
      ctx.translate(x, y)
      if (lit > 0 || hot) {
        ctx.shadowColor = GLOW
        ctx.shadowBlur = 22 * Math.max(lit, hot ? 0.8 : 0)
      }
      ctx.globalAlpha = lit > 0 || hot ? 1 : 0.5
      ctx.fillStyle = surface
      ctx.strokeStyle = lit > 0 || hot ? GLOW : ink
      ctx.lineWidth = lit > 0 || hot ? 2 : 1
      ctx.beginPath()
      ctx.roundRect(-wd / 2, -ht / 2, wd, ht, 7)
      ctx.fill()
      ctx.stroke()
      ctx.shadowBlur = 0
      ctx.globalAlpha = lit > 0 || hot ? 1 : 0.85
      ctx.fillStyle = n.kind === 'doc' ? DOC : CODE
      ctx.beginPath()
      ctx.roundRect(-wd / 2 + 4, ht / 2 - 15 * s, wd - 8, 11 * s, 3)
      ctx.fill()
      ctx.fillStyle = '#fff'
      ctx.font = `700 ${7.5 * s}px ui-sans-serif, system-ui, sans-serif`
      ctx.textAlign = 'center'
      ctx.textBaseline = 'middle'
      ctx.fillText(n.ext, 0, ht / 2 - 9.5 * s)
      ctx.globalAlpha = 0.5
      ctx.fillStyle = ink
      ctx.fillRect(-wd / 2 + 7, -ht / 2 + 9, (wd - 14) * 0.8, 2)
      ctx.fillRect(-wd / 2 + 7, -ht / 2 + 15, wd - 14, 2)
      ctx.fillRect(-wd / 2 + 7, -ht / 2 + 21, (wd - 14) * 0.6, 2)
      ctx.restore()

      if (lit > 0.6) {
        // the citation number
        ctx.globalAlpha = 1
        ctx.fillStyle = GLOW
        ctx.beginPath()
        ctx.arc(x + wd / 2 - 2, y - ht / 2 + 2, 9, 0, Math.PI * 2)
        ctx.fill()
        ctx.fillStyle = '#1a2321'
        ctx.font = '700 10px ui-sans-serif, system-ui, sans-serif'
        ctx.textAlign = 'center'
        ctx.textBaseline = 'middle'
        ctx.fillText(String(k + 1), x + wd / 2 - 2, y - ht / 2 + 2.5)
        // and, on a map wide enough, where in the file the answer is
        if (w >= 480) card(x, y, ht, cites[k].where.split(' · '), true, clamp((lit - 0.6) / 0.4), ink, surface)
      } else if (hot && !(w < 480)) {
        card(x, y, ht, [n.label], false, 1, ink, surface)
      }
    })
    ctx.globalAlpha = 1

    if (!reduced) raf = requestAnimationFrame(frame)
  }

  resize()
  const observer = new ResizeObserver(() => {
    resize()
    if (reduced) frame(live.current.start)
  })
  observer.observe(canvas)
  if (reduced) frame(live.current.start)
  else raf = requestAnimationFrame(frame)
  return () => {
    cancelAnimationFrame(raf)
    observer.disconnect()
  }
}

function KnowledgeMap() {
  const reduced = useReducedMotion()
  const stageRef = useRef(null)
  const canvasRef = useRef(null)
  const probeRef = useRef(null)
  const live = useRef({ start: 0, custom: null, mouse: null, pos: [], hover: -1 })
  const inView = useInView(stageRef)

  // draw the map while it is on screen
  useEffect(() => {
    if (!inView) return undefined
    live.current.start = performance.now()
    return startMap(canvasRef.current, probeRef, live, reduced)
  }, [inView, reduced])

  const track = (event) => {
    const rect = canvasRef.current.getBoundingClientRect()
    live.current.mouse = { x: event.clientX - rect.left, y: event.clientY - rect.top }
    canvasRef.current.style.cursor = live.current.hover >= 0 ? 'pointer' : 'default'
  }
  // a click on a file: light runs from the hub to it and its two nearest neighbours
  const click = (event) => {
    const rect = canvasRef.current.getBoundingClientRect()
    const mx = event.clientX - rect.left
    const my = event.clientY - rect.top
    const { pos } = live.current
    let best = -1
    let bestD = 30
    pos.forEach((p, i) => {
      const d = Math.hypot(p.x - mx, p.y - my)
      if (d < bestD) {
        bestD = d
        best = i
      }
    })
    if (best < 0) return
    const near = pos
      .map((p, i) => ({ i, d: Math.hypot(p.x - pos[best].x, p.y - pos[best].y) }))
      .filter((o) => o.i !== best)
      .sort((a, b) => a.d - b.d)
      .slice(0, 2)
    live.current.custom = {
      t0: performance.now(),
      cites: [best, ...near.map((o) => o.i)].map((i) => ({ node: i, where: `${NODES[i].label} · cited` })),
    }
  }

  return (
    <div ref={stageRef} className="relative w-[330px] sm:w-[540px]">
      <span ref={probeRef} aria-hidden="true" className="pointer-events-none absolute size-0 bg-surface text-ink" />
      <div aria-hidden="true" className="absolute -inset-8 -z-10 rounded-full bg-[radial-gradient(closest-side,rgb(127_216_200/0.26),transparent)]" />
      <canvas
        ref={canvasRef}
        role="img"
        aria-label="A map of documents and code files. Light runs from KnowledgeOS to the exact files that answer a question, and each is marked with a numbered citation."
        onPointerMove={track}
        onPointerLeave={() => {
          live.current.mouse = null
        }}
        onClick={click}
        className="h-[380px] w-full sm:h-[480px]"
      />
    </div>
  )
}

export default function Hero() {
  const sectionRef = useRef(null)
  const { isLoaded, isSignedIn } = useAuth()

  return (
    <section ref={sectionRef} className="relative isolate flex min-h-[100svh] flex-col overflow-hidden lg:flex-row lg:items-center">
      {/* the map sits to the right of the text; on a phone it gets its own box under it */}
      <div className="relative z-0 flex w-full justify-center px-4 pb-16 max-lg:order-last lg:absolute lg:inset-y-0 lg:right-0 lg:w-[50%] lg:items-center lg:justify-center lg:px-0 lg:pb-0">
        <KnowledgeMap />
      </div>

      <div className="pointer-events-none relative z-10 mx-auto w-full max-w-[1400px] px-5 pb-6 pt-32 sm:px-10 lg:px-16 lg:pb-24 lg:pt-28">
        <div className="pointer-events-auto max-w-[54rem] max-lg:mx-auto max-lg:text-center">
          <p className="hero-in inline-flex items-center gap-2 rounded-full border border-stone-200 bg-surface/80 px-3 py-1 text-[11px] font-semibold uppercase tracking-[0.1em] sm:text-xs sm:tracking-[0.14em] text-accent-ink backdrop-blur">
            <span className="size-1.5 rounded-full bg-highlight" aria-hidden="true" />
            Local-first RAG · documents and code
          </p>
          <h1 className="hero-in mt-6 font-display text-5xl font-semibold leading-[1.04] tracking-tight text-ink sm:text-6xl xl:text-[3.8rem]" style={{ animationDelay: '80ms' }}>
            Ask your docs and code.
            <span className="block text-accent-ink">Get answers you can check.</span>
          </h1>
          <p className="hero-in mt-6 max-w-xl text-lg leading-relaxed text-stone-600 max-lg:mx-auto" style={{ animationDelay: '160ms' }}>
            Upload documents or source code. KnowledgeOS answers in plain language and points every claim to the exact passage or
            lines it came from.
          </p>
          <div className="hero-in mt-9 flex flex-wrap items-center gap-3 max-lg:justify-center" style={{ animationDelay: '240ms' }}>
            <Link
              to={isLoaded && isSignedIn ? '/chat' : '/sign-up'}
              className="inline-flex h-12 items-center gap-2 rounded-full bg-ink px-6 text-sm font-semibold text-paper transition-transform focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-700 motion-safe:hover:-translate-y-0.5"
            >
              {isLoaded && isSignedIn ? 'Open app' : 'Get started'} <span aria-hidden="true">→</span>
            </Link>
            <a
              href="#demo"
              className="inline-flex h-12 items-center gap-2 rounded-full bg-surface/80 px-6 text-sm font-semibold text-ink ring-1 ring-ink/15 backdrop-blur transition-colors hover:bg-stone-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-700"
            >
              <svg viewBox="0 0 24 24" className="size-4 text-accent-ink" fill="currentColor" aria-hidden="true">
                <path d="M8 5.5v13a1 1 0 001.5.86l10.5-6.5a1 1 0 000-1.72L9.5 4.64A1 1 0 008 5.5z" />
              </svg>
              Watch the demo
            </a>
          </div>
          <p className="hero-in mt-8 text-sm text-stone-600" style={{ animationDelay: '320ms' }}>
            <span className="font-semibold text-ink">93% correct</span> on our 45-question test ·{' '}
            <span className="font-semibold text-ink">runs on your own computer</span>
          </p>
        </div>
      </div>

      {/* a small scroll hint at the bottom */}
      <div aria-hidden="true" className="pointer-events-none absolute bottom-7 left-1/2 z-10 hidden -translate-x-1/2 flex-col items-center gap-2 text-xs font-semibold uppercase tracking-[0.18em] text-stone-600 lg:flex">
        <span className="grid h-9 w-6 place-items-start justify-center rounded-full border-2 border-stone-300 pt-1.5">
          <span className="cta-bob block h-2 w-1 rounded-full bg-stone-500" />
        </span>
        Scroll
      </div>
    </section>
  )
}
