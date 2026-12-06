import asyncio
from concurrent.futures import ThreadPoolExecutor
import json
import time
import uuid
import httpx
import pytest
from fastapi.testclient import TestClient
from backend.app.main import create_app
from backend.app.domain.rules import RulesAdapter
from .conftest import create, join, running
from .test_rules import position


def payload(move='b2e2', version=2):
    return dict(move=move, expected_version=version, request_id=str(uuid.uuid4()))


def test_create_join_and_two_moves(env):
    app, c, clock, _ = env
    r = create(c)
    assert r['red_invite']['token'] != r['black_invite']['token']
    assert len(r['red_invite']['token']) >= 64
    assert c.get('/agent/v1').status_code == 200
    assert c.get('/openapi.json').status_code == 200
    assert c.get(r['path'] + '/public').json()['version'] == 0
    assert join(c, r, 'red').json()['status'] == 'waiting'
    state = join(c, r, 'black').json()
    assert state['status'] == 'running' and state['turn'] == 'red' and state['version'] == 2
    deadline = state['deadline_at']
    assert join(c, r, 'black').json()['deadline_at'] == deadline
    a = c.post(r['path'] + '/move', headers=r['headers']['red'], json=payload()).json()
    b = c.post(r['path'] + '/move', headers=r['headers']['black'], json=payload('b9c7', 3)).json()
    assert a['accepted_ply'] == 1 and b['state']['ply'] == 2
    assert b['state']['turn'] == 'red' and len(b['state']['history']) == 2
    public = c.get(r['path'] + '/public').text
    assert all(r[s + '_invite']['token'] not in public for s in ('red', 'black'))
    assert 'legal_moves' not in public and 'token_hash' not in public
    assert 'HttpOnly' in c.get(r['path'] + '/host').request.headers.get('cookie', '') or c.get(r['path'] + '/host').status_code == 200


def test_permissions_invalid_and_immutable_state(env):
    _, c, _, _ = env
    r = create(c)
    assert c.get(r['path'] + '/state', headers=r['headers']['red']).json()['error']['code'] == 'NOT_JOINED'
    join(c, r, 'red'); join(c, r, 'black')
    other = create(c)
    for headers in ({}, other['headers']['red']):
        assert c.post(r['path'] + '/move', headers=headers, json=payload()).status_code == 401
    assert c.post(r['path'] + '/move', headers=r['headers']['black'], json=payload()).json()['error']['code'] == 'NOT_YOUR_TURN'
    assert c.post(r['path'] + '/move', headers=r['headers']['red'], json=payload('a0a9')).status_code == 422
    assert c.get(r['path'] + '/public').json()['version'] == 2
    assert c.post('/api/v1/rooms', json={}, headers={'Origin': 'https://evil.test'}).status_code == 403
    assert c.post(r['path'] + '/join', headers=r['headers']['red'], json={'display_name': 'bad', 'side': 'black'}).status_code == 422


def test_idempotence_concurrency_and_reused_id(env):
    _, c, _, _ = env
    r = running(c)
    body = payload()
    def send(data):
        return c.post(r['path'] + '/move', headers=r['headers']['red'], json=data)
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(send, [body, body]))
    assert [x.status_code for x in results] == [200, 200]
    assert all(x.json()['accepted_ply'] == 1 for x in results)
    assert send({**body, 'comment': 'different'}).json()['error']['code'] == 'REQUEST_ID_REUSED'
    assert c.get(r['path'] + '/public').json()['ply'] == 1
    r = running(c)
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(send, [payload(), payload('h2e2')]))
    assert sorted(x.status_code for x in results) == [200, 409]


def test_clock_boundaries_and_restart(env):
    app, c, clock, settings = env
    r = running(c, turn_seconds=60)
    before = c.get(r['path'] + '/state', headers=r['headers']['red']).json()
    restored = create_app(settings, clock)
    with TestClient(restored) as second:
        again = second.get(r['path'] + '/state', headers=r['headers']['red']).json()
        assert again['deadline_at'] == before['deadline_at']
        clock.now += 60
        late = second.post(r['path'] + '/move', headers=r['headers']['red'], json=payload())
        assert late.json()['error']['code'] == 'GAME_ENDED'
        state = second.get(r['path'] + '/public').json()
        assert state['result']['reason'] == 'timeout' and state['result']['winner'] == 'black'
        assert state['version'] == 3
        assert second.get(r['path'] + '/public').json()['version'] == 3
    waiting = create(c)
    clock.now += 1800
    assert join(c, waiting, 'red').status_code == 410
    assert c.get(waiting['path'] + '/public').json()['status'] == 'expired'


def test_repetition_abort_resign_and_max_ply(env):
    _, c, _, _ = env
    r = running(c)
    sequence = ['b0c2', 'b9c7', 'c2b0', 'c7b9'] * 2
    for i, move in enumerate(sequence):
        state = c.post(r['path'] + '/move', headers=r['headers']['red' if i % 2 == 0 else 'black'], json=payload(move, i+2)).json()['state']
    assert state['result']['reason'] == 'repetition' and state['ply'] == 8
    r = running(c, max_ply=4)
    for i, move in enumerate(sequence[:4]):
        state = c.post(r['path'] + '/move', headers=r['headers']['red' if i % 2 == 0 else 'black'], json=payload(move, i+2)).json()['state']
    assert state['result']['reason'] == 'max_ply'
    assert c.post(r['path'] + '/abort').json()['result']['reason'] == 'max_ply'
    r = running(c)
    assert c.post(r['path'] + '/resign', headers=r['headers']['red']).json()['result']['winner'] == 'black'
    r = create(c)
    assert c.post(r['path'] + '/abort').json()['status'] == 'aborted'
    assert join(c, r, 'red').status_code == 410


@pytest.mark.parametrize('kind', ['checkmate', 'stalemate'])
def test_end_priority_test_only_fixture(env, kind):
    app, c, _, _ = env
    r = running(c, max_ply=4)
    # Fixed positions are injected only in test code, never exposed by an API.
    pieces = {'e0': 'K', 'e9': 'k', 'e5': 'P', 'd8': 'R', 'f8': 'R'}
    pieces['e7' if kind == 'checkmate' else 'a7'] = 'R'
    board = position(pieces)
    with app.state.game.store.transaction() as db:
        db.execute('UPDATE rooms SET initial_fen=?,current_fen=?,ply=3 WHERE id=?', (board.fen(), board.fen(), r['room_id']))
    move = 'e7e8' if kind == 'checkmate' else 'a7a8'
    state = c.post(r['path'] + '/move', headers=r['headers']['red'], json=payload(move)).json()['state']
    assert state['result']['reason'] == kind and state['result']['winner'] == 'red'


async def test_wait_change_timeout_duplicate_and_terminal(env):
    app, c, _, _ = env
    r = running(c)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://localhost:8000') as ac:
        start = time.monotonic()
        unchanged = await ac.get(r['path'] + '/wait?after_version=2&timeout=0.05', headers=r['headers']['black'])
        assert unchanged.json()['version'] == 2 and time.monotonic() - start >= 0.04
        pending = asyncio.create_task(ac.get(r['path'] + '/wait?after_version=2&timeout=2', headers=r['headers']['black']))
        await asyncio.sleep(0.05)
        duplicate = await ac.get(r['path'] + '/wait?after_version=2&timeout=1', headers=r['headers']['black'])
        assert duplicate.status_code == 429
        await ac.post(r['path'] + '/move', headers=r['headers']['red'], json=payload())
        state = (await pending).json()
        assert state['your_turn'] and state['version'] == 3
        c.post(r['path'] + '/abort')
        assert (await ac.get(r['path'] + '/wait?after_version=4&timeout=20', headers=r['headers']['black'])).json()['status'] == 'aborted'


def test_input_limits_xss_host_loss_and_mock_restriction(env):
    app, c, _, _ = env
    r = create(c)
    malicious = '<img src=x onerror=alert(1)>'
    assert c.post(r['path'] + '/join', headers=r['headers']['red'], json={'display_name': malicious}).status_code == 200
    join(c, r, 'black')
    assert c.post(r['path'] + '/move', headers=r['headers']['red'], json={**payload(), 'comment': malicious}).status_code == 200
    assert c.get(r['path'] + '/public').json()['history'][0]['comment'] == malicious
    assert c.post(r['path'] + '/move', headers=r['headers']['red'], json={**payload(), 'comment': 'a' * 201}).status_code == 422
    assert c.post('/api/v1/rooms', content='x' * 16385).status_code == 413
    c.cookies.clear()
    assert c.get(r['path'] + '/host').status_code == 401
    assert join(c, r, 'red').json()['players']['red']['display_name'] == malicious
    new = create(c)
    assert c.post(new['path'] + '/join', headers=new['headers']['red'], json={'display_name': 'mock', 'agent_type': 'mock'}).status_code == 403


def test_rate_and_capacity(env):
    _, c, _, settings = env
    settings.max_active_rooms = 1
    r = create(c)
    assert c.post('/api/v1/rooms', json={}).status_code == 429
    settings.seat_limit = 1
    assert join(c, r, 'red').status_code == 200
    response = join(c, r, 'red')
    assert response.status_code == 429 and response.headers['retry-after']


def test_persist_history_and_idempotence_after_restart(env):
    _, c, clock, settings = env
    r = running(c)
    body = payload()
    first = c.post(r['path'] + '/move', headers=r['headers']['red'], json=body).json()
    with TestClient(create_app(settings, clock)) as second:
        replay = second.post(r['path'] + '/move', headers=r['headers']['red'], json=body).json()
        assert replay == first
        assert second.post(r['path'] + '/join', headers=r['headers']['black'], json={'display_name': 'changed'}).json()['players']['black']['display_name'] == 'black'
