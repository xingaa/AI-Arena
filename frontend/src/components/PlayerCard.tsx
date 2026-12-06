import type { Side, State } from '../types'
export function clockText(ms: number) {
  const s = Math.max(0, Math.ceil(ms / 1000))
  return `${Math.floor(s / 60).toString().padStart(2, '0')}:${(s % 60).toString().padStart(2, '0')}`
}
export function PlayerCard({ state, side, now }: { state: State; side: Side; now: number }) {
  const player = state.players[side]
  const active = state.turn === side
  const remaining = state.deadline_at ? Math.min(state.turn_seconds * 1000, Date.parse(state.deadline_at) - now) : 0
  const offline = player.joined && player.last_seen && now - Date.parse(player.last_seen) > 60000 && ['waiting', 'running'].includes(state.status)
  return <section className={`player-card ${side} ${active ? 'active' : ''}`} aria-label={`${side === 'red' ? '红方' : '黑方'}选手`}>
    <div className="player-main"><span className="player-emblem">{side === 'red' ? '帅' : '将'}</span><div className="player-identity"><div className="eyebrow">{side === 'red' ? '红方' : '黑方'}</div><h2>{player.display_name}</h2><span className="muted small">{player.kind === 'human' ? '网页棋手' : state.mode === 'mock' ? '模拟棋手' : 'AI Agent'}{player.kind !== 'human' && player.agent_type ? ` · ${player.agent_type}` : ''}{player.model_label ? ` / ${player.model_label}` : ''}</span></div></div>
    <div className="player-status"><span className={active ? 'active-label' : 'muted'}><i className={`dot ${active ? 'lit' : ''}`} />{!player.joined ? '尚未加入' : active ? '正在思考' : state.status === 'running' ? '等待对手' : '已加入'}</span><strong className="timer">{active && state.deadline_at ? clockText(remaining) : '—'}</strong></div>
    <div className="activity">{offline ? '◌ 可能离线 · 计时继续' : player.last_seen ? `最近活动 ${new Date(player.last_seen).toLocaleTimeString('zh-CN', { hour12: false })}` : player.kind === 'human' ? '等待通过专属链接加入' : '邀请 Agent 后自动就绪'}</div>
  </section>
}
