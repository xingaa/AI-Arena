"""Local development runner. Production uses uvicorn directly with fail-closed settings."""
import argparse
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import uvicorn

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=8000)
    parser.add_argument('--base', default=None)
    parser.add_argument('--test', action='store_true', help='Isolated local test database and larger test resource quotas')
    args = parser.parse_args()
    os.chdir(ROOT)
    os.environ['DEV_MODE'] = 'true'
    os.environ['PUBLIC_BASE_URL'] = args.base or f'http://localhost:{args.port}'
    if args.test:
        os.environ['DATABASE_PATH'] = f'data/test-server-{args.port}.sqlite3'
        os.environ['CREATE_LIMIT'] = '1000'
        os.environ['MAX_ACTIVE_ROOMS'] = '100'
        os.environ['SEAT_LIMIT'] = '10000'
        os.environ['SSE_IP_LIMIT'] = '100'
        os.environ['ROOM_RETENTION_DAYS'] = '0'
    uvicorn.run('backend.app.main:create_app', factory=True, host='127.0.0.1', port=args.port, access_log=False)
