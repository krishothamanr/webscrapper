import { useEffect, useState } from 'react'
import { deleteSearch, listHistory } from '../api'
import { shortDate } from '../lib'
import type { SearchEntry } from '../types'
import { FindBox, matches } from './FindBox'

type Props = { onOpen: (searchId: string, key: string) => void; onError: (e: unknown) => void }

export function HistoryList({ onOpen, onError }: Props) {
  const [entries, setEntries] = useState<SearchEntry[] | null>(null)
  const [query, setQuery] = useState('')
  const shown = entries?.filter((e) => matches(query, e.label, ...e.profiles.map((p) => p.name)))

  useEffect(() => {
    listHistory().then(setEntries, onError)
  }, [onError])

  async function remove(id: string) {
    try {
      await deleteSearch(id)
      setEntries((list) => list?.filter((e) => e.id !== id) ?? null)
    } catch (e) {
      onError(e)
    }
  }

  return (
    <div>
      <h1 className="text-3xl font-semibold tracking-[-0.03em]">Search history</h1>
      <p className="mt-1 text-soft">Only you can see this.</p>
      {entries === null && <p className="mt-6 text-muted">Loading…</p>}
      {entries?.length === 0 && <p className="mt-6 text-muted">No searches yet.</p>}
      {!!entries?.length && <FindBox label="Search history" value={query} onChange={setQuery} />}
      {!!entries?.length && shown?.length === 0 && <p className="mt-6 text-muted">No searches match “{query}”.</p>}
      <ul className="mt-6 flex flex-col gap-3">
        {shown?.map((e) => (
          <li key={e.id} className="rounded-2xl border border-line bg-night/40 px-5 py-4">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <span className="font-medium text-ink">{e.label}</span>
              <span className="flex items-center gap-4 text-sm text-muted">
                {shortDate(e.created_at)}
                <button type="button" onClick={() => void remove(e.id)} className="text-soft underline underline-offset-4 hover:text-danger">
                  Delete
                </button>
              </span>
            </div>
            {e.profiles.length === 0 ? (
              <p className="mt-2 text-sm text-muted">No profile built</p>
            ) : (
              <div className="mt-3 flex flex-wrap gap-2">
                {e.profiles.map((p) => (
                  <button
                    key={p.key}
                    type="button"
                    onClick={() => onOpen(e.id, p.key)}
                    className="rounded-full border border-white/20 px-3.5 py-1.5 text-sm text-ink transition-colors hover:border-white/50"
                  >
                    {p.name}
                  </button>
                ))}
              </div>
            )}
          </li>
        ))}
      </ul>
    </div>
  )
}
