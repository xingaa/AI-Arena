import hashlib
import hmac
import json
import secrets
import time
from datetime import datetime, timezone

from ..db.store import ArenaError, Store
from ..domain.rules import INITIAL_FEN, RulesAdapter, other


def iso(value):
    return datetime.fromtimestamp(value, timezone.utc).isoformat().replace('+00:00', 'Z') if value is not None else None


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


class GameService:
    def __init__(self, settings, clock=time.time):
        self.settings, self.clock = settings, clock
        self.store = Store(settings.database_path)

    def token(self, room, role):
        return hmac.new(self.settings.app_secret.encode(), f'arena-v1:{role}:{room}'.encode(), hashlib.sha256).hexdigest()

    def room(self, db, room_id):
        row = db.execute('SELECT * FROM rooms WHERE id=?', (room_id,)).fetchone()
        if row is None:
            raise ArenaError('ROOM_NOT_FOUND', '房间不存在。', 404)
        return dict(row)

    def save(self, db, room):
        db.execute('UPDATE rooms SET ' + ','.join(f'{k}=?' for k in room if k != 'id') + ' WHERE id=?',
                   [v for k, v in room.items() if k != 'id'] + [room['id']])

    def finish(self, room, reason, winner=None, outcome='win'):
        now = self.clock()
        room.update(status='aborted' if outcome == 'aborted' else 'expired' if outcome == 'expired' else 'finished',
                    turn=None, deadline_at=None, finished_at=now, updated_at=now)
        room['result_json'] = json.dumps(dict(winner=winner, outcome=outcome, reason=reason,
                                             finished_at=iso(now), final_ply=room['ply']))

    def settle(self, db, room):
        if room['status'] == 'waiting' and self.clock() >= room['join_deadline_at']:
            self.finish(room, 'join_expired', outcome='expired')
        elif room['status'] == 'running' and self.clock() >= room['deadline_at']:
            self.finish(room, 'timeout', other(room['turn']))
        else:
            return False
        room['version'] += 1
        self.save(db, room)
        return True

    def seat(self, db, room_id, token, joined=False, kind='agent', expected_side=None):
        hashed = digest(token or '')
        rows = db.execute('SELECT * FROM seats WHERE room_id=?', (room_id,)).fetchall()
        seat = next((dict(s) for s in rows if hmac.compare_digest(s['token_hash'], hashed)), None)
        if seat is None:
            raise ArenaError('UNAUTHORIZED', '席位凭证无效。', 401)
        if seat['player_kind'] != kind or (expected_side is not None and seat['side'] != expected_side):
            raise ArenaError('FORBIDDEN', '该凭证不属于此类棋手或此阵营。', 403)
        if joined and seat['joined_at'] is None:
            raise ArenaError('NOT_JOINED', '请先 POST join。')
        db.execute('UPDATE seats SET last_seen_at=? WHERE room_id=? AND side=?', (self.clock(), room_id, seat['side']))
        return seat

    def host(self, db, room_id, token):
        row = db.execute('SELECT * FROM host_sessions WHERE session_hash=? AND room_id=?', (digest(token or ''), room_id)).fetchone()
        if not row or self.clock() >= row['expires_at']:
            raise ArenaError('UNAUTHORIZED', '房主会话不存在或已过期；不能无凭证恢复管理。', 401)

    def snapshot(self, db, room, side=None):
        board = RulesAdapter.from_fen(room['current_fen'])
        yours = room['status'] == 'running' and room['turn'] == side
        players = {}
        for row in db.execute('SELECT side,display_name,player_kind,agent_type,model_label,joined_at,last_seen_at FROM seats WHERE room_id=?', (room['id'],)):
            players[row['side']] = dict(kind=row['player_kind'], display_name=row['display_name'], agent_type=row['agent_type'],
                                        model_label=row['model_label'], joined=row['joined_at'] is not None,
                                        last_seen=iso(row['last_seen_at']))
        history = []
        for row in db.execute('SELECT ply,side,move,fen_after,comment,elapsed_ms,created_at FROM moves WHERE room_id=? ORDER BY ply', (room['id'],)):
            item = dict(row)
            item['created_at'] = iso(item['created_at'])
            history.append(item)
        out = dict(protocol_version='1', ruleset=room['ruleset'], room_id=room['id'], mode=room['mode'],
                   status=room['status'], version=room['version'], ply=room['ply'], turn=room['turn'],
                   fen=room['current_fen'], initial_fen=room['initial_fen'], board_ascii=board.ascii(),
                   history=history, in_check=board.in_check() if room['status'] in ('running', 'finished') else False,
                   turn_seconds=room['turn_seconds'], max_ply=room['max_ply'], server_time=iso(self.clock()),
                   deadline_at=iso(room['deadline_at']), join_deadline_at=iso(room['join_deadline_at']),
                   created_at=iso(room['created_at']), result=json.loads(room['result_json']) if room['result_json'] else None,
                   players=players)
        if side:
            out.update(your_side=side, your_turn=yours, legal_moves=board.legal_moves() if yours else [])
        return out

    def invitations(self, db, room):
        from ..agent_docs.protocol import invite_prompt
        base = self.settings.public_base_url
        out = dict(room_id=room['id'], status=room['status'], spectator_url=f"{base}/room/{room['id']}",
                   host_url=f"{base}/host/{room['id']}", join_deadline_at=iso(room['join_deadline_at']))
        kinds = {row['side']: row['player_kind'] for row in db.execute('SELECT side,player_kind FROM seats WHERE room_id=?', (room['id'],))}
        for side in ('red', 'black'):
            token = self.token(room['id'], side)
            human = kinds[side] == 'human'
            url = f"{base}/play/{room['id']}/{side}#token={token}" if human else f"{base}/agent/v1#room={room['id']}&token={token}"
            label = '红方' if side == 'red' else '黑方'
            prompt = f'邀请你执{label}参加中国象棋对局。请在浏览器打开专属链接并点击加入：\n{url}\n此链接包含私有席位凭证，请勿转发给观众。' if human else invite_prompt(base, room['id'], token, side, room['mode'])
            out[f'{side}_invite'] = dict(kind=kinds[side], url=url,
                                        room_id=room['id'], token=token,
                                        prompt=prompt)
        return out

    def create(self, data):
        with self.store.transaction() as db:
            # Reclaim expired active slots before checking the deployment cap.
            for row in db.execute("SELECT * FROM rooms WHERE status IN ('waiting','running')").fetchall():
                self.settle(db, dict(row))
            count = db.execute("SELECT COUNT(*) FROM rooms WHERE status IN ('waiting','running')").fetchone()[0]
            if count >= self.settings.max_active_rooms:
                raise ArenaError('RATE_LIMITED', '当前活动房间已达上限。', 429, retryable=True)
            now, room_id, host_token = self.clock(), secrets.token_urlsafe(16), secrets.token_urlsafe(32)
            room = dict(id=room_id, status='waiting', ruleset='arena-xq-v1', mode=data['mode'],
                        initial_fen=INITIAL_FEN, current_fen=INITIAL_FEN, turn=None, version=0, ply=0,
                        turn_seconds=data['turn_seconds'], max_ply=data['max_ply'], join_deadline_at=now + 1800,
                        deadline_at=None, result_json=None, created_at=now, updated_at=now, finished_at=None)
            db.execute('INSERT INTO rooms (' + ','.join(room) + ') VALUES (' + ','.join('?' for _ in room) + ')', list(room.values()))
            for side in ('red', 'black'):
                human = data['mode'] == 'human_human' or (data['mode'] == 'human_ai' and data.get('human_side', 'red') == side)
                db.execute('INSERT INTO seats (room_id,side,token_hash,display_name,player_kind) VALUES (?,?,?,?,?)',
                           (room_id, side, digest(self.token(room_id, side)), data[f'{side}_name'], 'human' if human else 'agent'))
            db.execute('INSERT INTO host_sessions VALUES (?,?,?,?)', (digest(host_token), room_id, now, now + 30 * 86400))
            return self.invitations(db, room), host_token

    def read(self, room_id, token=None, role='public', expected_side=None):
        if role == 'public':
            # Observers use concurrent WAL snapshots. Only an actual expiration
            # upgrades to a write transaction, after releasing the read view.
            with self.store.read_transaction() as db:
                room = self.room(db, room_id)
                due = ((room['status'] == 'waiting' and self.clock() >= room['join_deadline_at']) or
                       (room['status'] == 'running' and self.clock() >= room['deadline_at']))
                if not due:
                    return self.snapshot(db, room)
        with self.store.transaction() as db:
            room = self.room(db, room_id)
            side = None
            if role in ('seat', 'human'):
                side = self.seat(db, room_id, token, joined=True, kind='human' if role == 'human' else 'agent', expected_side=expected_side)['side']
            elif role == 'host':
                self.host(db, room_id, token)
            self.settle(db, room)
            state = self.snapshot(db, room, side)
            return {**self.invitations(db, room), 'state': state} if role == 'host' else state

    def join(self, room_id, token, identity, kind='agent', expected_side=None):
        with self.store.transaction() as db:
            room = self.room(db, room_id)
            seat = self.seat(db, room_id, token, kind=kind, expected_side=expected_side)
            self.settle(db, room)
            if seat['joined_at'] is not None:
                return self.snapshot(db, room, seat['side'])
            if room['status'] != 'waiting':
                raise ArenaError('ROOM_EXPIRED' if room['status'] == 'expired' else 'GAME_ENDED', '邀请已失效。', 410, room['version'])
            if identity.get('agent_type') == 'mock' and room['mode'] != 'mock':
                raise ArenaError('FORBIDDEN', '模拟棋手只允许加入模拟房间。', 403)
            if kind == 'human':
                identity = dict(display_name=identity['display_name'], agent_type='human', model_label=None)
            now = self.clock()
            db.execute('UPDATE seats SET display_name=?,agent_type=?,model_label=?,joined_at=?,last_seen_at=? WHERE room_id=? AND side=?',
                       (identity['display_name'], identity.get('agent_type'), identity.get('model_label'), now, now, room_id, seat['side']))
            joined = db.execute('SELECT COUNT(*) FROM seats WHERE room_id=? AND joined_at IS NOT NULL', (room_id,)).fetchone()[0]
            if joined == 2:
                room.update(status='running', turn='red', deadline_at=now + room['turn_seconds'])
            room.update(version=room['version'] + 1, updated_at=now)
            self.save(db, room)
            return self.snapshot(db, room, seat['side'])

    def require_running(self, room):
        if room['status'] != 'running':
            code = 'NOT_STARTED' if room['status'] == 'waiting' else 'ROOM_EXPIRED' if room['status'] == 'expired' else 'GAME_ENDED'
            raise ArenaError(code, '比赛尚未开始或已经结束。', 409, room['version'])

    def move(self, room_id, token, data, kind='agent', expected_side=None):
        payload_hash = digest(json.dumps(data, sort_keys=True, ensure_ascii=False))
        with self.store.transaction() as db:
            room = self.room(db, room_id)
            seat = self.seat(db, room_id, token, joined=True, kind=kind, expected_side=expected_side)
            side = seat['side']
            accepted = db.execute('SELECT * FROM accepted_requests WHERE room_id=? AND side=? AND request_id=?', (room_id, side, data['request_id'])).fetchone()
            if accepted:
                if accepted['payload_hash'] != payload_hash:
                    raise ArenaError('REQUEST_ID_REUSED', '同一请求 ID 的内容不能变化。', 409, room['version'])
                self.settle(db, room)
                return dict(accepted=True, accepted_ply=accepted['accepted_ply'], accepted_version=accepted['accepted_version'], state=self.snapshot(db, room, side))
            self.settle(db, room)
            self.require_running(room)
            if data['expected_version'] != room['version']:
                raise ArenaError('STALE_VERSION', '局面已更新，请重新读取 state。', 409, room['version'], True)
            if room['turn'] != side:
                raise ArenaError('NOT_YOUR_TURN', '当前不是你的回合。', 409, room['version'], True)
            board = RulesAdapter.from_fen(room['current_fen'])
            if data['move'] not in board.legal_moves():
                raise ArenaError('ILLEGAL_MOVE', '该走法不合法，请重新读取状态。', 422, room['version'], True)
            board = board.pushed(data['move'])
            now = self.clock()
            elapsed = max(0, round((now - (room['deadline_at'] - room['turn_seconds'])) * 1000))
            room.update(ply=room['ply'] + 1, version=room['version'] + 1, current_fen=board.fen(),
                        turn=board.turn, deadline_at=now + room['turn_seconds'], updated_at=now)
            db.execute('INSERT INTO moves VALUES (?,?,?,?,?,?,?,?,?,?)',
                       (room_id, room['ply'], side, data['move'], board.fen(), board.position_key(), data['comment'], elapsed, now, data['request_id']))
            repeats = db.execute('SELECT COUNT(*) FROM moves WHERE room_id=? AND position_key=?', (room_id, board.position_key())).fetchone()[0]
            repeats += RulesAdapter.from_fen(room['initial_fen']).position_key() == board.position_key()
            if not board.legal_moves():
                self.finish(room, 'checkmate' if board.in_check() else 'stalemate', side)
            elif repeats >= 3:
                self.finish(room, 'repetition', outcome='draw')
            elif room['ply'] >= room['max_ply']:
                self.finish(room, 'max_ply', outcome='draw')
            self.save(db, room)
            db.execute('INSERT INTO accepted_requests VALUES (?,?,?,?,?,?)',
                       (room_id, side, data['request_id'], payload_hash, room['ply'], room['version']))
            return dict(accepted=True, accepted_ply=room['ply'], accepted_version=room['version'], state=self.snapshot(db, room, side))

    def end(self, room_id, token, action, kind='agent', expected_side=None):
        with self.store.transaction() as db:
            room = self.room(db, room_id)
            side = None
            if action == 'abort':
                self.host(db, room_id, token)
            else:
                side = self.seat(db, room_id, token, joined=True, kind=kind, expected_side=expected_side)['side']
            self.settle(db, room)
            if room['status'] in ('finished', 'expired', 'aborted'):
                return self.snapshot(db, room, side)
            if action == 'resign':
                self.require_running(room)
                self.finish(room, 'resignation', other(side))
            else:
                self.finish(room, 'host_abort', outcome='aborted')
            room['version'] += 1
            self.save(db, room)
            return self.snapshot(db, room, side)

    def tick(self):
        changed = []
        with self.store.transaction() as db:
            for row in db.execute("SELECT * FROM rooms WHERE status IN ('waiting','running')").fetchall():
                room = dict(row)
                if self.settle(db, room):
                    changed.append(room['id'])
            if self.settings.room_retention_days > 0:
                db.execute('DELETE FROM rooms WHERE finished_at < ?', (self.clock() - self.settings.room_retention_days * 86400,))
        return changed
