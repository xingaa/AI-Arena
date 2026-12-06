from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field

Side = Literal['red', 'black']
MatchMode = Literal['real', 'mock', 'human_ai', 'human_human']
PlayerKind = Literal['agent', 'human']


class StrictModel(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)


class CreateRoom(StrictModel):
    red_name: str = Field(default='红方 AI', min_length=1, max_length=40)
    black_name: str = Field(default='黑方 AI', min_length=1, max_length=40)
    turn_seconds: Literal[60, 180, 300, 600] = 180
    max_ply: Literal[4, 6, 8, 10, 40, 120, 200] = 120
    mode: MatchMode = 'real'
    human_side: Side = 'red'


class Join(StrictModel):
    display_name: str = Field(min_length=1, max_length=40)
    agent_type: str | None = Field(default=None, max_length=80)
    model_label: str | None = Field(default=None, max_length=80)


class HumanJoin(StrictModel):
    token: str = Field(min_length=32, max_length=256)
    display_name: str = Field(min_length=1, max_length=40)


class Move(StrictModel):
    expected_version: int = Field(ge=0, strict=True)
    request_id: UUID
    move: str = Field(pattern=r'^[a-i][0-9][a-i][0-9]$')
    comment: str = Field(default='', max_length=200)


class Login(StrictModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=False)
    secret: str = Field(min_length=1, max_length=256)


Status = Literal['waiting', 'running', 'finished', 'aborted', 'expired']


class PlayerPublic(BaseModel):
    kind: PlayerKind
    display_name: str
    agent_type: str | None
    model_label: str | None
    joined: bool
    last_seen: str | None


class MoveRecord(BaseModel):
    ply: int
    side: Side
    move: str
    fen_after: str
    comment: str
    elapsed_ms: int
    created_at: str


class GameResult(BaseModel):
    winner: Side | None
    outcome: Literal['win', 'draw', 'aborted', 'expired']
    reason: Literal['checkmate', 'stalemate', 'timeout', 'resignation', 'repetition', 'max_ply', 'host_abort', 'join_expired']
    finished_at: str
    final_ply: int


class PublicState(BaseModel):
    protocol_version: Literal['1']
    ruleset: Literal['arena-xq-v1']
    room_id: str
    mode: MatchMode
    status: Status
    version: int
    ply: int
    turn: Side | None
    fen: str
    initial_fen: str
    board_ascii: list[str]
    history: list[MoveRecord]
    in_check: bool
    turn_seconds: int
    max_ply: int
    server_time: str
    deadline_at: str | None
    join_deadline_at: str
    created_at: str
    result: GameResult | None
    players: dict[Side, PlayerPublic]


class SeatState(PublicState):
    your_side: Side
    your_turn: bool
    legal_moves: list[str] = Field(description='Complete legal moves only on your turn; otherwise empty. No move ranking.')


class InviteResponse(BaseModel):
    kind: PlayerKind
    room_id: str
    url: str
    token: str
    prompt: str


class CreateResponse(BaseModel):
    room_id: str
    status: Status
    spectator_url: str
    host_url: str
    join_deadline_at: str
    red_invite: InviteResponse
    black_invite: InviteResponse


class HostResponse(CreateResponse):
    state: PublicState


class MoveResponse(BaseModel):
    accepted: Literal[True]
    accepted_ply: int
    accepted_version: int
    state: SeatState


class ErrorDetail(BaseModel):
    code: str
    message: str
    retryable: bool
    version: int | None


class ErrorResponse(BaseModel):
    error: ErrorDetail
