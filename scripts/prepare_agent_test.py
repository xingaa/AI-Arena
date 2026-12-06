"""Local operator utility: save private prompts separately; never print tokens."""
import json
from pathlib import Path
import httpx

base = 'http://localhost:8000'
with httpx.Client(base_url=base, headers={'Origin': base}, trust_env=False) as client:
    response = client.post('/api/v1/rooms', json={'mode': 'real', 'max_ply': 4, 'turn_seconds': 600,
                                               'red_name': 'Codex · 独立红方', 'black_name': 'Codex · 独立黑方'})
    response.raise_for_status()
    room = response.json()
    folder = Path('artifacts/private')
    folder.mkdir(parents=True, exist_ok=True)
    for side in ('red', 'black'):
        (folder / f'phase0-{side}.txt').write_text(room[side + '_invite']['prompt'], encoding='utf-8')
    (folder / 'phase0-host.json').write_text(json.dumps({'room_id': room['room_id'], 'cookies': dict(client.cookies)}), encoding='utf-8')
    print(room['spectator_url'])
