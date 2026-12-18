import type { SVGProps } from 'react'

type IconProps = SVGProps<SVGSVGElement>

const base = (props: IconProps) => ({
  width: 16,
  height: 16,
  viewBox: '0 0 16 16',
  fill: 'none',
  stroke: 'currentColor',
  strokeWidth: 1.6,
  strokeLinecap: 'round' as const,
  strokeLinejoin: 'round' as const,
  'aria-hidden': true,
  ...props,
})

export const ArrowRight = (p: IconProps) => (
  <svg {...base(p)}>
    <path d="M3 8h10M9 4l4 4-4 4" />
  </svg>
)

export const ArrowUpRight = (p: IconProps) => (
  <svg {...base(p)}>
    <path d="M5 11l6-6M6 5h5v5" />
  </svg>
)

export const Check = (p: IconProps) => (
  <svg {...base(p)}>
    <path d="M3.5 8.5l3 3 6-7" />
  </svg>
)

export const Dash = (p: IconProps) => (
  <svg {...base(p)}>
    <path d="M4 8h8" />
  </svg>
)

export const Ring = (p: IconProps) => (
  <svg {...base(p)}>
    <circle cx="8" cy="8" r="5.5" />
  </svg>
)

export const Download = (p: IconProps) => (
  <svg {...base(p)}>
    <path d="M8 2.5v7.5M4.75 6.75L8 10l3.25-3.25M3 13h10" />
  </svg>
)

export const Spinner = (p: IconProps) => (
  <svg {...base(p)} className={`spin ${p.className ?? ''}`}>
    <circle cx="8" cy="8" r="5.5" opacity="0.25" />
    <path d="M13.5 8A5.5 5.5 0 0 0 8 2.5" />
  </svg>
)

export const Search = (p: IconProps) => (
  <svg {...base(p)}>
    <circle cx="7" cy="7" r="4.5" />
    <path d="M10.5 10.5L14 14" />
  </svg>
)

export const ArrowUp = (p: IconProps) => (
  <svg {...base(p)}>
    <path d="M8 13V3M4 7l4-4 4 4" />
  </svg>
)

export const Paperclip = (p: IconProps) => (
  <svg {...base(p)}>
    <path d="M13 7.5l-5.2 5.2a3.2 3.2 0 0 1-4.5-4.5l5.6-5.6a2.1 2.1 0 0 1 3 3L6.3 11.2a1 1 0 0 1-1.5-1.5L10 4.5" />
  </svg>
)

export const Close = (p: IconProps) => (
  <svg {...base(p)}>
    <path d="M4.5 4.5l7 7M11.5 4.5l-7 7" />
  </svg>
)

export const Plus = (p: IconProps) => (
  <svg {...base(p)}>
    <path d="M8 2.5v11M2.5 8h11" />
  </svg>
)

export const Chevron = (p: IconProps) => (
  <svg {...base(p)}>
    <path d="M4 6l4 4 4-4" />
  </svg>
)

export const Mark = (p: IconProps) => (
  <svg {...base(p)} viewBox="0 0 20 20" width={20} height={20} strokeWidth={1.8}>
    <circle cx="8.5" cy="8.5" r="5.5" />
    <path d="M12.6 12.6L17 17" />
    <circle cx="8.5" cy="7.4" r="1.6" fill="currentColor" stroke="none" />
    <path d="M5.8 11.4c.7-1.3 1.6-1.9 2.7-1.9s2 .6 2.7 1.9" />
  </svg>
)

export const Clock = (p: IconProps) => (
  <svg {...base(p)}>
    <circle cx="8" cy="8" r="5.75" />
    <path d="M8 4.75V8l2.25 1.5" />
  </svg>
)

export const Pin = (p: IconProps) => (
  <svg {...base(p)}>
    <path d="M5.5 2.5h5M6.25 2.5v3.75L4 9.25h8l-2.25-3V2.5M8 9.25v4.25" />
  </svg>
)

export const LogOut = (p: IconProps) => (
  <svg {...base(p)}>
    <path d="M6.5 2.75H4.25a1.5 1.5 0 0 0-1.5 1.5v7.5a1.5 1.5 0 0 0 1.5 1.5H6.5M10.5 5.25 13.25 8l-2.75 2.75M13.25 8H6.25" />
  </svg>
)
