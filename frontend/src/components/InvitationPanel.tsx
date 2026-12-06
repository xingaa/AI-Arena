import type { Host, State } from '../types'
import { CopyButton } from './CopyButton'
import { clockText } from './PlayerCard'

export function InvitationPanel({ state, host, error, busy, now, abort, again }: {
  state: State; host: Host | null; error: string; busy: boolean; now: number;
  abort: () => void; again: () => void;
}) {
  const guide = state.mode === 'human_human' ? '选择一方加入，将另一方链接发给朋友。'
    : state.mode === 'human_ai' ? '加入你的席位，将另一方指令交给外部 AI。'
    : '将红、黑方指令分别交给两个独立 AI。'
  return <section className="host-panel">
    <div className="host-guide"><h2>邀请棋手</h2><p>{guide}</p>
      {state.status === 'waiting' && <span className="small">加入倒计时 <strong>{clockText(Date.parse(state.join_deadline_at) - now)}</strong> · 已就绪 {Number(state.players.red.joined) + Number(state.players.black.joined)} / 2</span>}
    </div>
    <div className="invite-actions">{host && <>
      {(['red', 'black'] as const).map(side => {
        const invite = host[side === 'red' ? 'red_invite' : 'black_invite']
        const label = side === 'red' ? '红方' : '黑方'
        return <div key={side} className={`invite-seat invite-${side}`}>
          <span className="small">{label} · {invite.kind === 'human' ? '网页棋手' : 'AI Agent'}</span>
          {invite.kind === 'human' ? <>
            <a className="play-link" href={invite.url}>{state.players[side].joined ? `返回${label}棋盘` : `执${side === 'red' ? '红' : '黑'}加入`} ↗</a>
            <CopyButton text={invite.url}>复制{label}玩家链接</CopyButton>
          </> : <CopyButton text={invite.prompt}>复制{label}参赛指令 <span>↗</span></CopyButton>}
        </div>
      })}
      <div className="host-controls"><button disabled={busy || !['waiting', 'running'].includes(state.status)} onClick={abort}>终止比赛</button><button disabled={busy} onClick={again}>重新开局 ↗</button></div>
    </>}{error && <p role="alert" className="error">{error}</p>}{!host && !error && <p>正在验证房主会话…</p>}</div>
  </section>
}
