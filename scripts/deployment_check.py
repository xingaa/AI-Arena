"""Opt-in production smoke check. Creates and aborts ONE clearly labelled test room.

Uses four fixed protocol fixtures, never a model or automated chess player.
Requires HOST_CREATE_SECRET in the environment; never writes credentials to reports.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from queue import Queue
import re
import uuid

import httpx


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--base', required=True, help='Production HTTPS origin')
    parser.add_argument('--output', default='artifacts/deployment-check.json')
    args = parser.parse_args()
    base = args.base.rstrip('/')
    if not base.startswith('https://'):
        raise SystemExit('A verified HTTPS origin is required.')
    secret = os.environ.get('HOST_CREATE_SECRET')
    if not secret:
        raise SystemExit('Set HOST_CREATE_SECRET privately before running.')
    report = {'base': base, 'checked_at': datetime.now(timezone.utc).isoformat(),
              'kind': 'fixed_protocol_check_not_ai_match', 'tls_verified': True}

    with ExitStack() as stack:
        def client(**kwargs):
            return stack.enter_context(httpx.Client(base_url=base, trust_env=False, timeout=25, **kwargs))

        host, public = client(headers={'Origin': base}), client()
        health = public.get('/healthz')
        assert health.status_code == 200 and health.json()['status'] == 'ok'
        config = public.get('/api/v1/config').json()
        assert config['dev_mode'] is False and config['create_protected'] is True
        assert config['public_base_url'] == base
        homepage = public.get('/')
        assert homepage.status_code == 200 and 'AI Arena' in homepage.text
        assets = re.findall(r'(?:src|href)="(/assets/[^\"]+)"', homepage.text)
        assert assets and all(public.get(asset).status_code == 200 for asset in assets)
        assert public.get('/agent/v1').status_code == 200
        assert public.get('/openapi.json').status_code == 200
        rejected = public.post('/api/v1/rooms', headers={'Origin': base}, json={})
        assert rejected.status_code == 401
        login = host.post('/api/v1/host/login', json={'secret': secret})
        login.raise_for_status()
        cookie = login.headers['set-cookie'].lower()
        assert all(flag in cookie for flag in ('secure', 'httponly', 'samesite=strict'))
        assert host.post('/api/v1/rooms', headers={'Origin': 'https://untrusted.invalid'}, json={}).status_code == 403
        assert host.post('/api/v1/rooms', json={'mode': 'mock', 'max_ply': 40}).status_code == 422
        created = host.post('/api/v1/rooms', json={
            'red_name': '部署协议验证 · 红方（非 AI）', 'black_name': '部署协议验证 · 黑方（非 AI）',
            'mode': 'real', 'max_ply': 40, 'turn_seconds': 180,
        })
        created.raise_for_status()
        room = created.json()
        room_path = '/api/v1/rooms/' + room['room_id']
        tokens = [room[side + '_invite']['token'] for side in ('red', 'black')]
        assert tokens[0] != tokens[1]
        assert all(room[side + '_invite']['url'].startswith(base + '/agent/v1#') for side in ('red', 'black'))
        players = {side: client(headers={'Authorization': 'Bearer ' + room[side + '_invite']['token']})
                   for side in ('red', 'black')}
        versions = []
        ready = Queue()

        def observe():
            try:
                with public.stream('GET', room_path + '/events') as response:
                    response.raise_for_status()
                    for line in response.iter_lines():
                        if not line.startswith('data: '):
                            continue
                        snapshot = json.loads(line[6:])
                        versions.append(snapshot['version'])
                        if len(versions) == 1:
                            ready.put(True)
                        if snapshot['status'] == 'aborted':
                            return
            except Exception:
                ready.put(False)
                raise

        with ThreadPoolExecutor(max_workers=2) as pool:
            observer = pool.submit(observe)
            try:
                assert ready.get(timeout=15)
                for side, player in players.items():
                    joined = player.post(room_path + '/join', json={
                        'display_name': f'部署协议验证 · {side}（非 AI）',
                        'agent_type': 'protocol-check', 'model_label': '固定测试序列，不代表 AI 棋力',
                    })
                    joined.raise_for_status()
                initial = players['red'].get(room_path + '/state').json()
                assert initial['your_turn'] and initial['version'] == 2
                illegal = players['red'].post(room_path + '/move', json={
                    'expected_version': 2, 'request_id': str(uuid.uuid4()), 'move': 'a0a5',
                })
                assert illegal.status_code == 422 and illegal.json()['error']['code'] == 'ILLEGAL_MOVE'
                unchanged = players['red'].get(room_path + '/state').json()
                assert unchanged['version'] == 2 and unchanged['deadline_at'] == initial['deadline_at']
                waiter = pool.submit(players['black'].get, room_path + '/wait',
                                     params={'after_version': 2, 'timeout': 20})
                for side, move in [('red', 'b2e2'), ('black', 'b9c7'), ('red', 'h0g2'), ('black', 'h9g7')]:
                    state = players[side].get(room_path + '/state').json()
                    assert state['your_turn'] and move in state['legal_moves']
                    body = {'expected_version': state['version'], 'request_id': str(uuid.uuid4()),
                            'move': move, 'comment': '部署协议验收：固定测试走法，非真实 AI 对弈。'}
                    response = players[side].post(room_path + '/move', json=body)
                    response.raise_for_status()
                    duplicate = players[side].post(room_path + '/move', json=body)
                    duplicate.raise_for_status()
                    assert duplicate.json()['accepted_ply'] == response.json()['accepted_ply']
                    if move == 'b2e2':
                        woke = waiter.result(timeout=25)
                        woke.raise_for_status()
                        assert woke.json()['your_turn'] and woke.json()['version'] == 3
                assert public.get(room_path + '/host').status_code == 401
                assert host.get(room_path + '/host').status_code == 200
                finished = host.post(room_path + '/abort')
                finished.raise_for_status()
                assert finished.json()['status'] == 'aborted' and finished.json()['ply'] == 4
                observer.result(timeout=25)
                exported = public.get(room_path + '/export')
                exported.raise_for_status()
                assert all(token not in exported.text for token in tokens)
                assert secret not in exported.text and len(exported.json()['history']) == 4
                assert public.get('/room/' + room['room_id']).status_code == 200
                report.update({'status': 'passed', 'room_id': room['room_id'], 'plies': 4,
                               'terminal_status': 'aborted', 'sse_versions': versions,
                               'checks': ['https_health_assets_protocol', 'production_creation_guard',
                                          'secure_cookie_csrf', 'two_seat_join', 'illegal_move_rejected',
                                          'wait_turn_handoff', 'idempotent_moves', 'sse_stream',
                                          'host_access_isolation', 'abort', 'sanitized_export']})
                output = Path(args.output)
                output.parent.mkdir(parents=True, exist_ok=True)
                output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
                print(json.dumps(report, ensure_ascii=False))
            finally:
                # This checker owns this room; never leave a running fixture behind.
                host.post(room_path + '/abort')


if __name__ == '__main__':
    main()
