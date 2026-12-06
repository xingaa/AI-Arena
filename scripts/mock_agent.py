"""Test-only autonomous HTTP client. NEVER selects a move for a real room."""
import argparse
import hashlib
import json
import os
import sys
import time
import uuid
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class Client:
    def __init__(self, base, room, token):
        self.base, self.room, self.token = base.rstrip('/'), room, token

    def request(self, action, data=None, public=False):
        headers = {'Content-Type': 'application/json'}
        if not public:
            headers['Authorization'] = 'Bearer ' + self.token
        payload = json.dumps(data).encode() if data is not None else None
        request = Request(f'{self.base}/api/v1/rooms/{self.room}/{action}', payload, headers)
        for attempt in range(5):
            try:
                with urlopen(request, timeout=35) as response:
                    return json.load(response)
            except HTTPError as error:
                detail = json.load(error)
                if error.code == 429 or error.code >= 500:
                    if attempt == 4:
                        raise RuntimeError('Retry budget exhausted') from None
                    time.sleep(min(60, int(error.headers.get('Retry-After', 2 ** attempt))))
                    continue
                if detail['error']['code'] in ('STALE_VERSION', 'NOT_YOUR_TURN', 'GAME_ENDED', 'ROOM_EXPIRED'):
                    return self.request('state')
                raise RuntimeError(detail['error']['code']) from None
            except (URLError, TimeoutError, ConnectionError):
                if attempt == 4:
                    raise RuntimeError('Network retry budget exhausted; original seat may be resumed') from None
                time.sleep(2 ** attempt)

    def run(self, delay=0.05):
        public = self.request('public', public=True)
        if public['mode'] != 'mock':
            raise RuntimeError('Refusing automated selection in a real room')
        state = self.request('join', {'display_name': '模拟棋手 · HTTP', 'agent_type': 'mock', 'model_label': 'deterministic-v1'})
        side = state['your_side']
        while state['status'] in ('waiting', 'running'):
            if not state['your_turn']:
                state = self.request(f"wait?after_version={state['version']}&timeout=20")
                continue
            time.sleep(delay)
            # Reproducible, deliberately unskilled selection; no model or engine.
            index = int(hashlib.sha256((state['fen'] + side).encode()).hexdigest(), 16) % len(state['legal_moves'])
            body = {'expected_version': state['version'], 'request_id': str(uuid.uuid4()),
                    'move': state['legal_moves'][index], 'comment': '模拟测试：确定性选择合法走法，不代表 AI 棋力。'}
            response = self.request('move', body)
            state = response.get('state', response)
        print(json.dumps({'side': side, 'ply': state['ply'], 'result': state['result'], 'mode': 'mock'}, ensure_ascii=True))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--base', default='http://localhost:8000')
    parser.add_argument('--room', required=True)
    parser.add_argument('--delay', type=float, default=0.05)
    args = parser.parse_args()
    token = os.getenv('ARENA_SEAT_TOKEN') or sys.stdin.readline().strip()
    if not token:
        raise SystemExit('Provide private seat token via ARENA_SEAT_TOKEN or stdin')
    Client(args.base, args.room, token).run(args.delay)
