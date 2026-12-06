import { useState } from 'react'
import type { Side, State } from '../types'
import type { useHumanPlayer } from '../useHumanPlayer'

export function HumanPanel({ state, side, player }: { state: State; side: Side; player: ReturnType<typeof useHumanPlayer> }) {
  const [name, setName] = useState('')
  const label = side === 'red' ? '红方' : '黑方'
  return <section className={`human-panel ${side}`} aria-label="我的棋手席位">
    <div><h2>{label}席位</h2>
      <p>{state.players[side].kind !== 'human' ? '此席位由 AI Agent 执棋，请使用真人席位的专属链接。'
        : player.recovering ? '正在恢复你的席位…'
        : !player.seat ? state.players[side].joined ? '原席位已入座。使用邀请恢复后，昵称和计时保持不变。' : '输入昵称并加入；双方就绪后，红方先行。'
        : state.status === 'waiting' ? '你已入座，等待对手加入。'
        : state.status !== 'running' ? '本局已经结束，可以回看和下载棋谱。'
        : player.seat.version !== state.version ? '正在同步最新局面…'
        : player.seat.your_turn ? '轮到你了：点击己方棋子，再点击提示的合法落点。'
        : '等待对手落子，棋盘会自动更新。'}</p>
    </div>
    {state.players[side].kind === 'human' && !player.recovering && (player.seat ? <div className="human-actions">
      <span className="seat-identity">{player.seat.players[side].display_name} · {label}</span>
      <button onClick={() => void player.refresh()} disabled={player.busy}>刷新局面</button>
      <button className="resign-button" onClick={() => void player.resign()} disabled={player.busy || Boolean(player.pending) || state.status !== 'running'}>认输</button>
    </div> : player.token ? <form onSubmit={e => { e.preventDefault(); void player.join(name.trim() || state.players[side].display_name) }} className="join-form">
      <label>你的昵称<input value={name} onChange={e => setName(e.target.value)} maxLength={40} placeholder={state.players[side].display_name} autoComplete="nickname" /></label>
      <button className="primary" disabled={player.busy || (state.status !== 'waiting' && !state.players[side].joined)}>{player.busy ? '正在加入…' : state.players[side].joined ? `恢复${label}席位` : `加入${label}`}</button>
    </form> : <p className="notice">当前浏览器没有此席位的凭证。请重新打开原始邀请链接；观战链接不能用来落子。</p>)}
    {player.error && <p role="alert" className="error">{player.error}</p>}
    {player.pending && <div className="pending-move" role="status"><span>上一步 {player.pending.move} 的提交结果待确认。重试会沿用原请求，不会重复落子。</span><button disabled={player.busy} onClick={() => void player.submit(player.pending!)}>{player.busy ? '正在确认…' : '重试这步'}</button></div>}
  </section>
}
