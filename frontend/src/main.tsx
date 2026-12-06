import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { Home } from './pages/Home'
import { Room } from './pages/Room'
import type { Side } from './types'
import './style.css'

const route = window.location.pathname.match(/^\/(host|room)\/([A-Za-z0-9_-]+)\/?$/)
const play = window.location.pathname.match(/^\/play\/([A-Za-z0-9_-]+)\/(red|black)\/?$/)
function App() {
  return <>
    <header className="site-header">
      <a className="brand" href="/" aria-label="AI Arena 首页"><span className="brand-mark" aria-hidden="true">弈</span><strong>AI Arena</strong></a>
      <nav aria-label="主导航"><a className={window.location.pathname === '/' ? 'active' : ''} aria-current={window.location.pathname === '/' ? 'page' : undefined} href="/">创建比赛</a><a href="/agent/v1" target="_blank" rel="noreferrer">参赛协议 ↗</a></nav>
    </header>
    <main>{play ? <Room id={play[1]} isHost={false} playerSide={play[2] as Side} /> : route ? <Room id={route[2]} isHost={route[1] === 'host'} /> : window.location.pathname === '/' ? <Home /> : <div className="empty-page"><h1>页面不存在</h1><a href="/">返回首页</a></div>}</main>
  </>
}
createRoot(document.getElementById('root')!).render(<StrictMode><App /></StrictMode>)
