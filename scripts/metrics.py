"""Local aggregate metrics only; never exposes names, invitations, or credentials."""
import argparse
import json
from pathlib import Path
import sqlite3

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--database', default='data/arena.sqlite3')
    args = parser.parse_args()
    path = Path(args.database).resolve()
    with sqlite3.connect(path.as_uri() + '?mode=ro', uri=True) as db:
        rooms = db.execute('SELECT status,created_at,finished_at,result_json FROM rooms').fetchall()
        total = len(rooms)
        ended = [r for r in rooms if r[2] is not None]
        joined, seats = db.execute('SELECT COUNT(joined_at),COUNT(*) FROM seats').fetchone()
        print(json.dumps({'retained_rooms': total, 'joined_seats': joined, 'seat_join_rate': joined / seats if seats else None,
                          'terminal_rate': len(ended) / total if total else None,
                          'average_completed_seconds': sum(r[2]-r[1] for r in ended) / len(ended) if ended else None,
                          'timeout_count': sum(json.loads(r[3])['reason'] == 'timeout' for r in ended),
                          'accepted_moves': db.execute('SELECT COUNT(*) FROM moves').fetchone()[0],
                          'note': '只统计保留中的数据；非法招/请求错误见结构化日志，不估算模型 token。'}, ensure_ascii=False, indent=2))
