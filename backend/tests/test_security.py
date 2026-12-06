from fastapi.testclient import TestClient
import pytest
from backend.app.config import Settings
from backend.app.main import create_app
from .conftest import create, join, running
from .test_api import payload


def test_production_fail_closed_and_login(tmp_path):
    with pytest.raises(ValueError):
        Settings().validate()
    settings = Settings(database_path=str(tmp_path/'prod.db'), public_base_url='https://arena.test',
                        app_secret='a'*48, host_create_secret='create-secret-123456', dev_mode=False)
    with TestClient(create_app(settings), base_url='https://arena.test', headers={'Origin': 'https://arena.test'}) as c:
        assert c.post('/api/v1/rooms', json={}).status_code == 401
        assert c.post('/api/v1/host/login', json={'secret':'wrong'}).status_code == 401
        login = c.post('/api/v1/host/login', json={'secret':settings.host_create_secret})
        assert login.status_code == 200
        assert 'HttpOnly' in login.headers['set-cookie'] and 'Secure' in login.headers['set-cookie']
        assert c.post('/api/v1/rooms', json={'mode':'mock'}).status_code == 422
        assert c.post('/api/v1/rooms', json={'max_ply':4}).status_code == 422
        r = create(c)
        assert c.get(r['path']+'/host').status_code == 200
        assert c.get(r['path']+'/host').headers['cache-control'] == 'no-store'
        assert c.post(r['path']+'/abort', headers={'Origin':'https://evil.test'}).status_code == 403
        c.cookies.clear()
        assert c.get(r['path']+'/host', headers=r['headers']['red']).status_code == 401


def test_expired_move_replay_and_deadline_before_boundary(env):
    _, c, clock, _ = env
    r = running(c, turn_seconds=60)
    body = payload()
    clock.now += 59.999
    first = c.post(r['path']+'/move', headers=r['headers']['red'], json=body).json()
    assert first['accepted_ply'] == 1
    clock.now += 60
    replay = c.post(r['path']+'/move', headers=r['headers']['red'], json=body).json()
    assert replay['accepted_ply'] == 1 and replay['accepted_version'] == 3
    assert replay['state']['result']['reason'] == 'timeout'
    assert replay['state']['result']['winner'] == 'red'
    assert replay['state']['ply'] == 1


def test_transaction_rolls_back_on_internal_failure(env, monkeypatch):
    app, c, _, _ = env
    r = running(c)
    service = app.state.game
    original = service.save
    def fail(*args):
        raise RuntimeError('injected commit failure')
    monkeypatch.setattr(service, 'save', fail)
    with pytest.raises(RuntimeError):
        c.post(r['path']+'/move', headers=r['headers']['red'], json=payload())
    monkeypatch.setattr(service, 'save', original)
    state = c.get(r['path']+'/public').json()
    assert state['version'] == 2 and state['ply'] == 0 and state['history'] == []


def test_retention_cascades_and_no_test_api(env):
    app, c, clock, settings = env
    r = running(c)
    c.post(r['path']+'/move', headers=r['headers']['red'], json=payload())
    c.post(r['path']+'/abort')
    settings.room_retention_days = 7
    clock.now += 7*86400 - 1
    app.state.game.tick()
    assert c.get(r['path']+'/public').status_code == 200
    clock.now += 2
    app.state.game.tick()
    assert c.get(r['path']+'/public').status_code == 404
    with app.state.game.store.transaction() as db:
        for table in ('seats','moves','accepted_requests','host_sessions'):
            assert db.execute(f'SELECT count(*) FROM {table} WHERE room_id=?', (r['room_id'],)).fetchone()[0] == 0
    assert c.post('/api/v1/test/position', json={}).status_code == 404
