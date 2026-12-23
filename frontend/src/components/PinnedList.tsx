import { useEffect, useState } from 'react'
import { listPins, saveNote, unpin } from '../api'
import type { Pin } from '../types'
import { shortDate } from '../lib'
import { FindBox, matches } from './FindBox'

type Props = { onOpen: (pinId: string) => void; onError: (e: unknown) => void }

function PinRow({ pin, onOpen, onUnpin, onError }: { pin: Pin; onOpen: () => void; onUnpin: () => void; onError: (e: unknown) => void }) {
  const [note, setNote] = useState(pin.note)
  const [saved, setSaved] = useState(pin.note)

  async function save() {
    try {
      setSaved((await saveNote(pin.id, note)).note)
    } catch (e) {
      onError(e)
    }
  }

  return (
    <li className="rounded-2xl border border-line bg-night/40 px-5 py-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <button type="button" onClick={onOpen} className="text-lg font-medium text-ink underline-offset-4 hover:underline">
          {pin.name}
        </button>
        <span className="flex items-center gap-4 text-sm text-muted">
          Pinned {shortDate(pin.created_at)}
          <button type="button" onClick={onUnpin} className="text-soft underline underline-offset-4 hover:text-danger">
            Unpin
          </button>
        </span>
      </div>
      <label htmlFor={`note-${pin.id}`} className="mt-3 block text-sm text-soft">
        Note
      </label>
      <textarea
        id={`note-${pin.id}`}
        rows={2}
        maxLength={2000}
        value={note}
        onChange={(e) => setNote(e.target.value)}
        placeholder="e.g. Pitch the full-stack course, follow up next week"
        className="mt-1 w-full rounded-xl border border-white/15 bg-night/60 px-4 py-2.5 text-sm text-ink focus:border-glow focus:outline-none"
      />
      {note !== saved && (
        <button type="button" onClick={() => void save()} className="mt-2 rounded-full bg-electric px-4 py-1.5 text-sm font-medium text-white">
          Save note
        </button>
      )}
    </li>
  )
}

export function PinnedList({ onOpen, onError }: Props) {
  const [pins, setPins] = useState<Pin[] | null>(null)
  const [query, setQuery] = useState('')
  const shown = pins?.filter((p) => matches(query, p.name, p.note))

  useEffect(() => {
    listPins().then(setPins, onError)
  }, [onError])

  async function remove(id: string) {
    try {
      await unpin(id)
      setPins((list) => list?.filter((p) => p.id !== id) ?? null)
    } catch (e) {
      onError(e)
    }
  }

  return (
    <div>
      <h1 className="text-3xl font-semibold tracking-[-0.03em]">Pinned profiles</h1>
      <p className="mt-1 text-soft">Pins keep their own copy, even if you delete the search.</p>
      {pins === null && <p className="mt-6 text-muted">Loading…</p>}
      {pins?.length === 0 && <p className="mt-6 text-muted">Nothing pinned yet. Use the Pin button on a profile.</p>}
      {!!pins?.length && <FindBox label="Search pinned profiles" value={query} onChange={setQuery} />}
      {!!pins?.length && shown?.length === 0 && <p className="mt-6 text-muted">No pinned profiles match “{query}”.</p>}
      <ul className="mt-6 flex flex-col gap-3">
        {shown?.map((p) => (
          <PinRow key={p.id} pin={p} onOpen={() => onOpen(p.id)} onUnpin={() => void remove(p.id)} onError={onError} />
        ))}
      </ul>
    </div>
  )
}
