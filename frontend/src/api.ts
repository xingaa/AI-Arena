import { useEffect, useState } from 'react'
import type { State } from './types'
import { terminal } from './types'

export class ApiError extends Error {
  constructor(message: string, public status: number, public code: string) { super(message) }
}

export async function api<T>(path: string, body?: unknown): Promise<T> {
  const response = await fetch('/api/v1' + path, {
    credentials: 'same-origin', method: body === undefined ? 'GET' : 'POST',
    headers: body === undefined ? {} : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  const data = await response.json().catch(() => null)
  if (!response.ok) throw new ApiError(data?.error?.message || `请求失败 (${response.status})`, response.status, data?.error?.code || '')
  return data
}

export function useRoom(id: string) {
  const [state, setState] = useState<State | null>(null)
  const [error, setError] = useState('')
  const [connected, setConnected] = useState(false)
  const [offset, setOffset] = useState(0)
  useEffect(() => {
    let disposed = false, done = false
    let newest = -1
    const source = new EventSource(`/api/v1/rooms/${encodeURIComponent(id)}/events`)
    const accept = (next: State) => {
      if (disposed || next.version < newest) return
      newest = next.version
      setState(next); setOffset(Date.parse(next.server_time) - Date.now()); setError('')
      if (terminal(next)) { done = true; source.close(); setConnected(true) }
    }
    const refresh = () => api<State>(`/rooms/${encodeURIComponent(id)}/public`).then(accept).catch(e => { if (!disposed) setError(e.message) })
    source.addEventListener('snapshot', event => {
      try { accept(JSON.parse((event as MessageEvent).data)); setConnected(true) }
      catch { setError('观战数据解析失败，正在重新同步。'); void refresh() }
    })
    source.onopen = () => { setConnected(true); void refresh() }
    source.onerror = () => { if (!disposed && !done) { setConnected(false); void refresh() } }
    void refresh()
    const timer = window.setInterval(() => { if (!done) void refresh() }, 15000)
    return () => { disposed = true; source.close(); window.clearInterval(timer) }
  }, [id])
  return { state, error, connected, offset }
}

export function useNow(offset = 0) {
  const [now, setNow] = useState(Date.now())
  useEffect(() => { const timer = window.setInterval(() => setNow(Date.now()), 250); return () => window.clearInterval(timer) }, [])
  return now + offset
}

export function remember(id: string, red: string, black: string) {
  try {
    const history = JSON.parse(localStorage.getItem('arena-history') || '[]') as { id: string }[]
    localStorage.setItem('arena-history', JSON.stringify([{ id, red, black, at: new Date().toISOString() }, ...history.filter(x => x.id !== id)].slice(0, 12)))
  } catch { /* History is optional. No credential is stored in localStorage. */ }
}
