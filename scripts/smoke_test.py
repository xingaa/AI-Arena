"""Create a mock room and drive TWO separate OS processes over real HTTP."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.app.domain.rules import RulesAdapter


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--base', default='http://localhost:8000')
    parser.add_argument('--max-ply', type=int, default=40)
    parser.add_argument('--delay', type=float, default=0.05)
    parser.add_argument('--output', default='artifacts/mock-game.json')
    args = parser.parse_args()
    with httpx.Client(base_url=args.base, headers={'Origin': args.base}, timeout=40, trust_env=False) as host:
        if os.getenv('HOST_CREATE_SECRET'):
            host.post('/api/v1/host/login', json={'secret': os.environ['HOST_CREATE_SECRET']}).raise_for_status()
        created = host.post('/api/v1/rooms', json={'mode': 'mock', 'max_ply': args.max_ply})
        created.raise_for_status()
        room = created.json()
        print('Mock spectator: ' + room['spectator_url'], flush=True)
        processes = []
        try:
            for side in ('red', 'black'):
                proc = subprocess.Popen([sys.executable, str(ROOT / 'scripts/mock_agent.py'), '--base', args.base,
                                         '--room', room['room_id'], '--delay', str(args.delay)],
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                proc.stdin.write(room[side + '_invite']['token'] + '\n')
                proc.stdin.flush()
                processes.append(proc)
            for proc in processes:
                out, err = proc.communicate(timeout=600)
                if proc.returncode:
                    raise RuntimeError(err)
                print(out.strip())
            response = host.get(f"/api/v1/rooms/{room['room_id']}/public")
            response.raise_for_status()
            state = response.json()
            assert state['status'] == 'finished'
            board = RulesAdapter.from_fen(state['initial_fen'])
            for move in state['history']:
                assert move['move'] in board.legal_moves()
                board = board.pushed(move['move'])
                assert board.fen() == move['fen_after']
            public_text = response.text
            assert all(room[s + '_invite']['token'] not in public_text for s in ('red', 'black'))
            assert httpx.get(args.base + f"/api/v1/rooms/{room['room_id']}/host", trust_env=False).status_code == 401
            path = ROOT / args.output
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding='utf-8')
            print(f"PASS: {state['ply']} legal plies, {state['result']['reason']}, sanitized record: {args.output}")
        finally:
            for proc in processes:
                if proc.poll() is None:
                    proc.terminate()
                    proc.wait(timeout=5)


if __name__ == '__main__':
    main()
