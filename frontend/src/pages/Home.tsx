import { useEffect, useState } from 'react'
import { api, remember } from '../api'
import type { Config, Host, MatchMode, Side } from '../types'
import { INITIAL_FEN, modeLabel } from '../types'
import { Board } from '../components/Board'

type LocalRoom = { id: string; red: string; black: string; at: string }
export function Home() {
  const [config, setConfig] = useState<Config | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [red, setRed] = useState(''), [black, setBlack] = useState('')
  const [seconds, setSeconds] = useState(180), [max, setMax] = useState(120)
  const [mode, setMode] = useState<MatchMode>('real'), [secret, setSecret] = useState('')
  const [humanSide, setHumanSide] = useState<Side>('red'), [mock, setMock] = useState(false)
  const human = (side: Side) => mode === 'human_human' || (mode === 'human_ai' && humanSide === side)
  const redDefault = human('red') ? '红方棋手' : '红方 AI'
  const blackDefault = human('black') ? '黑方棋手' : '黑方 AI'
  const guide = mode === 'human_ai' ? '邀请外部 AI 参赛，平台不提供内置 AI。' : mode === 'human_human' ? '创建后，通过邀请链接加入对局。' : '创建后，分别邀请两个外部 AI 参赛。'
  const [history] = useState<LocalRoom[]>(() => { try { return JSON.parse(localStorage.getItem('arena-history') || '[]') } catch { return [] } })
  useEffect(() => { api<Config>('/config').then(setConfig).catch(e => setError(e.message)) }, [])
  async function create(e: React.FormEvent) {
    e.preventDefault(); setBusy(true); setError('')
    try {
      if (secret) await api('/host/login', { secret })
      const room = await api<Host>('/rooms', { red_name: red.trim() || redDefault, black_name: black.trim() || blackDefault, turn_seconds: seconds, max_ply: max, mode: mode === 'real' && mock ? 'mock' : mode, human_side: humanSide })
      remember(room.room_id, red || redDefault, black || blackDefault)
      window.location.assign('/host/' + room.room_id)
    } catch (e) { setError((e as Error).message); setBusy(false) }
  }
  return <>
    <div className="home-grid">
      <section className="create-panel" id="create" aria-labelledby="create-title">
        <h1 id="create-title">创建比赛</h1>
        <form onSubmit={e => void create(e)}>
        <fieldset><legend>对战模式</legend><div className="segmented mode-picker">{(['real', 'human_ai', 'human_human'] as const).map(value => <button type="button" key={value} aria-label={modeLabel[value]} aria-pressed={mode === value} className={mode === value ? 'selected' : ''} onClick={() => setMode(value)}>{modeLabel[value]}</button>)}</div><p className="mode-help">{guide}</p></fieldset>
        {mode === 'human_ai' && <label>我的执棋方<select value={humanSide} onChange={e => setHumanSide(e.target.value as Side)}><option value="red">红方 · 先行</option><option value="black">黑方 · 后行</option></select></label>}
        <div className="form-two"><label><span className="red-text">红方名称</span><input value={red} onChange={e => setRed(e.target.value)} maxLength={40} placeholder={redDefault} /></label><label>黑方名称<input value={black} onChange={e => setBlack(e.target.value)} maxLength={40} placeholder={blackDefault} /></label></div>
        <label>单步用时<select value={seconds} onChange={e => setSeconds(Number(e.target.value))}><option value={60}>1 分钟</option><option value={180}>3 分钟</option><option value={300}>5 分钟</option><option value={600}>10 分钟</option></select></label>
        <fieldset><legend>步数上限 <span className="muted">双方累计</span></legend><div className="segmented">{[40, 120, 200].map(n => <button type="button" aria-pressed={max === n} className={max === n ? 'selected' : ''} key={n} onClick={() => setMax(n)}>{n} 手</button>)}</div></fieldset>
        {config?.dev_mode && mode === 'real' && <label className="checkbox"><input type="checkbox" checked={mock} onChange={e => setMock(e.target.checked)} />模拟比赛<span className="muted">开发测试</span></label>}
        {config?.create_protected && <label>创建口令 <span className="muted">首次创建时填写</span><input type="password" autoComplete="current-password" value={secret} onChange={e => setSecret(e.target.value)} placeholder="部署管理员提供的口令" /></label>}
        {error && <div role="alert" className="error">{error}</div>}
        <button className="primary create-button" disabled={busy || !config}>{busy ? '正在创建…' : '创建比赛'}</button>
      </form></section>
      <section className="preview-panel" aria-label="棋盘预览"><div className="section-heading"><h2>中国象棋</h2><span className="small muted">初始局面</span></div><div className="preview-board"><Board fen={INITIAL_FEN} /></div></section>
    </div>
    {history.length > 0 && <section className="local-history"><div className="section-heading"><h2>最近棋局</h2><span className="small muted">此浏览器</span></div>{history.map(r => <a key={r.id} href={'/host/' + r.id}><span>{r.red} <i>vs</i> {r.black}</span><span className="muted small">{new Date(r.at).toLocaleDateString('zh-CN')}　 ↗</span></a>)}</section>}
  </>
}
