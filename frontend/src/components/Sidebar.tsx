import type { ComponentType, SVGProps } from 'react'
import { Clock, LogOut, Mark, Pin, Plus, Search } from './icons'

export type Tab = 'search' | 'history' | 'pinned'

type Props = { active: Tab; user: string; onTab: (t: Tab) => void; onNewSearch: () => void; onLogOut: () => void }

type Item = { id: Tab; label: string; Icon: ComponentType<SVGProps<SVGSVGElement>> }

const SEARCH: Item = { id: 'search', label: 'Search', Icon: Search }
const SAVED: Item[] = [
  { id: 'history', label: 'History', Icon: Clock },
  { id: 'pinned', label: 'Pinned', Icon: Pin },
]

const row = 'flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-[15px] transition-colors'

export function Sidebar({ active, user, onTab, onNewSearch, onLogOut }: Props) {
  const link = ({ id, label, Icon }: Item) => (
    <button
      key={id}
      type="button"
      onClick={() => onTab(id)}
      aria-current={id === active ? 'page' : undefined}
      className={`${row} justify-center lg:justify-start ${id === active ? 'bg-white/[0.08] text-ink' : 'text-soft hover:bg-white/[0.04] hover:text-ink'}`}
    >
      <Icon className="shrink-0" />
      {label}
    </button>
  )

  return (
    <aside className="flex flex-wrap items-center justify-between gap-y-3 border-b border-line px-5 py-4 sm:px-8 lg:w-64 lg:shrink-0 lg:flex-col lg:flex-nowrap lg:items-stretch lg:justify-start lg:border-r lg:border-b-0 lg:bg-panel/70 lg:px-3 lg:py-4">
      <div className="flex items-center justify-between lg:pr-1 lg:pb-5 lg:pl-2.5">
        <span className="flex items-center gap-2 text-ink">
          <Mark className="text-glow" />
          <span className="text-[17px] font-semibold tracking-tight">Profile Scout</span>
        </span>
        <button
          type="button"
          onClick={onNewSearch}
          aria-label="New search"
          title="New search"
          className="hidden size-8 place-items-center rounded-lg text-muted transition-colors hover:bg-white/[0.06] hover:text-ink lg:grid"
        >
          <Plus />
        </button>
      </div>
      <nav aria-label="Main" className="order-last grid w-full grid-cols-3 gap-1 lg:order-none lg:flex lg:flex-col lg:gap-0.5">
        {link(SEARCH)}
        <div aria-hidden className="-mx-3 my-3 hidden border-t border-line lg:block" />
        <p className="hidden px-2.5 pb-1.5 text-[13px] font-medium text-muted lg:block">Saved</p>
        {SAVED.map(link)}
      </nav>
      <div className="flex items-center lg:-mx-3 lg:mt-auto lg:flex-col lg:items-stretch lg:gap-1 lg:border-t lg:border-line lg:px-3 lg:pt-3">
        <p className="hidden truncate px-2.5 pb-1 text-[13px] text-muted lg:block" title={user}>
          {user}
        </p>
        <button type="button" onClick={onLogOut} title={user} className={`${row} text-soft hover:bg-white/[0.04] hover:text-ink`}>
          <LogOut className="shrink-0" />
          Log out
        </button>
      </div>
    </aside>
  )
}
