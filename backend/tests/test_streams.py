from contextlib import ExitStack
import json
import socket
import threading
import time

import httpx
import pytest
import uvicorn

from backend.app.config import Settings
from backend.app.main import create_app
from .conftest import Clock


@pytest.fixture
def server(tmp_path):
    clock = Clock()
    settings = Settings(database_path=str(tmp_path/'network.db'), app_secret='stream-test-secret-'*3,
                        dev_mode=True, create_limit=100, seat_limit=1000, room_retention_days=0)
    app = create_app(settings, clock)
    sock = socket.socket()
    sock.bind(('127.0.0.1', 0))
    port = sock.getsockname()[1]
    settings.public_base_url = f'http://127.0.0.1:{port}'
    instance = uvicorn.Server(uvicorn.Config(app, log_level='error', access_log=False))
    thread = threading.Thread(target=instance.run, kwargs={'sockets':[sock]}, daemon=True)
    thread.start()
    for _ in range(100):
        if instance.started:
            break
        time.sleep(.01)
    assert instance.started
    try:
        with httpx.Client(base_url=settings.public_base_url, headers={'Origin':settings.public_base_url}, trust_env=False, timeout=3) as http:
            yield app, http, clock, settings
    finally:
        instance.should_exit = True
        thread.join(timeout=5)
        sock.close()


def next_snapshot(lines):
    return json.loads(next(line[6:] for line in lines if line.startswith('data: ')))


def test_real_sse_limits_cleanup_and_reconnect(server):
    app, http, clock, settings = server
    settings.sse_ip_limit = 2
    settings.sse_room_limit = 1
    rooms = [http.post('/api/v1/rooms', json={}).json() for _ in range(3)]
    paths = [f"/api/v1/rooms/{r['room_id']}" for r in rooms]
    with ExitStack() as stack:
        one = stack.enter_context(http.stream('GET', paths[0]+'/events'))
        assert one.status_code == 200
        lines = one.iter_lines()
        assert next_snapshot(lines)['version'] == 0
        assert http.get(paths[0]+'/events').status_code == 429  # room cap
        two = stack.enter_context(http.stream('GET', paths[1]+'/events'))
        assert two.status_code == 200
        assert http.get(paths[2]+'/events').status_code == 429  # IP cap
    # TCP close releases quotas. Reconnect ignores stale Last-Event-ID.
    for _ in range(100):
        if not app.state.events.streams_ip:
            break
        time.sleep(.01)
    assert not app.state.events.streams_ip
    with http.stream('GET', paths[0]+'/events', headers={'Last-Event-ID':'999'}) as response:
        lines = response.iter_lines()
        data = next_snapshot(lines)
        assert data['version'] == 0
        assert rooms[0]['red_invite']['token'] not in json.dumps(data)
        # A public GET may settle expiry before the periodic task. SSE must wake.
        clock.now += 1800
        assert http.get(paths[0]+'/public').json()['status'] == 'expired'
        data = next_snapshot(lines)
        # The initial observation may schedule one equivalent snapshot.
        if data['status'] == 'waiting':
            data = next_snapshot(lines)
        assert data['status'] == 'expired'


def test_wait_tcp_disconnect_releases_seat(server):
    app, http, clock, settings = server
    room = http.post('/api/v1/rooms', json={}).json()
    path = f"/api/v1/rooms/{room['room_id']}"
    token = room['red_invite']['token']
    assert http.post(path+'/join', headers={'Authorization':'Bearer '+token}, json={'display_name':'red'}).status_code == 200
    # Send a real wait request, then lose the TCP connection without a response.
    from urllib.parse import urlsplit
    port = urlsplit(settings.public_base_url).port
    connection = socket.create_connection(('127.0.0.1', port), timeout=3)
    connection.sendall((f'GET {path}/wait?after_version=1&timeout=20 HTTP/1.1\r\n'
                        f'Host: 127.0.0.1:{port}\r\nAuthorization: Bearer {token}\r\n\r\n').encode())
    for _ in range(100):
        if app.state.events.waiting:
            break
        time.sleep(.01)
    assert app.state.events.waiting
    connection.close()
    for _ in range(150):
        if not app.state.events.waiting:
            break
        time.sleep(.01)
    assert not app.state.events.waiting
    response = http.get(path+'/wait?after_version=1&timeout=0', headers={'Authorization':'Bearer '+token})
    assert response.status_code == 200
