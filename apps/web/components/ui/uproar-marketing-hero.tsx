'use client'

/**
 * Uproar Marketing Hero
 *
 * A one-screen poster hero for a marketing studio: a condensed black headline whose second line sits in an accent box,
 * letters that pop illustrated stickers on hover or tap, supporting copy, two actions and a stats row. An optional
 * logo ident assembles a shout-burst mark, wipes in the wordmark and flies it into the navbar on mount.
 *
 * Dependencies: react, motion, lucide-react.
 * Theming: reads shadcn tokens (--color-background, --color-foreground, --color-muted-foreground, --color-border,
 * --color-ring); the accent red is a prop. Sticker art can use the `uproar-fill-accent` / `uproar-stroke-accent` classes.
 *
 * Usage:
 *   <UproarMarketingHero brand={{ name: 'Uproar' }} headline={[['Make', 'brands'], ['Impossible', 'to ignore.']]} />
 */

import { useCallback, useEffect, useId, useLayoutEffect, useMemo, useRef, useState } from 'react'
import type { CSSProperties, HTMLAttributes, PointerEvent as ReactPointerEvent, ReactNode, RefObject } from 'react'
import { AnimatePresence, animate, motion, useReducedMotion } from 'motion/react'
import type { AnimationSequence } from 'motion/react'
import { ArrowUpRightIcon, MenuIcon, XIcon } from 'lucide-react'

/* ------------------------------------------------------------------------------------------------------------------ */
/* Types                                                                                                              */
/* ------------------------------------------------------------------------------------------------------------------ */

/** A link shown in the navbar or as an action. */
export interface UproarLink {
  /** Visible text. */
  label: string
  /** Destination URL. Defaults to `#`. */
  href?: string
  /** Optional click handler, called before navigation. */
  onClick?: () => void
}

/** One figure in the stats row. */
export interface UproarStat {
  /** The big figure, e.g. `150+`. */
  value: string
  /** First line of the caption under the figure. */
  label: string
  /** Optional second caption line. */
  sublabel?: string
}

/** A sticker that pops from a headline letter. */
export interface UproarSticker {
  /** The illustration (inline SVG recommended, about 200×140). Rendered in a near-black `currentColor`. */
  art: ReactNode
  /** Short handwritten caption under the art. */
  caption: string
  /** `ink`: dark tag, `accent`: accent-coloured tag, `plain`: handwriting with an accent scribble under it. Default `ink`. */
  captionStyle?: 'ink' | 'accent' | 'plain'
}

/** One headline line, as the two halves it splits into when the headline stacks on tall or narrow screens. */
export type UproarHeadlineLine = [ string, string ]

/** Headline sizing, in ems of the headline font size. */
export interface UproarHeadlineFit {
  /** Width of the longest line in ems, used below 1024px. Default `8.9`. */
  fit?: number
  /** Width of the longest line in ems from 1024px up (leaves side room). Default `9.4`. */
  fitWide?: number
  /** Height of the two-row headline in ems. Default `2`. */
  rows?: number
  /** Width of the longest half in ems when stacked. Default `4.8`. */
  fitStacked?: number
  /** Height of the stacked headline in ems. Default `3.7`. */
  rowsStacked?: number
  /** Smallest font size in px. Default `28`. */
  min?: number
  /** Largest font size in px. Default `208`. */
  max?: number
}

export interface UproarMarketingHeroProps extends Omit< HTMLAttributes< HTMLDivElement >, 'children' > {
  /** Brand shown in the navbar (and in the intro wordmark). `href` defaults to `#`. */
  brand?: { name: string; href?: string }
  /** Custom navbar logo mark. Defaults to the built-in shout-burst mark in the accent colour. */
  logo?: ReactNode
  /** Links in the centre of the navbar (a menu on small screens). Default `[]`. */
  navLinks?: UproarLink[]
  /** Call to action at the right of the navbar. */
  navAction?: UproarLink
  /** Small monospace label above the headline. */
  eyebrow?: string
  /** The two headline lines; the second line sits in the accent box. */
  headline?: [ UproarHeadlineLine, UproarHeadlineLine ]
  /** Supporting paragraph under the headline. */
  description?: string
  /** Primary pill button. */
  primaryAction?: UproarLink
  /** Secondary underlined link. */
  secondaryAction?: UproarLink
  /** Up to three figures under the actions. Default `[]`. */
  stats?: UproarStat[]
  /** Stickers keyed by uppercase letter; each matching headline letter pops its sticker. Default `{}`. */
  stickers?: Record< string, UproarSticker >
  /** Accent colour for the headline box, stickers, button hover and marks. Default `#fb0000`. */
  accentColor?: string
  /** Text colour on the accent box at headline size. Default `#ffffff`. */
  accentForeground?: string
  /** Text colour for small text on the accent (button hover, accent tags); keep it dark for contrast. Default `#0a0a0a`. */
  accentInk?: string
  /** Height of the hero (any CSS length). Default `100dvh`; pass `100%` to fill a sized parent. */
  height?: string
  /** Headline font stack (a width-axis family such as Archivo makes the condensed cut). Default `'Archivo', var(--font-sans), sans-serif`. */
  displayFont?: string
  /** Body font stack. Default `'Archivo', var(--font-sans), sans-serif`. */
  bodyFont?: string
  /** Eyebrow font stack. Default `'JetBrains Mono', var(--font-mono), monospace`. */
  monoFont?: string
  /** Sticker caption font stack. Default `'Permanent Marker', 'Comic Sans MS', cursive`. */
  markerFont?: string
  /** Headline sizing overrides. */
  headlineFit?: UproarHeadlineFit
  /** Sticker tilt in degrees; neighbouring letters lean opposite ways. Default `6`. */
  stickerTilt?: number
  /** How far a sticker overlaps its letter, as a share of the letter height. Default `0.22`. */
  stickerOverlap?: number
  /** On touch, how long a tapped sticker stays up, in ms. Default `1500`. */
  stickerTapHold?: number
  /** Play the logo ident over the hero on mount. Default `false`. */
  showIntro?: boolean
  /** Speed multiplier of the ident: 1 is about 2.3s, 2 about 4.6s. Default `1.6`. */
  introPace?: number
  /** Called once the ident has finished. */
  onIntroComplete?: () => void
  /** Force reduced motion on (`true`) or off (`false`). Defaults to the user's `prefers-reduced-motion` setting. */
  reducedMotion?: boolean
}

/* ------------------------------------------------------------------------------------------------------------------ */
/* Helpers                                                                                                            */
/* ------------------------------------------------------------------------------------------------------------------ */

const SLOT = 'uproar-marketing-hero'
const S = `[data-slot="${ SLOT }"]`

const cn = (...classes: Array< string | false | null | undefined >) => classes.filter(Boolean).join(' ')

const useIsoLayoutEffect = typeof window === 'undefined' ? useEffect : useLayoutEffect

const EASE = [ 0.22, 1, 0.36, 1 ] as const
const EASE_OUT = [ 0.16, 1, 0.3, 1 ] as const

const DEFAULT_FIT: Required< UproarHeadlineFit > = {
  fit: 8.9,
  fitWide: 9.4,
  rows: 2,
  fitStacked: 4.8,
  rowsStacked: 3.7,
  min: 28,
  max: 208
}

const FOCUS =
  'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background'

/* ------------------------------------------------------------------------------------------------------------------ */
/* Scoped styles                                                                                                      */
/* ------------------------------------------------------------------------------------------------------------------ */

const BLOCK_CSS = `
${ S } {
  --uproar-stretch: 62%;
  --uproar-inset-x: 20px;
  container-type: inline-size;
  font-family: var(--uproar-font-body);
}
${ S } .uproar-inset { padding-left: var(--uproar-inset-x); padding-right: var(--uproar-inset-x); }
@media (min-width: 640px) { ${ S } { --uproar-inset-x: 32px; } }
@media (min-width: 1024px) { ${ S } { --uproar-inset-x: clamp(56px, 9cqi, 180px); } }

${ S } .uproar-display { font-family: var(--uproar-font-display); }
${ S } .uproar-mono { font-family: var(--uproar-font-mono); }
${ S } .uproar-marker { font-family: var(--uproar-font-marker); }
${ S } .uproar-condensed { font-stretch: var(--uproar-stretch); }
${ S } .uproar-semi-condensed { font-stretch: 75%; }
${ S } .uproar-fill-accent { fill: var(--uproar-accent); }
${ S } .uproar-stroke-accent { stroke: var(--uproar-accent); }

${ S } .uproar-columns {
  position: absolute; inset: 0; pointer-events: none;
  background-image:
    linear-gradient(to right, currentColor 1px, transparent 1px),
    linear-gradient(to left, currentColor 1px, transparent 1px);
  background-size: calc(100% / 5) 100%, 100% 100%;
  background-repeat: repeat-x, no-repeat;
  background-origin: content-box;
  background-clip: content-box;
}
${ S } .uproar-grain {
  position: absolute; inset: 0; pointer-events: none; opacity: 0.25; mix-blend-mode: multiply;
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='160' height='160'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.85' numOctaves='2' stitchTiles='stitch'/%3E%3CfeColorMatrix values='0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0.09 0'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)'/%3E%3C/svg%3E");
}

${ S } .uproar-stage { container-type: inline-size; }
${ S } .uproar-headline {
  font-family: var(--uproar-font-display);
  font-size: var(--uproar-size, min(calc((100cqi - 2 * var(--uproar-inset-x)) / 8.9), 13rem));
  font-weight: 900;
  font-stretch: var(--uproar-stretch);
  line-height: 0.84;
  letter-spacing: -0.03em;
  word-spacing: 0.08em;
  text-transform: uppercase;
  white-space: nowrap;
}
${ S } .uproar-stage[data-stacked="true"] .uproar-part { display: block; }
@media (max-width: 639px) {
  ${ S } .uproar-stage:not([data-stacked]) .uproar-headline { font-size: min(calc((100cqi - 2 * var(--uproar-inset-x)) / 4.8), 13rem); }
  ${ S } .uproar-stage:not([data-stacked]) .uproar-part { display: block; }
}
${ S } .uproar-line-mask { display: block; overflow: clip; padding-bottom: 0.06em; }
${ S } .uproar-slab { background-color: var(--uproar-accent); color: var(--uproar-on-accent); }
${ S } .uproar-hot { cursor: pointer; transition: color 200ms ease; }

${ S } .uproar-sticker-pop { width: clamp(9.5rem, 13cqi, 12.5rem); }
${ S } .uproar-sticker {
  color: #0a0a0a;
  filter: drop-shadow(3px 0 0 #fff) drop-shadow(-3px 0 0 #fff) drop-shadow(0 3px 0 #fff) drop-shadow(0 -3px 0 #fff)
    drop-shadow(3px 5px 0 rgb(10 10 10 / 0.16));
}

${ S } .uproar-bracket {
  position: absolute; top: 50%; color: var(--uproar-accent); opacity: 0;
  transition: opacity 180ms ease, transform 260ms cubic-bezier(0.22, 1, 0.36, 1);
}
${ S } .uproar-bracket-open { left: 0.55rem; transform: translate(-6px, -54%); }
${ S } .uproar-bracket-close { right: 0.55rem; transform: translate(6px, -54%); }
${ S } .uproar-nav-link:hover .uproar-bracket,
${ S } .uproar-nav-link:focus-visible .uproar-bracket { opacity: 1; transform: translate(0, -54%); }

${ S } .uproar-btn { transition: color 300ms ease; }
${ S } .uproar-btn-fill {
  position: absolute; right: 1.6rem; top: 50%; z-index: -1; width: 1rem; height: 1rem; border-radius: 999px;
  background-color: var(--uproar-accent);
  transform: translate(50%, -50%) scale(0);
  transition: transform 520ms cubic-bezier(0.22, 1, 0.36, 1);
}
${ S } .uproar-btn-label { display: inline-flex; overflow: hidden; line-height: 1.4; }
${ S } .uproar-btn-char {
  display: inline-block; text-shadow: 0 1.4em currentColor;
  transition: transform 420ms cubic-bezier(0.22, 1, 0.36, 1), color 300ms ease;
  transition-delay: calc(var(--i) * 18ms);
}
${ S } .uproar-btn-arrow { position: relative; width: 1.15em; height: 1.15em; overflow: hidden; }
${ S } .uproar-btn-arrow svg {
  position: absolute; inset: 0; width: 100%; height: 100%;
  transition: transform 380ms cubic-bezier(0.22, 1, 0.36, 1), color 300ms ease;
}
${ S } .uproar-btn-arrow svg:last-child { transform: translate(-110%, 110%); }
${ S } .uproar-btn:hover, ${ S } .uproar-btn:focus-visible { color: var(--uproar-accent-ink); }
${ S } .uproar-btn:hover .uproar-btn-fill, ${ S } .uproar-btn:focus-visible .uproar-btn-fill { transform: translate(50%, -50%) scale(36); }
${ S } .uproar-btn:hover .uproar-btn-char, ${ S } .uproar-btn:focus-visible .uproar-btn-char { transform: translateY(-1.4em); }
${ S } .uproar-btn:hover .uproar-btn-arrow svg:first-child,
${ S } .uproar-btn:focus-visible .uproar-btn-arrow svg:first-child { transform: translate(110%, -110%); }
${ S } .uproar-btn:hover .uproar-btn-arrow svg:last-child,
${ S } .uproar-btn:focus-visible .uproar-btn-arrow svg:last-child { transform: translate(0, 0); transition-delay: 90ms; }
${ S } .uproar-btn:active { transform: scale(0.98); }

${ S } .uproar-redraw::after {
  content: ''; position: absolute; left: 0; right: 0; bottom: 0.55em; height: 3px;
  background-color: var(--uproar-accent); transform-origin: right center;
}
${ S } .uproar-redraw:hover::after, ${ S } .uproar-redraw:focus-visible::after {
  animation: uproar-mh-redraw 620ms cubic-bezier(0.65, 0, 0.35, 1);
}
@keyframes uproar-mh-redraw {
  0% { transform: scaleX(1); transform-origin: right center; }
  50% { transform: scaleX(0); transform-origin: right center; }
  51% { transform-origin: left center; }
  100% { transform: scaleX(1); transform-origin: left center; }
}

${ S } .uproar-spin { animation: uproar-mh-spin 8s linear infinite; }
@keyframes uproar-mh-spin { to { transform: rotate(360deg); } }

${ S } .uproar-reveal[data-intro="on"] [data-intro-target] { visibility: hidden; }

${ S }[data-reduced-motion="true"] .uproar-btn-fill {
  transform: none; inset: 0; width: auto; height: auto; border-radius: 0; opacity: 0; transition: opacity 200ms ease;
}
${ S }[data-reduced-motion="true"] .uproar-btn:hover .uproar-btn-fill,
${ S }[data-reduced-motion="true"] .uproar-btn:focus-visible .uproar-btn-fill { transform: none; opacity: 1; }
${ S }[data-reduced-motion="true"] .uproar-btn:hover .uproar-btn-char,
${ S }[data-reduced-motion="true"] .uproar-btn:focus-visible .uproar-btn-char,
${ S }[data-reduced-motion="true"] .uproar-btn:hover .uproar-btn-arrow svg,
${ S }[data-reduced-motion="true"] .uproar-btn:focus-visible .uproar-btn-arrow svg { transform: none; }
${ S }[data-reduced-motion="true"] .uproar-btn-arrow svg:last-child { display: none; }
${ S }[data-reduced-motion="true"] .uproar-bracket { transform: translate(0, -54%); }
${ S }[data-reduced-motion="true"] .uproar-redraw:hover::after,
${ S }[data-reduced-motion="true"] .uproar-redraw:focus-visible::after,
${ S }[data-reduced-motion="true"] .uproar-spin { animation: none; }
${ S }[data-reduced-motion="true"] .uproar-intro { display: none; }
@media (prefers-reduced-motion: reduce) {
  ${ S }:not([data-reduced-motion="false"]) .uproar-intro { display: none; }
}
`

/* ------------------------------------------------------------------------------------------------------------------ */
/* Marks                                                                                                              */
/* ------------------------------------------------------------------------------------------------------------------ */

const burstPoints = (count: number, cx: number, cy: number, outer: number, inner: number) =>
  Array.from({ length: count }, (_, index) => {
    const angle = (index / count) * Math.PI * 2 - Math.PI / 2
    const radius = index % 2 === 0 ? outer : inner

    return { x: cx + Math.cos(angle) * radius, y: cy + Math.sin(angle) * radius, angle }
  })

const toPoints = (points: Array< { x: number; y: number } >) =>
  points.map(({ x, y }) => `${ x.toFixed(2) },${ y.toFixed(2) }`).join(' ')

const MARK_CENTER = { x: 17, y: 14 }
const MARK_BURST = burstPoints(28, MARK_CENTER.x, MARK_CENTER.y, 14, 11.2)
export const UPROAR_SPIN_BURST = toPoints(burstPoints(28, 16, 16, 16, 12.8))

/** The default logo: a 14-spike shout bubble with a tail and an exclamation mark. */
export const UproarBurstMark = ({ className }: { className?: string }) => (
  <svg viewBox='0 0 34 32' aria-hidden='true' focusable='false' className={className}>
    <polygon points={toPoints(MARK_BURST)} fill='currentColor' />
    <path d='M9 18 2 31l13-8Z' fill='currentColor' />
    <path d='M15 6.5h4l-.7 9.5h-2.6Z' fill='#fff' />
    <circle cx='17' cy='19.6' r='2.1' fill='#fff' />
  </svg>
)

const ScribbleUnderline = ({ className }: { className?: string }) => (
  <svg
    viewBox='0 0 120 14'
    fill='none'
    stroke='currentColor'
    strokeWidth={4}
    strokeLinecap='round'
    preserveAspectRatio='none'
    aria-hidden='true'
    className={className}
  >
    <path d='M3 9c20-6 46-7 70-5s32 3 44-1' />
  </svg>
)

/* ------------------------------------------------------------------------------------------------------------------ */
/* Headline fit                                                                                                       */
/* ------------------------------------------------------------------------------------------------------------------ */

/** Sizes the headline to the room the rest of the panel leaves, choosing two rows or stacked halves (whichever is bigger). */
const fitHeadline = (stage: HTMLElement, fit: Required< UproarHeadlineFit >) => {
  const panel = stage.parentElement
  const wrapper = stage.firstElementChild as HTMLElement | null

  if (!panel || !wrapper) return

  const style = getComputedStyle(panel)
  const inner = panel.clientHeight - parseFloat(style.paddingTop) - parseFloat(style.paddingBottom)

  const others = Array.from(panel.children)
    .filter(child => child !== stage && getComputedStyle(child).position !== 'absolute')
    .reduce((sum, child) => sum + (child as HTMLElement).offsetHeight, 0)

  const height = inner - others - (stage.offsetHeight - wrapper.offsetHeight)
  const insetEl = panel.querySelector('.uproar-inset') ?? panel
  const inset = parseFloat(getComputedStyle(insetEl).paddingLeft) || 0
  const width = wrapper.clientWidth - 2 * inset
  const wide = panel.clientWidth >= 1024
  const flat = Math.min(width / (wide ? fit.fitWide : fit.fit), height / fit.rows)
  const stacked = Math.min(width / fit.fitStacked, height / fit.rowsStacked)
  const size = Math.min(Math.max(Math.max(flat, stacked), fit.min), fit.max)

  stage.style.setProperty('--uproar-size', `${ size.toFixed(2) }px`)
  stage.dataset.stacked = String(stacked > flat)
}

/* ------------------------------------------------------------------------------------------------------------------ */
/* Roll button                                                                                                        */
/* ------------------------------------------------------------------------------------------------------------------ */

const RollButton = ({ action, className }: { action: UproarLink; className?: string }) => (
  <a
    href={action.href ?? '#'}
    onClick={action.onClick}
    data-slot='uproar-primary-action'
    className={cn(
      'uproar-btn relative isolate flex items-center gap-2 overflow-hidden rounded-full bg-foreground font-medium text-background',
      FOCUS,
      className
    )}
  >
    <span aria-hidden='true' className='uproar-btn-fill' />
    <span className='sr-only'>{action.label}</span>
    <span aria-hidden='true' className='uproar-btn-label'>
      {Array.from(action.label).map((char, index) => (
        <span key={index} style={{ '--i': index } as CSSProperties} className='uproar-btn-char'>
          {char === ' ' ? '\u00a0' : char}
        </span>
      ))}
    </span>
    <span aria-hidden='true' className='uproar-btn-arrow'>
      <ArrowUpRightIcon strokeWidth={2.2} />
      <ArrowUpRightIcon strokeWidth={2.2} />
    </span>
  </a>
)

/* ------------------------------------------------------------------------------------------------------------------ */
/* Navbar                                                                                                             */
/* ------------------------------------------------------------------------------------------------------------------ */

interface NavbarProps {
  brand?: { name: string; href?: string }
  logo?: ReactNode
  links: UproarLink[]
  action?: UproarLink
  reduce: boolean
}

const Navbar = ({ brand, logo, links, action, reduce }: NavbarProps) => {
  const [ menuOpen, setMenuOpen ] = useState(false)
  const toggleRef = useRef< HTMLButtonElement >(null)
  const navRef = useRef< HTMLElement >(null)
  const menuId = useId()

  useEffect(() => {
    if (!menuOpen) return

    const handleKey = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return
      setMenuOpen(false)
      toggleRef.current?.focus()
    }

    const handleResize = () => {
      if ((navRef.current?.clientWidth ?? 0) >= 1024) setMenuOpen(false)
    }

    document.addEventListener('keydown', handleKey)
    window.addEventListener('resize', handleResize)

    return () => {
      document.removeEventListener('keydown', handleKey)
      window.removeEventListener('resize', handleResize)
    }
  }, [ menuOpen ])

  const hasMenu = links.length > 0 || Boolean(action)

  return (
    <header className='relative z-40 shrink-0 border-b border-border bg-background'>
      <nav
        ref={navRef}
        aria-label='Main'
        className='uproar-inset grid h-16 grid-cols-[1fr_auto] items-center lg:h-[4.75rem] lg:grid-cols-[1fr_auto_1fr]'
      >
        <a
          href={brand?.href ?? '#'}
          data-intro-target=''
          aria-label={brand?.name ? `${ brand.name } home` : 'Home'}
          className={cn('flex min-h-11 items-center gap-2 justify-self-start rounded-sm text-foreground', FOCUS)}
        >
          <span data-intro-mark='' className='block size-8 text-[var(--uproar-accent)] lg:size-9'>
            {logo ?? <UproarBurstMark className='size-full' />}
          </span>
          {brand?.name && (
            <span
              data-intro-word=''
              className='uproar-display uproar-semi-condensed text-[22px] leading-none font-black tracking-[-0.03em] uppercase lg:text-[25px]'
            >
              {brand.name}
              <sup className='ml-0.5 text-[10px] font-semibold'>®</sup>
            </span>
          )}
        </a>

        {links.length > 0 ? (
          <ul className='hidden items-center gap-2 lg:flex'>
            {links.map(link => (
              <li key={link.label}>
                <a
                  href={link.href ?? '#'}
                  onClick={link.onClick}
                  className={cn(
                    'uproar-nav-link relative flex h-11 items-center rounded-sm px-5 text-[16px] text-foreground',
                    FOCUS
                  )}
                >
                  <span aria-hidden='true' className='uproar-bracket uproar-bracket-open'>
                    (
                  </span>
                  {link.label}
                  <span aria-hidden='true' className='uproar-bracket uproar-bracket-close'>
                    )
                  </span>
                </a>
              </li>
            ))}
          </ul>
        ) : (
          <span className='hidden lg:block' />
        )}

        <div className='flex items-center gap-1.5 justify-self-end'>
          {action && <RollButton action={action} className='hidden h-12 px-6 text-[16px] sm:flex' />}
          {hasMenu && (
            <button
              ref={toggleRef}
              type='button'
              data-slot='uproar-menu-toggle'
              aria-label={menuOpen ? 'Close menu' : 'Open menu'}
              aria-expanded={menuOpen}
              aria-controls={menuId}
              onClick={() => setMenuOpen(open => !open)}
              className={cn(
                '-mr-2 flex size-11 items-center justify-center rounded-full text-foreground transition-colors hover:bg-muted active:bg-muted lg:hidden',
                FOCUS
              )}
            >
              {menuOpen ? <XIcon aria-hidden='true' className='size-5' /> : <MenuIcon aria-hidden='true' className='size-5' />}
            </button>
          )}
        </div>
      </nav>

      <AnimatePresence>
        {menuOpen && (
          <motion.div
            id={menuId}
            initial={{ opacity: 0, y: reduce ? 0 : -6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: reduce ? 0 : -6 }}
            transition={{ duration: 0.2, ease: EASE }}
            className='absolute inset-x-0 top-full border-b border-border bg-background px-5 pt-2 pb-5 lg:hidden'
          >
            <ul className='flex flex-col'>
              {links.map(link => (
                <li key={link.label} className='border-b border-border'>
                  <a
                    href={link.href ?? '#'}
                    onClick={() => {
                      link.onClick?.()
                      setMenuOpen(false)
                    }}
                    className={cn(
                      'uproar-display uproar-semi-condensed flex min-h-14 items-center rounded-sm text-[28px] font-extrabold text-foreground uppercase',
                      FOCUS
                    )}
                  >
                    {link.label}
                  </a>
                </li>
              ))}
            </ul>
            {action && (
              <a
                href={action.href ?? '#'}
                onClick={action.onClick}
                className={cn(
                  'mt-4 flex h-12 items-center justify-center gap-2 rounded-full bg-foreground text-[16px] font-medium text-background transition-opacity hover:opacity-90',
                  FOCUS
                )}
              >
                {action.label}
                <ArrowUpRightIcon aria-hidden='true' className='size-4.5' strokeWidth={2.2} />
              </a>
            )}
          </motion.div>
        )}
      </AnimatePresence>
    </header>
  )
}

/* ------------------------------------------------------------------------------------------------------------------ */
/* Headline + stickers                                                                                                */
/* ------------------------------------------------------------------------------------------------------------------ */

interface Hotspot {
  id: string
  sticker: UproarSticker
  side: 'top' | 'bottom'
  tilt: number
}

interface Anchor extends Hotspot {
  x: number
  top: number
  bottom: number
}

interface HalfProps {
  text: string
  line: number
  part: number
  active: string | null
  stickers: Record< string, UproarSticker >
  tilt: number
  onOpen: (event: ReactPointerEvent< HTMLSpanElement >, hotspot: Hotspot) => void
  onClose: (event: ReactPointerEvent< HTMLSpanElement >, id: string) => void
}

const Half = ({ text, line, part, active, stickers, tilt, onOpen, onClose }: HalfProps) => (
  <span className='uproar-part'>
    {Array.from(text).map((char, index) => {
      const sticker = stickers[char.toUpperCase()]

      if (!sticker) return char

      const id = `${ line }-${ part }-${ index }`
      const hotspot: Hotspot = { id, sticker, side: line === 0 ? 'top' : 'bottom', tilt: (index + part) % 2 ? tilt : -tilt }

      return (
        <span
          key={id}
          data-sticker={id}
          onPointerEnter={event => onOpen(event, hotspot)}
          onPointerLeave={event => onClose(event, id)}
          onPointerUp={event => onOpen(event, hotspot)}
          className='uproar-hot'
          style={
            active === id ? { color: line === 0 ? 'var(--uproar-accent)' : 'var(--uproar-accent-ink)' } : undefined
          }
        >
          {char}
        </span>
      )
    })}
  </span>
)

const CAPTION_STYLES = {
  ink: 'bg-[#0a0a0a] text-white -rotate-2 px-2.5 py-1',
  accent: 'bg-[var(--uproar-accent)] text-[var(--uproar-accent-ink)] rotate-2 px-2.5 py-1',
  plain: 'text-[#0a0a0a]'
}

interface StickerPopProps {
  anchor: Anchor
  leaving: boolean
  reduce: boolean
  overlap: number
  onGone: () => void
  wrapperRef: RefObject< HTMLDivElement | null >
}

const StickerPop = ({ anchor, leaving, reduce, overlap, onGone, wrapperRef }: StickerPopProps) => {
  const popRef = useRef< HTMLDivElement >(null)
  const { sticker, side, tilt } = anchor
  const style = sticker.captionStyle ?? 'ink'

  useIsoLayoutEffect(() => {
    const pop = popRef.current
    const wrapper = wrapperRef.current

    if (!pop || !wrapper) return

    const tuck = (anchor.bottom - anchor.top) * overlap
    const left = Math.min(Math.max(anchor.x - pop.offsetWidth / 2, 8), wrapper.offsetWidth - pop.offsetWidth - 8)
    const above = anchor.top + tuck - pop.offsetHeight
    const below = anchor.bottom - tuck

    // Flip to the other side when the preferred side would leave the hero
    const frame = wrapper.closest(S)?.getBoundingClientRect()
    const box = wrapper.getBoundingClientRect()
    const frameTop = frame ? frame.top : 0
    const frameBottom = frame ? frame.bottom : window.innerHeight
    const fitsAbove = box.top + above >= frameTop + 8
    const fitsBelow = box.top + below + pop.offsetHeight <= frameBottom - 8
    const top = side === 'top' ? (fitsAbove || !fitsBelow ? above : below) : fitsBelow || !fitsAbove ? below : above

    pop.style.left = `${ left }px`
    pop.style.top = `${ top }px`
  }, [ anchor, side, wrapperRef, overlap ])

  return (
    <div ref={popRef} aria-hidden='true' className='uproar-sticker-pop pointer-events-none absolute top-0 left-0 z-30'>
      <motion.div
        initial={{ opacity: 0, scale: reduce ? 1 : 0.92, y: reduce ? 0 : 8 }}
        animate={
          leaving
            ? { opacity: 0, scale: reduce ? 1 : 0.96, y: 0, transition: { duration: 0.16, ease: 'easeIn' } }
            : { opacity: 1, scale: 1, y: 0, transition: { duration: 0.22, ease: 'easeOut' } }
        }
        onAnimationComplete={() => leaving && onGone()}
        style={{ rotate: tilt }}
        className={cn('uproar-sticker flex flex-col items-center', side === 'top' ? 'origin-bottom' : 'origin-top')}
      >
        <div className='w-full [&>svg]:h-auto [&>svg]:w-full'>{sticker.art}</div>
        <span className='relative -mt-1 flex flex-col items-center'>
          <span className={cn('uproar-marker text-center text-[14px] leading-tight uppercase sm:text-[16px]', CAPTION_STYLES[style])}>
            {sticker.caption}
          </span>
          {style === 'plain' && <ScribbleUnderline className='-mt-0.5 h-2.5 w-4/5 text-[var(--uproar-accent)]' />}
        </span>
      </motion.div>
    </div>
  )
}

interface HeadlineProps {
  headingId: string
  lines: [ UproarHeadlineLine, UproarHeadlineLine ]
  stickers: Record< string, UproarSticker >
  fit: Required< UproarHeadlineFit >
  tilt: number
  overlap: number
  tapHold: number
  reduce: boolean
}

const Headline = ({ headingId, lines, stickers, fit, tilt, overlap, tapHold, reduce }: HeadlineProps) => {
  const [ anchor, setAnchor ] = useState< Anchor | null >(null)
  const [ shown, setShown ] = useState< Anchor | null >(null)
  const wrapperRef = useRef< HTMLDivElement >(null)
  const tapTimer = useRef(0)
  const active = anchor?.id ?? null

  // Safety nets while a sticker is up: a press elsewhere, Escape, resize or blur clears it
  useEffect(() => {
    if (!active) return

    const clear = () => setAnchor(null)
    const handlePress = (event: PointerEvent) => {
      if (!(event.target as Element | null)?.closest?.('[data-sticker]')) clear()
    }
    const handleKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') clear()
    }

    document.addEventListener('pointerdown', handlePress)
    document.addEventListener('keydown', handleKey)
    window.addEventListener('resize', clear)
    window.addEventListener('blur', clear)

    return () => {
      document.removeEventListener('pointerdown', handlePress)
      document.removeEventListener('keydown', handleKey)
      window.removeEventListener('resize', clear)
      window.removeEventListener('blur', clear)
    }
  }, [ active ])

  useEffect(() => () => window.clearTimeout(tapTimer.current), [])

  // Keep the headline fitted to the panel on resize and once web fonts load
  useIsoLayoutEffect(() => {
    const stage = wrapperRef.current?.parentElement
    const panel = stage?.parentElement

    if (!stage || !panel) return

    let cancelled = false
    const run = () => {
      if (!cancelled) fitHeadline(stage, fit)
    }
    const observer = new ResizeObserver(run)

    run()
    observer.observe(panel)
    document.fonts?.ready.then(run)

    return () => {
      cancelled = true
      observer.disconnect()
    }
  }, [ fit ])

  const handleOpen = (event: ReactPointerEvent< HTMLSpanElement >, hotspot: Hotspot) => {
    const isHover = event.type === 'pointerenter'

    if ((event.pointerType === 'mouse') !== isHover) return

    const wrapper = wrapperRef.current

    if (!wrapper) return

    window.clearTimeout(tapTimer.current)

    if (!isHover && active === hotspot.id) {
      setAnchor(null)

      return
    }

    if (!isHover) tapTimer.current = window.setTimeout(() => setAnchor(null), tapHold)

    const box = wrapper.getBoundingClientRect()
    const rect = event.currentTarget.getBoundingClientRect()
    const size = parseFloat(getComputedStyle(event.currentTarget).fontSize)
    const middle = rect.top + rect.height / 2 - box.top
    const next: Anchor = {
      ...hotspot,
      x: rect.left + rect.width / 2 - box.left,
      top: middle - size * 0.36,
      bottom: middle + size * 0.36
    }

    setAnchor(next)
    setShown(next)
  }

  const handleClose = (event: ReactPointerEvent< HTMLSpanElement >, id: string) => {
    if (event.pointerType === 'mouse') setAnchor(current => (current?.id === id ? null : current))
  }

  const handleLeaveAll = (event: ReactPointerEvent< HTMLDivElement >) => {
    if (event.pointerType === 'mouse' || event.type === 'pointercancel') setAnchor(null)
  }

  const half = { active, stickers, tilt, onOpen: handleOpen, onClose: handleClose }

  return (
    <div
      ref={wrapperRef}
      data-slot='uproar-headline'
      onPointerLeave={handleLeaveAll}
      onPointerCancel={handleLeaveAll}
      className='relative'
    >
      <h1 id={headingId} className='uproar-headline text-center text-foreground'>
        <span className='sr-only'>{lines.map(parts => parts.join(' ')).join(' ')}</span>
        <span aria-hidden='true' className='uproar-line-mask'>
          <Half text={lines[0][0]} line={0} part={0} {...half} /> <Half text={lines[0][1]} line={0} part={1} {...half} />
        </span>
        <span aria-hidden='true' className='uproar-slab mt-[0.04em] inline-block px-[0.17em] pt-[0.07em] align-top'>
          <span className='uproar-line-mask'>
            <Half text={lines[1][0]} line={1} part={0} {...half} /> <Half text={lines[1][1]} line={1} part={1} {...half} />
          </span>
        </span>
      </h1>

      {shown && (
        <StickerPop
          key={shown.id}
          anchor={shown}
          leaving={!anchor}
          reduce={reduce}
          overlap={overlap}
          onGone={() => setShown(null)}
          wrapperRef={wrapperRef}
        />
      )}
    </div>
  )
}

/* ------------------------------------------------------------------------------------------------------------------ */
/* Logo ident                                                                                                         */
/* ------------------------------------------------------------------------------------------------------------------ */

const FRAGMENTS = [
  ...[ 0, 7, 14, 21 ].map((start, index) => {
    const slice = Array.from({ length: 8 }, (_, step) => MARK_BURST[(start + step) % 28])
    const mid = slice[4].angle
    const travel = 8 + (index % 2) * 5

    return {
      points: toPoints([ MARK_CENTER, ...slice ]),
      x: Math.cos(mid) * travel,
      y: Math.sin(mid) * travel,
      rotate: index % 2 ? 24 : -18
    }
  }),
  { points: '9,18 2,31 15,23', x: -9, y: 10, rotate: -30 }
]

const WIPE_FROM_LEFT = 'inset(-30% 100% -30% 0%)'
const WIPE_FROM_RIGHT = 'inset(-30% 0% -30% 100%)'
const OPEN = 'inset(-30% -20% -30% -20%)'

const TIMING = { fly: 1.7, flight: 0.55, handoff: 1.85, fade: 0.4 }

/** Splits a brand name into up to three groups that wipe in from alternating sides. */
const splitGroups = (name: string) => {
  const chars = Array.from(name.toUpperCase())
  const count = Math.min(3, chars.length)
  const size = Math.ceil(chars.length / Math.max(count, 1))

  return Array.from({ length: count }, (_, index) => ({
    text: chars.slice(index * size, (index + 1) * size).join(''),
    from: index % 2 ? 12 : -12,
    clip: index % 2 ? WIPE_FROM_RIGHT : WIPE_FROM_LEFT
  })).filter(group => group.text.length > 0)
}

export interface UproarIntroProps {
  name: string
  pace?: number
  rootRef: RefObject< HTMLDivElement | null >
  onFinish: () => void
  className?: string
}

export const UproarIntro = ({ name, pace = 1.35, rootRef, onFinish, className }: UproarIntroProps) => {
  const backdropRef = useRef< HTMLDivElement >(null)
  const rowRef = useRef< HTMLDivElement >(null)
  const symbolRef = useRef< HTMLDivElement >(null)
  const pieceRefs = useRef< Array< SVGPolygonElement | null > >([])
  const markRef = useRef< HTMLDivElement >(null)
  const echoRef = useRef< SVGSVGElement >(null)
  const linesRef = useRef< HTMLDivElement >(null)
  const groupRefs = useRef< Array< HTMLSpanElement | null > >([])
  const streakRef = useRef< HTMLSpanElement >(null)
  const wordRef = useRef< HTMLSpanElement >(null)
  const groups = splitGroups(name)

  useEffect(() => {
    const backdrop = backdropRef.current
    const row = rowRef.current
    const symbol = symbolRef.current
    const mark = markRef.current
    const echo = echoRef.current
    const lines = linesRef.current
    const streak = streakRef.current
    const word = wordRef.current
    const root = rootRef.current
    const pieces = pieceRefs.current.filter((piece): piece is SVGPolygonElement => piece !== null)
    const groupEls = groupRefs.current.filter((group): group is HTMLSpanElement => group !== null)

    if (!backdrop || !row || !symbol || !mark || !echo || !lines || !streak || !word || !root) {
      onFinish()

      return
    }

    const flightTo = (element: HTMLElement, selector: string) => {
      const from = element.getBoundingClientRect()
      const to = root.querySelector(selector)?.getBoundingClientRect()

      if (!to || from.width === 0) return { x: 0, y: -from.top, scale: 0.3 }

      const scale = to.width / from.width

      return { x: to.left - from.left, y: to.top + to.height / 2 - (from.top + (from.height * scale) / 2), scale }
    }

    const symbolFlight = flightTo(symbol, '[data-intro-mark]')
    const wordFlight = flightTo(word, '[data-intro-word]')

    symbol.style.transformOrigin = '0 0'
    word.style.transformOrigin = '0 0'

    const p = (seconds: number) => seconds * pace

    const sequence: AnimationSequence = [
      ...pieces.map((piece, index): AnimationSequence[number] => [
        piece,
        {
          opacity: [ 0, 1 ],
          x: [ FRAGMENTS[index].x, 0 ],
          y: [ FRAGMENTS[index].y, 0 ],
          rotate: [ FRAGMENTS[index].rotate, 0 ],
          scale: [ 0.7, 1 ]
        },
        { duration: p(0.26), ease: EASE_OUT, at: p(0.15 + index * 0.06) }
      ]),
      [ mark, { opacity: [ 0, 1 ] }, { duration: p(0.01), at: p(0.71) } ],
      ...pieces.map((piece): AnimationSequence[number] => [ piece, { opacity: 0 }, { duration: p(0.01), at: p(0.72) } ]),
      [ mark, { scale: [ 0.96, 1.08, 1 ], rotate: [ 3, 0 ] }, { duration: p(0.16), ease: 'easeOut', at: p(0.72) } ],
      [ lines, { opacity: [ 0, 1, 0 ], scale: [ 0.6, 1.2 ] }, { duration: p(0.2), at: p(0.72) } ],
      [ echo, { opacity: [ 0.9, 0 ], scale: [ 1, 1.35 ] }, { duration: p(0.24), ease: EASE_OUT, at: p(0.72) } ],
      ...groupEls.map((group, index): AnimationSequence[number] => [
        group,
        { clipPath: [ groups[index].clip, OPEN ], x: [ groups[index].from, 0 ], opacity: [ 0, 1 ] },
        { duration: p(0.22), ease: EASE_OUT, at: p(0.85 + index * 0.09) }
      ]),
      [ row, { scaleX: [ 1.03, 1 ], y: [ 2, 0 ] }, { duration: p(0.2), ease: EASE_OUT, at: p(1.25) } ],
      [
        streak,
        { clipPath: [ 'inset(0 100% 0 0)', 'inset(0 0% 0 0%)', 'inset(0 0% 0 100%)' ], opacity: [ 1, 1, 0 ] },
        { duration: p(0.3), ease: 'easeInOut', times: [ 0, 0.45, 1 ], at: p(1.25) }
      ],
      [
        symbol,
        { x: [ 0, symbolFlight.x ], y: [ 0, symbolFlight.y ], scale: [ 1, symbolFlight.scale ] },
        { duration: p(TIMING.flight), ease: [ 0.65, 0, 0.35, 1 ], at: p(TIMING.fly) }
      ],
      [
        word,
        { x: [ 0, wordFlight.x ], y: [ 0, wordFlight.y ], scale: [ 1, wordFlight.scale ] },
        { duration: p(TIMING.flight), ease: [ 0.65, 0, 0.35, 1 ], at: p(TIMING.fly) }
      ],
      [ backdrop, { opacity: [ 1, 0 ] }, { duration: p(TIMING.fade), ease: 'easeOut', at: p(TIMING.handoff) } ]
    ]

    const controls = animate(sequence)
    const land = window.setTimeout(onFinish, (TIMING.fly + TIMING.flight) * pace * 1000 + 40)

    return () => {
      controls.stop()
      window.clearTimeout(land)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ onFinish, pace, rootRef ])

  return (
    <div aria-hidden='true' className={cn('uproar-intro pointer-events-none absolute inset-0 z-[100] grid place-items-center', className)}>
      <div ref={backdropRef} className='absolute inset-0 bg-background' />
      <div ref={rowRef} className='relative flex items-center gap-[0.32em] text-[clamp(3rem,7cqi,5.5rem)] text-foreground'>
        <div ref={symbolRef} className='relative size-[1.45em]'>
          <div ref={linesRef} className='absolute -inset-[45%] text-[var(--uproar-accent)] opacity-0'>
            <svg viewBox='0 0 100 100' fill='none' stroke='currentColor' strokeWidth={3.5} strokeLinecap='round' className='size-full'>
              <path d='M22 20 14 10M50 9V-2M78 20l8-10' />
            </svg>
          </div>
          <svg viewBox='0 0 34 32' className='absolute inset-0 size-full overflow-visible text-[var(--uproar-accent)]'>
            {FRAGMENTS.map((fragment, index) => (
              <polygon
                key={index}
                ref={node => {
                  pieceRefs.current[index] = node
                }}
                points={fragment.points}
                fill='currentColor'
                stroke='currentColor'
                strokeWidth={0.4}
                strokeLinejoin='round'
                className='origin-center opacity-0 [transform-box:fill-box]'
              />
            ))}
          </svg>
          <svg
            ref={echoRef}
            viewBox='0 0 34 32'
            className='absolute inset-0 size-full overflow-visible text-[var(--uproar-accent)] opacity-0'
          >
            <polygon points={toPoints(MARK_BURST)} fill='none' stroke='currentColor' strokeWidth={1.1} strokeLinejoin='round' />
          </svg>
          <div ref={markRef} className='absolute inset-0 opacity-0'>
            <UproarBurstMark className='size-full text-[var(--uproar-accent)]' />
          </div>
        </div>

        {groups.length > 0 && (
          <span
            ref={wordRef}
            className='uproar-display uproar-semi-condensed relative flex leading-none font-black tracking-[-0.03em] uppercase'
          >
            {groups.map((group, index) => (
              <span
                key={`${ group.text }-${ index }`}
                ref={node => {
                  groupRefs.current[index] = node
                }}
                style={{ clipPath: group.clip }}
                className='inline-block opacity-0'
              >
                {group.text}
                {index === groups.length - 1 && <sup className='ml-[0.08em] text-[0.4em] font-semibold'>®</sup>}
              </span>
            ))}
            <span
              ref={streakRef}
              style={{ clipPath: 'inset(0 100% 0 0)' }}
              className='absolute -bottom-[0.16em] left-0 h-[0.07em] w-full bg-[var(--uproar-accent)] opacity-0'
            />
          </span>
        )}
      </div>
    </div>
  )
}

/* ------------------------------------------------------------------------------------------------------------------ */
/* Hero                                                                                                               */
/* ------------------------------------------------------------------------------------------------------------------ */

export function UproarMarketingHero({
  brand,
  logo,
  navLinks = [],
  navAction,
  eyebrow,
  headline,
  description,
  primaryAction,
  secondaryAction,
  stats = [],
  stickers = {},
  accentColor = '#fb0000',
  accentForeground = '#ffffff',
  accentInk = '#0a0a0a',
  height = '100dvh',
  displayFont = "'Archivo', var(--font-sans), ui-sans-serif, system-ui, sans-serif",
  bodyFont = "'Archivo', var(--font-sans), ui-sans-serif, system-ui, sans-serif",
  monoFont = "'JetBrains Mono', var(--font-mono), ui-monospace, SFMono-Regular, monospace",
  markerFont = "'Permanent Marker', 'Comic Sans MS', cursive",
  headlineFit,
  stickerTilt = 6,
  stickerOverlap = 0.22,
  stickerTapHold = 1500,
  showIntro = false,
  introPace = 1.6,
  onIntroComplete,
  reducedMotion,
  className,
  style,
  ...rest
}: UproarMarketingHeroProps) {
  const rootRef = useRef< HTMLDivElement >(null)
  const systemReduce = useReducedMotion()
  const reduce = reducedMotion ?? Boolean(systemReduce)
  const [ introDone, setIntroDone ] = useState(!showIntro)

  const headingId = useId()
  const fitKey = JSON.stringify(headlineFit ?? {})
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const fit = useMemo< Required< UproarHeadlineFit > >(() => ({ ...DEFAULT_FIT, ...headlineFit }), [ fitKey ])

  useEffect(() => {
    if (showIntro && reduce) setIntroDone(true)
  }, [ showIntro, reduce ])

  const handleIntroFinish = useCallback(() => {
    setIntroDone(true)
    onIntroComplete?.()
  }, [ onIntroComplete ])

  const rootStyle = {
    '--uproar-accent': accentColor,
    '--uproar-on-accent': accentForeground,
    '--uproar-accent-ink': accentInk,
    '--uproar-font-display': displayFont,
    '--uproar-font-body': bodyFont,
    '--uproar-font-mono': monoFont,
    '--uproar-font-marker': markerFont,
    height,
    ...style
  } as CSSProperties

  const hasActions = Boolean(primaryAction || secondaryAction)

  return (
    <div
      ref={rootRef}
      data-slot={SLOT}
      data-reduced-motion={reducedMotion === undefined ? (systemReduce ? 'true' : undefined) : String(reducedMotion)}
      className={cn('relative isolate flex w-full flex-col overflow-hidden bg-background text-foreground antialiased', className)}
      style={rootStyle}
      {...rest}
    >
      <style>{BLOCK_CSS}</style>

      <div className='uproar-reveal flex min-h-0 flex-1 flex-col' data-intro={introDone ? undefined : 'on'}>
        <Navbar brand={brand} logo={logo} links={navLinks} action={navAction} reduce={reduce} />

        <section
          aria-labelledby={headline ? headingId : undefined}
          aria-label={headline ? undefined : eyebrow || 'Hero'}
          className='relative flex min-h-0 flex-1 flex-col items-center justify-center py-6 text-center sm:py-8 lg:py-12'
        >
          <div aria-hidden='true' className='uproar-columns uproar-inset text-border' />
          <div aria-hidden='true' className='uproar-grain' />

          {eyebrow && (
            <p className='uproar-inset uproar-mono relative flex items-center gap-3 text-[12px] font-medium tracking-[0.24em] uppercase sm:text-[14px]'>
              <svg viewBox='0 0 32 32' aria-hidden='true' className='uproar-spin size-4 text-[var(--uproar-accent)] sm:size-[18px]'>
                <polygon points={UPROAR_SPIN_BURST} fill='currentColor' />
              </svg>
              {eyebrow}
            </p>
          )}

          {headline && (
            <div suppressHydrationWarning className='uproar-stage relative z-50 w-full py-4 sm:py-6 lg:py-8'>
              <Headline
                headingId={headingId}
                lines={headline}
                stickers={stickers}
                fit={fit}
                tilt={stickerTilt}
                overlap={stickerOverlap}
                tapHold={stickerTapHold}
                reduce={reduce}
              />
            </div>
          )}

          {(description || hasActions || stats.length > 0) && (
            <div className='uproar-inset relative flex w-full flex-col items-center'>
              {description && (
                <p className='max-w-[41rem] text-[16px] leading-normal text-balance text-foreground/80 sm:text-[19px] lg:text-[21px]'>
                  {description}
                </p>
              )}

              {hasActions && (
                <div className='mt-5 flex flex-wrap items-center justify-center gap-x-8 gap-y-3 sm:mt-7'>
                  {primaryAction && <RollButton action={primaryAction} className='h-12 px-7 text-[16px] sm:h-14 sm:text-[18px]' />}
                  {secondaryAction && (
                    <a
                      href={secondaryAction.href ?? '#'}
                      onClick={secondaryAction.onClick}
                      data-slot='uproar-secondary-action'
                      className={cn(
                        'uproar-redraw relative flex h-12 items-center rounded-sm text-[16px] font-medium text-foreground sm:h-14 sm:text-[19px]',
                        FOCUS
                      )}
                    >
                      {secondaryAction.label}
                    </a>
                  )}
                </div>
              )}

              {stats.length > 0 && (
                <div className='mt-6 w-full max-w-md sm:mt-9 md:w-3/5 md:max-w-none'>
                  <dl className='grid' style={{ gridTemplateColumns: `repeat(${ stats.length }, minmax(0, 1fr))` }}>
                    {stats.map(stat => (
                      <div key={`${ stat.value }-${ stat.label }`} className='flex min-w-0 flex-col-reverse items-center px-2'>
                        <dt className='mt-2 text-[10px] leading-[1.6] tracking-[0.1em] text-muted-foreground uppercase sm:text-[13px] sm:tracking-[0.16em]'>
                          {stat.label}
                          {stat.sublabel && (
                            <>
                              <br />
                              {stat.sublabel}
                            </>
                          )}
                        </dt>
                        <dd className='uproar-display uproar-condensed text-[30px] leading-none font-black tracking-[-0.01em] sm:text-[42px]'>
                          {stat.value}
                        </dd>
                      </div>
                    ))}
                  </dl>
                </div>
              )}
            </div>
          )}
        </section>
      </div>

      {!introDone && <UproarIntro name={brand?.name ?? ''} pace={introPace} rootRef={rootRef} onFinish={handleIntroFinish} />}
    </div>
  )
}

export default UproarMarketingHero
