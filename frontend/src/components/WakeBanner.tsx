export type ServerState = 'ready' | 'waking' | 'down'

export function WakeBanner({ state, onRetry }: { state: ServerState; onRetry: () => void }) {
  if (state === 'ready') return null
  return (
    <div role="status" className="border-b border-skip/20 bg-skip/10 px-4 py-2 text-center text-sm text-skip">
      {state === 'waking' ? (
        'Starting server… this can take up to a minute'
      ) : (
        <>
          The server didn't start.{' '}
          <button type="button" onClick={onRetry} className="font-medium underline underline-offset-2">
            Try again
          </button>
        </>
      )}
    </div>
  )
}
