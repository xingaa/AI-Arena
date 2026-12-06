import pytest
from fastapi.testclient import TestClient
from backend.app.config import Settings
from backend.app.main import create_app


class Clock:
    def __init__(self):
        self.now = 1796299200.0

    def __call__(self):
        return self.now


@pytest.fixture
def env(tmp_path):
    clock = Clock()
    settings = Settings(database_path=str(tmp_path / 'test.db'), app_secret='test-secret-' * 4,
                        dev_mode=True, create_limit=1000, seat_limit=10000, room_retention_days=0)
    app = create_app(settings, clock)
    with TestClient(app, base_url='http://localhost:8000', headers={'Origin': 'http://localhost:8000'}) as client:
        yield app, client, clock, settings


def create(client, **kwargs):
    response = client.post('/api/v1/rooms', json=kwargs)
    assert response.status_code == 201, response.text
    room = response.json()
    room['headers'] = {s: {'Authorization': 'Bearer ' + room[s + '_invite']['token']} for s in ('red', 'black')}
    room['path'] = '/api/v1/rooms/' + room['room_id']
    return room


def join(client, room, side):
    return client.post(room['path'] + '/join', headers=room['headers'][side], json={'display_name': side})


def running(client, **kwargs):
    room = create(client, **kwargs)
    assert join(client, room, 'red').status_code == 200
    assert join(client, room, 'black').status_code == 200
    return room
