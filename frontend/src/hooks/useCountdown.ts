import { useEffect, useState } from 'react'

type CountdownSnapshot = { expiresAt: number; remaining: number }

function snapshot(expiresAt: number): CountdownSnapshot {
  return { expiresAt, remaining: Math.max(0, Math.ceil((expiresAt - Date.now()) / 1000)) }
}

/** Countdown for display only. Backend expiry remains authoritative. */
export function useCountdown(expiresAt: number | null): number | null {
  const [current, setCurrent] = useState<CountdownSnapshot | null>(() =>
    expiresAt === null ? null : snapshot(expiresAt),
  )

  useEffect(() => {
    if (expiresAt === null) return

    const deadline = expiresAt
    let timer: number
    function update() {
      const next = snapshot(deadline)
      setCurrent((previous) =>
        previous?.expiresAt === next.expiresAt && previous.remaining === next.remaining
          ? previous
          : next,
      )
      if (next.remaining > 0) timer = window.setTimeout(update, 250)
    }

    timer = window.setTimeout(update, 0)
    return () => window.clearTimeout(timer)
  }, [expiresAt])

  // Never expose the previous challenge's countdown for a different deadline.
  return expiresAt !== null && current?.expiresAt === expiresAt ? current.remaining : null
}
