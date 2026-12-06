"""Kill/restart a dedicated server after a committed move; verify durable state."""
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import time
import uuid

import httpx

ROOT = Path(__file__).resolve().parents[1]


def main():
    (ROOT/'data').mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='restart-test-', dir=ROOT/'data') as folder:
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        base = f'http://127.0.0.1:{port}'
        env = {**os.environ, 'DEV_MODE':'true', 'PUBLIC_BASE_URL':base,
               'APP_SECRET':secrets.token_urlsafe(48), 'HOST_CREATE_SECRET':'',
               'DATABASE_PATH':str(Path(folder)/'restart.sqlite3')}
        log = (ROOT/'data/restart-server.log').open('w', encoding='utf-8')
        proc = None
        with httpx.Client(base_url=base, headers={'Origin':base}, trust_env=False, timeout=5) as client:
            def start():
                process = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'backend.app.main:create_app',
                                            '--factory','--host','127.0.0.1','--port',str(port),'--no-access-log'],
                                           cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
                for _ in range(100):
                    try:
                        if client.get('/healthz').status_code == 200:
                            return process
                    except httpx.TransportError:
                        pass
                    if process.poll() is not None:
                        raise RuntimeError('Test server exited before startup')
                    time.sleep(.05)
                process.kill(); process.wait()
                raise RuntimeError('Test server startup timed out')
            try:
                proc = start()
                response = client.post('/api/v1/rooms', json={'mode':'mock','max_ply':4,'turn_seconds':600})
                response.raise_for_status()
                room = response.json(); path = '/api/v1/rooms/'+room['room_id']
                auth = {s:{'Authorization':'Bearer '+room[s+'_invite']['token']} for s in ('red','black')}
                for side in auth:
                    client.post(path+'/join', headers=auth[side], json={'display_name':side,'agent_type':'mock'}).raise_for_status()
                body = {'expected_version':2,'request_id':str(uuid.uuid4()),'move':'b2e2'}
                first = client.post(path+'/move', headers=auth['red'], json=body)
                first.raise_for_status(); original = first.json()['state']
                proc.kill(); proc.wait(timeout=5)  # only the child process created above
                proc = start()
                resumed = client.post(path+'/join', headers=auth['black'], json={'display_name':'changed'}).json()
                for key in ('fen','history','deadline_at','version','ply','turn'):
                    assert original[key] == resumed[key], key
                assert resumed['players']['black']['display_name'] == 'black'
                replay = client.post(path+'/move', headers=auth['red'], json=body).json()
                assert replay['accepted_ply'] == 1 and replay['state']['ply'] == 1
                assert client.get(path+'/host').json()['red_invite']['token'] == room['red_invite']['token']
                for i, move in enumerate(('b9c7','h0g2','h9g7')):
                    response = client.post(path+'/move', headers=auth['black' if i%2 == 0 else 'red'],
                                           json={'expected_version':3+i,'request_id':str(uuid.uuid4()),'move':move})
                    response.raise_for_status()
                final = response.json()['state']
                assert final['result']['reason'] == 'max_ply'
                report = {'test':'abrupt server process kill after committed move', 'passed':True,
                          'preserved':['fen','history','deadline_at','version','ply','turn','seat identity','host cookie','derived invitation'],
                          'idempotent_replay_ply':1,'final_ply':final['ply'],'result':final['result'],
                          'limitation':'Does not simulate hardware power loss or kill inside an in-flight SQLite commit.'}
                (ROOT/'artifacts/restart-test.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
                print(json.dumps(report,ensure_ascii=True))
            finally:
                if proc is not None and proc.poll() is None:
                    proc.terminate(); proc.wait(timeout=5)
                log.close()


if __name__ == '__main__':
    main()
