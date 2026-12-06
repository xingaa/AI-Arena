import { useCallback, useEffect, useRef, useState } from 'react'
import { api, ApiError } from './api'
import type { MoveIntent, SeatState, Side } from './types'

export function useHumanPlayer(id: string, side: Side | undefined, version: number | undefined) {
  const path = `/rooms/${encodeURIComponent(id)}/human/${side}`
  const [seat, setSeat] = useState<SeatState | null>(null)
  const [token, setToken] = useState(() => side ? new URLSearchParams(window.location.hash.slice(1)).get('token') || '' : '')
  const [error, setError] = useState('')
  const [recovering, setRecovering] = useState(Boolean(side))
  const [busy, setBusy] = useState(false)
  const [pending, setPending] = useState<MoveIntent | null>(null)
  const generation = useRef(0), working = useRef(false)
  const accept = (next: SeatState) => setSeat(current => !current || next.version >= current.version ? next : current)

  const refresh = useCallback(async () => {
    if (!side) return
    const request = ++generation.current
    try {
      const next = await api<SeatState>(path + '/state')
      if (request === generation.current) accept(next)
    } catch (e) {
      if (request !== generation.current) return
      if (e instanceof ApiError && [401, 403].includes(e.status)) setSeat(null)
      else setError((e as Error).message)
    } finally { if (request === generation.current) setRecovering(false) }
  }, [path, side])

  useEffect(() => {
    if (!side) return
    const removeFragment = () => {
      if (window.location.hash) window.history.replaceState(null, '', window.location.pathname + window.location.search)
    }
    // Reopening the same invitation can be a hash-only navigation, without a remount.
    // Keep its token in memory only, and recheck the cookie before offering recovery.
    const receiveInvitation = () => {
      const incoming = new URLSearchParams(window.location.hash.slice(1)).get('token')
      if (incoming) { setToken(incoming); setRecovering(true); void refresh() }
      removeFragment()
    }
    removeFragment()
    window.addEventListener('hashchange', receiveInvitation)
    return () => window.removeEventListener('hashchange', receiveInvitation)
  }, [refresh, side])

  useEffect(() => {
    if (!side) return
    void refresh()
    const timer = window.setInterval(() => void refresh(), 15000)
    return () => { window.clearInterval(timer); generation.current++ }
  }, [refresh, side, version])

  async function join(displayName: string) {
    if (!side || !token || working.current) return
    working.current = true; setBusy(true); setError(''); generation.current++
    try {
      const next = await api<SeatState>(path + '/join', { token, display_name: displayName })
      accept(next); setToken(''); await refresh()
    } catch (e) { setError((e as Error).message) }
    finally { working.current = false; setBusy(false); setRecovering(false) }
  }

  async function submit(intent: MoveIntent) {
    if (!side || working.current) return
    working.current = true; setBusy(true); setError(''); setPending(intent)
    try {
      const next = await api<{ state: SeatState }>(path + '/move', intent)
      accept(next.state); setPending(null)
    } catch (e) {
      // Unknown network/server outcomes retain the EXACT id/body for a safe retry.
      if (e instanceof ApiError && e.status < 500) setPending(null)
      setError((e as Error).message)
    } finally { await refresh(); working.current = false; setBusy(false) }
  }

  async function resign() {
    if (!side || working.current || !window.confirm('确定认输？本局将结束，对方获胜。')) return
    working.current = true; setBusy(true); setError('')
    try { accept(await api<SeatState>(path + '/resign', {})); setPending(null) }
    catch (e) { setError((e as Error).message) }
    finally { await refresh(); working.current = false; setBusy(false) }
  }
  return { seat, token, error, busy, pending, recovering, join, submit, resign, refresh }
}
