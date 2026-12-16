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
