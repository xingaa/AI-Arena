import sqlite3
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from backend.app.api_models import CreateRoom
from backend.app.config import Settings
from backend.app.main import create_app
from backend.app.services.game import GameService
from .conftest import create, join


def human_path(room, side):
    return room['path'] + '/human/' + side


def human_join(client, room, side, name=None):
    return client.post(human_path(room, side) + '/join', json={
        'token': room[side + '_invite']['token'], 'display_name': name or side,
    })


def move_body(move='b2e2', version=2):
    return {'move': move, 'expected_version': version, 'request_id': str(uuid4())}


@pytest.mark.parametrize('human_side', ['red', 'black'])
def test_human_agent_roles_handoff_and_resign(env, human_side):
    _, client, _, _ = env
    room = create(client, mode='human_ai', human_side=human_side)
    agent_side = 'black' if human_side == 'red' else 'red'
    invite = room[human_side + '_invite']
    assert invite['kind'] == 'human' and f'/play/{room["room_id"]}/{human_side}#token=' in invite['url']
    assert room[agent_side + '_invite']['kind'] == 'agent'
    assert '人机对战' in room[agent_side + '_invite']['prompt']
    assert human_join(client, room, human_side).json()['status'] == 'waiting'
    assert join(client, room, agent_side).json()['status'] == 'running'
    for side, move, version in [('red', 'b2e2', 2), ('black', 'b9c7', 3)]:
        path = human_path(room, side) if side == human_side else room['path']
        headers = {} if side == human_side else room['headers'][side]
        state = client.get(path + '/state', headers=headers).json()
        assert state['your_turn'] and move in state['legal_moves']
        assert client.post(path + '/move', headers=headers, json=move_body(move, version)).json()['accepted']
    result = client.post(human_path(room, human_side) + '/resign').json()
    assert result['result']['winner'] == agent_side
    assert result['result']['reason'] == 'resignation'


def test_two_humans_cookies_legal_moves_replay_and_recovery(env):
    app, client, clock, settings = env
    room = create(client, mode='human_human')
    red = human_path(room, 'red')
    black = human_path(room, 'black')
    response = human_join(client, room, 'red', '<b>红棋手</b>')
    assert response.status_code == 200
    assert 'HttpOnly' in response.headers['set-cookie'] and 'SameSite=strict' in response.headers['set-cookie']
    assert f'Path={red}' in response.headers['set-cookie']
    assert human_join(client, room, 'black').status_code == 200
    state = client.get(red + '/state').json()
    assert all(p['kind'] == 'human' and p['agent_type'] == 'human' for p in state['players'].values())
    assert client.get(black + '/state').json()['legal_moves'] == []
    bad = client.post(red + '/move', json=move_body('a0a5'))
    assert bad.status_code == 422
    assert client.get(red + '/state').json()['deadline_at'] == state['deadline_at']
    intent = move_body()
    assert client.post(black + '/move', json=intent).status_code == 409
    accepted = client.post(red + '/move', json=intent).json()
    assert accepted['accepted_ply'] == 1
    assert client.post(red + '/move', json=intent).json()['accepted_ply'] == 1
    assert human_join(client, room, 'red', '不能覆盖原名').json()['players']['red']['display_name'] == '<b>红棋手</b>'
    assert client.post(black + '/move', json=move_body('b9c7', 2)).status_code == 409
    assert client.post(black + '/move', json=move_body('b9c7', 3)).json()['accepted_ply'] == 2
    saved = client.get(red + '/state').json()
    with TestClient(create_app(settings, clock), base_url='http://localhost:8000',
                    headers={'Origin': 'http://localhost:8000'}) as restored:
        restored.cookies.update(client.cookies)
        state = restored.get(red + '/state').json()
        assert (state['fen'], state['deadline_at'], state['history']) == (saved['fen'], saved['deadline_at'], saved['history'])
        assert restored.post(red + '/resign').json()['result']['winner'] == 'black'
    exported = client.get(room['path'] + '/export')
    assert len(exported.json()['history']) == 2
    assert all(room[s + '_invite']['token'] not in exported.text for s in ('red', 'black'))


def test_human_seat_cannot_use_agent_routes_or_cross_seats(env):
    _, client, _, _ = env
    room = create(client, mode='human_ai')
    path = human_path(room, 'red')
    # No cookie, even though the host possesses its own management session.
    assert client.get(path + '/state').status_code == 401
    assert client.post(path + '/move', json=move_body()).status_code == 401
    assert join(client, room, 'red').status_code == 403
    assert human_join(client, room, 'black').status_code == 403
    wrong_side = client.post(human_path(room, 'black') + '/join', json={
        'token': room['red_invite']['token'], 'display_name': 'wrong',
    })
    assert wrong_side.status_code == 403
    assert human_join(client, room, 'red').status_code == 200
    assert client.get(room['path'] + '/state', headers=room['headers']['red']).status_code == 403
    assert client.get(room['path'] + '/wait?after_version=0&timeout=0', headers=room['headers']['red']).status_code == 403
    assert client.post(room['path'] + '/move', headers=room['headers']['red'], json=move_body()).status_code == 403
    assert client.post(room['path'] + '/resign', headers=room['headers']['red']).status_code == 403
    another = create(client, mode='human_human')
    assert client.post(human_path(another, 'red') + '/join', json={
        'token': room['red_invite']['token'], 'display_name': 'cross-room',
    }).status_code == 401
    # Even a manually forged cookie name cannot change the bound room/side.
    cookie = {'Cookie': f'arena_player_{another["room_id"]}_red={room["red_invite"]["token"]}'}
    assert client.get(human_path(another, 'red') + '/state', headers=cookie).status_code == 401
    cookie = {'Cookie': f'arena_player_{room["room_id"]}_black={room["red_invite"]["token"]}'}
    assert client.get(human_path(room, 'black') + '/state', headers=cookie).status_code == 403


def test_human_csrf_cookie_isolation_and_expiry(env):
    app, client, clock, _ = env
    room = create(client, mode='human_human', turn_seconds=60)
    path = human_path(room, 'red')
    body = {'token': room['red_invite']['token'], 'display_name': '红方'}
    assert client.post(path + '/join', json=body, headers={'Origin': 'https://evil.test'}).status_code == 403
    assert human_join(client, room, 'red').status_code == 200
    assert human_join(client, room, 'black').status_code == 200
    assert client.post(path + '/move', json=move_body(), headers={'Origin': 'https://evil.test'}).status_code == 403
    assert client.post(path + '/resign', headers={'Origin': 'https://evil.test'}).status_code == 403
    with TestClient(app, base_url='http://localhost:8000', headers={'Origin': 'http://localhost:8000'}) as spectator:
        assert spectator.get(room['path'] + '/public').status_code == 200
        assert spectator.get(path + '/state').status_code == 401
        assert spectator.post(path + '/move', json=move_body()).status_code == 401
    clock.now += 60
    ended = client.post(path + '/move', json=move_body())
    assert ended.status_code == 409
    assert client.get(path + '/state').json()['result']['winner'] == 'black'
    resumed = human_join(client, room, 'red').json()
    assert resumed['status'] == 'finished' and resumed['ply'] == 0


@pytest.mark.parametrize('mode', ['human_ai', 'human_human'])
def test_production_human_modes_and_secure_cookie(tmp_path, mode):
    settings = Settings(database_path=str(tmp_path/'prod.sqlite3'), public_base_url='https://arena.test',
                        app_secret='s'*40, host_create_secret='h'*24)
    with TestClient(create_app(settings), base_url='https://arena.test', headers={'Origin': 'https://arena.test'}) as client:
        assert client.post('/api/v1/rooms', json={'mode': mode}).status_code == 401
        assert client.post('/api/v1/host/login', json={'secret': settings.host_create_secret}).status_code == 200
        room = create(client, mode=mode)
        response = human_join(client, room, 'red')
        assert response.status_code == 200
        assert 'Secure' in response.headers['set-cookie'] and 'HttpOnly' in response.headers['set-cookie']
        assert client.post('/api/v1/rooms', json={'mode': 'mock'}).status_code == 422


def test_v1_migration_preserves_agent_room_history_and_credentials(tmp_path):
    settings = Settings(database_path=str(tmp_path/'old.sqlite3'), app_secret='s'*40, dev_mode=True)
    service = GameService(settings, clock=lambda: 1000)
    room, host = service.create(CreateRoom().model_dump())
    for side in ('red', 'black'):
        service.join(room['room_id'], room[side + '_invite']['token'], {'display_name': side})
    service.move(room['room_id'], room['red_invite']['token'], {**move_body(), 'comment': ''})
    before = service.read(room['room_id'], host, 'host')
    # The previous schema has exactly these tables without the new seat column.
    with sqlite3.connect(settings.database_path) as db:
        db.execute('ALTER TABLE seats DROP COLUMN player_kind')
        db.execute('PRAGMA user_version=1')
    restarted = GameService(settings, clock=lambda: 1000)
    assert restarted.read(room['room_id'], host, 'host') == before
    with sqlite3.connect(settings.database_path) as db:
        assert db.execute('PRAGMA user_version').fetchone()[0] == 2
    human = restarted.create(CreateRoom(mode='human_ai').model_dump())[0]
    assert human['red_invite']['kind'] == 'human'
