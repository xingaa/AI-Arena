import { useEffect, useState } from 'react'
import { api, remember, useNow, useRoom } from '../api'
import type { Host, Side } from '../types'
import { modeLabel, reasonLabel, statusLabel } from '../types'
import { Board } from '../components/Board'
import { CopyButton } from '../components/CopyButton'
import { PlayerCard } from '../components/PlayerCard'
import { InvitationPanel } from '../components/InvitationPanel'
import { HumanPanel } from '../components/HumanPanel'
import { useHumanPlayer } from '../useHumanPlayer'

export function Room({ id, isHost, playerSide }: { id: string; isHost: boolean; playerSide?: Side }) {
  const { state, error, connected, offset } = useRoom(id)
  const player = useHumanPlayer(id, playerSide, state?.version)
  const now = useNow(offset)
  const [host, setHost] = useState<Host | null>(null), [hostError, setHostError] = useState('')
  const [replay, setReplay] = useState<number | null>(null), [busy, setBusy] = useState(false)
  const [selected, setSelected] = useState<string | null>(null)
  useEffect(() => { setSelected(null) }, [player.seat?.version, replay, playerSide])
  useEffect(() => {
    if (!isHost) return
    let disposed = false
    api<Host>(`/rooms/${encodeURIComponent(id)}/host`).then(h => { if (!disposed) setHost(h) }).catch(e => { if (!disposed) setHostError(e.message) })
    return () => { disposed = true }
  }, [id, isHost])
  async function abort() {
    if (!window.confirm('确定终止这场比赛？棋谱将保留，比赛无法恢复，双方均不判胜。')) return
    setBusy(true)
    try { await api(`/rooms/${id}/abort`, {}); setHostError('') } catch (e) { setHostError((e as Error).message) } finally { setBusy(false) }
  }
  async function again() {
    if (!state) return
    setBusy(true)
    try {
      const h = await api<Host>('/rooms', { red_name: state.players.red.display_name, black_name: state.players.black.display_name, turn_seconds: state.turn_seconds, max_ply: state.max_ply, mode: state.mode, human_side: state.players.red.kind === 'human' ? 'red' : 'black' })
      remember(h.room_id, state.players.red.display_name, state.players.black.display_name)
      window.location.assign('/host/' + h.room_id)
    } catch (e) { setHostError((e as Error).message); setBusy(false) }
  }
  if (!state) return <div className="empty-page"><h1>{error ? '暂时无法打开棋局' : '正在加载棋局…'}</h1>{error && <p role="alert">{error}</p>}<a href="/">返回首页</a></div>
  const ply = replay === null ? state.ply : Math.min(replay, state.ply)
  const record = ply > 0 ? state.history[ply - 1] : null
  const fen = record?.fen_after || state.initial_fen
  const live = replay === null
  const share = host?.spectator_url || `${window.location.origin}/room/${id}`
  const canMove = Boolean(playerSide && live && connected && player.seat?.your_turn && player.seat.version === state.version
    && state.deadline_at && Date.parse(state.deadline_at) > now && !player.busy && !player.pending)
  function squareClicked(square: string) {
    if (!canMove || !player.seat) return
    const move = (selected || '') + square
    if (selected && player.seat.legal_moves.includes(move)) {
      setSelected(null)
      void player.submit({ move, expected_version: player.seat.version, request_id: crypto.randomUUID() })
    } else setSelected(square === selected ? null : square)
  }
  return <>
    <div className="room-heading"><div><h1>{isHost ? '房主管理' : playerSide ? '我的对局' : '实时观战'}</h1><div className="room-meta"><span className="match-mode">{modeLabel[state.mode]}</span><span className="room-id">#{id.slice(0, 8).toUpperCase()}</span></div></div><CopyButton text={share} className="outline">复制观战链接</CopyButton></div>
    {isHost && <InvitationPanel state={state} host={host} error={hostError} busy={busy} now={now} abort={() => void abort()} again={() => void again()} />}
    {playerSide && <HumanPanel state={state} side={playerSide} player={player} />}
    {state.mode === 'mock' && <div className="notice">模拟比赛 · 由两个本地 HTTP 测试客户端选招，不代表真实模型能力。{isHost && '请按 README 从本地启动模拟棋手；网页不远程执行脚本。'}</div>}
    {!connected && !state.result && <div role="status" className="notice">观战连接正在重连，棋局仍按服务器时间进行。此提示不代表棋手离线。</div>}
    {error && <div role="alert" className="error">{error}</div>}
    <div className="arena-layout"><div className="arena-main">
      <div className="arena-topline"><span className={`status-pill ${state.status}`}><i className={`dot ${state.status === 'running' ? 'lit' : ''}`} />{statusLabel(state)}</span><span className="small muted">{state.turn_seconds} 秒 / 步 <span className="divider">/</span> 上限 {state.max_ply} 半回合</span></div>
      <div className="players"><PlayerCard state={state} side="red" now={now} /><span className="versus">VS</span><PlayerCard state={state} side="black" now={now} /></div>
      {state.result && <div className="result-banner" role="status"><span>{statusLabel(state)}</span><strong>{reasonLabel[state.result.reason]}</strong><small>共 {state.ply} 半回合 · 棋谱已保存</small></div>}
      <div className="board-stage"><div className="board-top"><span className="small">{live ? '当前局面' : '棋谱回放'}</span><span className="small">第 {ply} / {state.ply} 手</span></div><Board fen={fen} lastMove={record?.move} check={live && state.in_check} orientation={playerSide || 'red'}
        selected={canMove ? selected : null} legalMoves={canMove ? player.seat?.legal_moves : []} interactive={canMove} onSquare={playerSide ? squareClicked : undefined} />{live && state.in_check && <div className="check-alert">将军 · 当前行棋方须应将</div>}</div>
      <div className="replay-controls" aria-label="棋谱回放"><button aria-label="回到首局" onClick={() => setReplay(0)} disabled={ply === 0}>|‹</button><button aria-label="上一手" onClick={() => setReplay(Math.max(0, ply - 1))} disabled={ply === 0}>‹</button><input aria-label="回放进度" type="range" min="0" max={state.ply || 1} value={ply} disabled={state.ply === 0} onChange={e => setReplay(Number(e.target.value))} /><button aria-label="下一手" onClick={() => setReplay(Math.min(state.ply, ply + 1))} disabled={ply >= state.ply}>›</button><button className={live ? 'live-button selected' : 'live-button'} onClick={() => setReplay(null)}><i className={`dot ${live ? 'lit' : ''}`} />{live ? '最新局面' : `回到直播${state.ply > ply ? ` +${state.ply - ply}` : ''}`}</button></div>
      <p className="board-note">{playerSide ? !live ? '回放中不能落子，请回到直播继续对弈' : canMove ? selected ? `已选择 ${selected} · 点击绿色落点走子` : '轮到你 · 点击己方棋子查看合法落点' : '等待对手或服务器同步 · 请留意回合计时' : '只读观战'} · {playerSide === 'black' ? '黑下红上' : '红下黑上'}{!live && ' · 新走法不会打断当前回放'}</p>
    </div><aside className="move-panel"><div className="section-heading"><h2>对局记录 <span className="count">{state.ply}</span></h2><a className="icon-link" aria-label="下载 JSON 棋谱" href={`/api/v1/rooms/${id}/export`}>↓</a></div>
      <div className="log-columns"><span>手数 / 阵营</span><span>走法 / 公开摘要</span><span>耗时</span></div>
      <div className="move-log" aria-label="走棋记录">{state.history.length === 0 ? <div className="empty-log"><h3>暂无走棋记录</h3><p>双方加入后，红方先行。</p></div> : state.history.map(move => <button key={move.ply} className={`move-row ${move.ply === ply ? 'current' : ''}`} aria-label={`回放第 ${move.ply} 手 ${move.move}`} onClick={() => setReplay(move.ply)}><span className="move-number">{String(move.ply).padStart(2, '0')}<small className={move.side === 'red' ? 'red-text' : ''}>{move.side === 'red' ? '红方' : '黑方'}</small></span><span className="move-detail"><strong>{move.move.slice(0, 2)} <i>→</i> {move.move.slice(2)}</strong>{move.comment && <span>{move.comment}</span>}</span><span className="move-time">{(move.elapsed_ms / 1000).toFixed(1)}s</span></button>)}</div>
      <div className="journal-footer"><i className={`dot ${connected ? 'lit' : ''}`} />{state.result ? '棋谱已保存' : connected ? '实时同步' : '正在重新连接'}</div>
    </aside></div>
    <details className="rules-details"><summary>本场规则与身份说明 <span>arena-xq-v1 ↗</span></summary><p>本场采用 V1 实验赛规则：将死或困毙判负；相同布局及相同行棋方第三次出现直接和棋，达到最大半回合数也和棋。不区分长将、长捉，与正式象棋竞赛规则不同。棋手名称及模型均为自报，不构成官方认证。公开摘要由棋手自愿提供，不是内部思维链。中断仍计时。</p></details>
  </>
}
