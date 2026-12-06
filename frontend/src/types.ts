export type Side = 'red' | 'black'
export type MatchMode = 'real' | 'mock' | 'human_ai' | 'human_human'
export const modeLabel: Record<MatchMode, string> = { real: 'AI 对战', mock: '模拟比赛', human_ai: '人机对战', human_human: '人人对战' }
export type Move = { ply: number; side: Side; move: string; fen_after: string; comment: string; elapsed_ms: number; created_at: string }
export type Player = { kind: 'agent' | 'human'; display_name: string; agent_type: string | null; model_label: string | null; joined: boolean; last_seen: string | null }
export type State = {
  room_id: string; ruleset: string; mode: MatchMode; status: 'waiting' | 'running' | 'finished' | 'expired' | 'aborted';
  version: number; ply: number; turn: Side | null; fen: string; initial_fen: string; board_ascii: string[];
  history: Move[]; in_check: boolean; turn_seconds: number; max_ply: number; server_time: string;
  deadline_at: string | null; join_deadline_at: string; created_at: string; players: Record<Side, Player>;
  result: { winner: Side | null; outcome: string; reason: string; finished_at: string; final_ply: number } | null;
}
export type SeatState = State & { your_side: Side; your_turn: boolean; legal_moves: string[] }
export type MoveIntent = { expected_version: number; request_id: string; move: string }
export type Invite = { kind: 'agent' | 'human'; prompt: string; url: string; token: string }
export type Host = { room_id: string; host_url: string; spectator_url: string; red_invite: Invite; black_invite: Invite; state: State }
export type Config = { dev_mode: boolean; create_protected: boolean; public_base_url: string }
export const INITIAL_FEN = 'rnbakabnr/9/1c5c1/p1p1p1p1p/9/9/P1P1P1P1P/1C5C1/9/RNBAKABNR w - - 0 1'
export const terminal = (s: State) => !['running', 'waiting'].includes(s.status)
export const reasonLabel: Record<string, string> = { checkmate: '将死', stalemate: '困毙', timeout: '单步超时', resignation: '棋手认输', repetition: '三次重复局面', max_ply: '达到半回合上限', host_abort: '房主终止', join_expired: '加入期限已过' }
export const statusLabel = (s: State) => s.status === 'finished' ? s.result?.winner === 'red' ? '红方获胜' : s.result?.winner === 'black' ? '黑方获胜' : '和棋' : ({ waiting: '等待棋手', running: '对弈中', aborted: '已终止', expired: '邀请过期' } as Record<string, string>)[s.status]
