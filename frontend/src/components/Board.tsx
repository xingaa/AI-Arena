import type { Side } from '../types'
const labels: Record<string, string> = { K: '帅', A: '仕', B: '相', N: '马', R: '车', C: '炮', P: '兵', k: '将', a: '士', b: '象', n: '马', r: '车', c: '砲', p: '卒' }

export function Board({ fen, lastMove, check = false, orientation = 'red', selected, legalMoves = [], onSquare, interactive = false }: {
  fen: string; lastMove?: string; check?: boolean; orientation?: Side; selected?: string | null;
  legalMoves?: string[]; onSquare?: (square: string) => void; interactive?: boolean;
}) {
  const mark = (sq: string) => ({ x: 48 + (orientation === 'black' ? 8 - (sq.charCodeAt(0) - 97) : sq.charCodeAt(0) - 97) * 56,
    y: 48 + (orientation === 'black' ? Number(sq[1]) : 9 - Number(sq[1])) * 56 })
  const pieces: { p: string; x: number; y: number; sq: string }[] = []
  fen.split(' ')[0].split('/').forEach((row, y) => {
    let x = 0
    for (const p of row) {
      if (/\d/.test(p)) x += Number(p)
      else { const sq = String.fromCharCode(97 + x) + (9 - y); pieces.push({ p, ...mark(sq), sq }); x++ }
    }
  })
  const starts = new Set(legalMoves.map(move => move.slice(0, 2)))
  const targets = new Set(selected ? legalMoves.filter(move => move.startsWith(selected)).map(move => move.slice(2)) : [])
  return <svg viewBox="0 0 544 600" className="board" role={onSquare ? 'group' : 'img'} aria-label={`中国象棋棋盘，${orientation === 'red' ? '红下黑上' : '黑下红上'}，${pieces.length} 枚棋子${check ? '，将军' : ''}`}>
    <rect width="544" height="600" rx="8" fill="#faf5e9" />
    <rect x="36" y="36" width="472" height="528" fill="none" stroke="#b3a48a" strokeWidth="1.5" />
    <g stroke="#b5a68c" strokeWidth="1.1">
      {Array.from({ length: 10 }, (_, y) => <line key={`h${y}`} x1="48" x2="496" y1={48 + y * 56} y2={48 + y * 56} />)}
      {Array.from({ length: 9 }, (_, x) => <g key={`v${x}`}><line x1={48 + x * 56} x2={48 + x * 56} y1="48" y2={x === 0 || x === 8 ? 552 : 272} />{x > 0 && x < 8 && <line x1={48 + x * 56} x2={48 + x * 56} y1="328" y2="552" />}</g>)}
      <path d="M216 48L328 160M328 48L216 160M216 440L328 552M328 440L216 552" />
      {[2, 7].flatMap(y => [1, 7].map(x => [x, y])).concat([3, 6].flatMap(y => [0, 2, 4, 6, 8].map(x => [x, y]))).map(([x, y]) => <g key={`${x}-${y}`} transform={`translate(${48 + x * 56},${48 + y * 56})`}>{x > 0 && <path d="M-5 -13V-5H-13M-5 13V5H-13" fill="none" />}{x < 8 && <path d="M5 -13V-5H13M5 13V5H13" fill="none" />}</g>)}
    </g>
    <g className="river" fill="#8b7b60" fontSize="28" textAnchor="middle"><text x="160" y="310">楚 河</text><text x="384" y="310">汉 界</text></g>
    <g fontFamily="monospace" fontSize="11" textAnchor="middle" fill="#81745e">
      {Array.from({ length: 9 }, (_, i) => <text key={i} x={48 + i * 56} y="583">{String.fromCharCode(97 + (orientation === 'black' ? 8 - i : i))}</text>)}
      {Array.from({ length: 10 }, (_, i) => <text key={i} x="20" y={52 + i * 56}>{orientation === 'black' ? i : 9 - i}</text>)}
    </g>
    {lastMove && [lastMove.slice(0, 2), lastMove.slice(2)].map((sq, i) => <rect key={i} {...{ x: mark(sq).x - 25, y: mark(sq).y - 25 }} width="50" height="50" rx="5" fill="#a34b35" fillOpacity={i ? '.23' : '.12'} stroke="#a34b35" strokeWidth="2" strokeDasharray={i ? undefined : '4 3'} />)}
    {pieces.map(({ p, x, y, sq }) => <g key={sq} transform={`translate(${x},${y})`} data-square={sq}>
      <title>{p === p.toUpperCase() ? '红' : '黑'}{labels[p]} {sq}</title>
      <circle r="23" fill="#fffdf7" stroke="#c8b99b" strokeWidth="1.5" />
      <circle r="19" fill="none" stroke={p === p.toUpperCase() ? '#ab3d32' : '#374441'} strokeOpacity=".7" />
      <text y="1" dominantBaseline="central" textAnchor="middle" fontFamily="KaiTi, STKaiti, SimSun, serif" fontWeight="bold" fontSize="27" fill={p === p.toUpperCase() ? '#a4312a' : '#283c35'}>{labels[p]}</text>
    </g>)}
    {selected && <circle {...{ cx: mark(selected).x, cy: mark(selected).y }} r="25" fill="none" stroke="#236c50" strokeWidth="4" />}
    {[...targets].map(sq => <circle key={sq} cx={mark(sq).x} cy={mark(sq).y} r={pieces.some(p => p.sq === sq) ? 25 : 8}
      fill={pieces.some(p => p.sq === sq) ? 'none' : '#236c50'} stroke="#236c50" strokeWidth="3" fillOpacity=".7" />)}
    {onSquare && Array.from({ length: 90 }, (_, i) => {
      const sq = String.fromCharCode(97 + i % 9) + Math.floor(i / 9)
      const piece = pieces.find(p => p.sq === sq)?.p
      const enabled = interactive && (starts.has(sq) || targets.has(sq))
      const label = piece ? `${piece === piece.toUpperCase() ? '红' : '黑'}${labels[piece]}` : '空位'
      return <g key={sq} role="button" aria-label={`棋位 ${sq} ${label}`} aria-disabled={!enabled}
        aria-pressed={selected === sq} tabIndex={enabled ? 0 : -1} className="board-square" data-target-square={sq}
        onClick={() => { if (enabled) onSquare(sq) }} onKeyDown={e => { if (enabled && ['Enter', ' '].includes(e.key)) { e.preventDefault(); onSquare(sq) } }}>
        <rect x={mark(sq).x - 26} y={mark(sq).y - 26} width="52" height="52" rx="5" fill="transparent" />
      </g>
    })}
  </svg>
}
