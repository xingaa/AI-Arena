import asyncio
import hmac
import json
import logging
import time
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import Depends, FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.security import HTTPBearer
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException

from .agent_docs.protocol import protocol
from .api_models import (CreateRoom, Join, HumanJoin, Side, Login, Move, CreateResponse, HostResponse,
                         PublicState, SeatState, MoveResponse, ErrorResponse)
from .config import Settings
from .db.store import ArenaError
from .services.events import Events, RateLimiter
from .services.game import GameService, digest

log = logging.getLogger('arena')
if not log.handlers:
    log.addHandler(logging.StreamHandler())
log.setLevel(logging.INFO)
log.propagate = False


class GuardMiddleware:
    """Bound streamed bodies as well as Content-Length; never log request data."""
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)
        started = time.monotonic()
        body = bytearray()
        while True:
            message = await receive()
            if message['type'] == 'http.disconnect':
                return
            body.extend(message.get('body', b''))
            if len(body) > 16384:
                return await JSONResponse(ArenaError('INVALID_REQUEST', '请求体超过 16 KiB。', 413).body(), 413)(scope, receive, send)
            if not message.get('more_body', False):
                break
        consumed = False

        async def replay():
            nonlocal consumed
            if not consumed:
                consumed = True
                return {'type': 'http.request', 'body': bytes(body), 'more_body': False}
            return await receive()

        async def secure_send(message):
            if message['type'] == 'http.response.start':
                headers = list(message.get('headers', []))
                headers += [(b'referrer-policy', b'no-referrer'), (b'x-content-type-options', b'nosniff'),
                            (b'cache-control', b'no-store'),
                            (b'content-security-policy', b"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'")]
                message['headers'] = headers
                # Only the normalized route template is logged, never query or payload.
                route = scope.get('route')
                log.info(json.dumps({'route': getattr(route, 'path', 'unmatched'), 'method': scope['method'],
                                     'room_id': scope.get('path_params', {}).get('room_id'),
                                     'status': message['status'], 'elapsed_ms': round((time.monotonic() - started) * 1000)}))
            await send(message)
        await self.app(scope, replay, secure_send)


def create_app(settings=None, clock=time.time):
    settings = settings or Settings.from_env()
    settings.validate()
    game, events, limiter = GameService(settings, clock), Events(), RateLimiter()
    seat_security = [Depends(HTTPBearer(auto_error=False, description='Private room/seat token from the host invitation. Not a model API key.'))]

    async def call(fn, *args):
        result = await run_in_threadpool(fn, *args)
        if isinstance(result, dict):
            snapshot = result.get('state', result)
            if 'version' in snapshot and 'room_id' in snapshot:
                # Includes lazy expiry on read. Only committed new versions wake
                # listeners; repeated snapshots do not create an SSE feedback loop.
                events.observe_version(snapshot['room_id'], snapshot['version'])
        return result

    async def maintenance():
        while True:
            try:
                for room in await call(game.tick):
                    events.notify(room)
            except Exception:
                log.error('maintenance_failed')
            await asyncio.sleep(1)

    @asynccontextmanager
    async def lifespan(app):
        task = asyncio.create_task(maintenance())
        yield
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task

    app = FastAPI(title='AI Arena · 楚汉竞技场', version='1.1.0', lifespan=lifespan, docs_url=None, redoc_url=None,
                  responses={code: {'model': ErrorResponse} for code in (400, 401, 403, 404, 409, 410, 413, 422, 429, 500)})
    app.state.game, app.state.events = game, events
    app.add_middleware(GuardMiddleware)

    @app.exception_handler(ArenaError)
    async def arena_error(request, exc):
        room = request.path_params.get('room_id')
        if room:
            events.notify(room)
        log.info(json.dumps({'room_id': room, 'error_code': exc.code, 'version': exc.version}))
        return JSONResponse(exc.body(), exc.status, headers={'Retry-After': '60'} if exc.status == 429 else {})

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        # Pydantic's default error would echo input (possibly a secret).
        return JSONResponse(ArenaError('INVALID_REQUEST', 'JSON 或字段不符合协议，请查看 /openapi.json。', 422).body(), 422)

    @app.exception_handler(HTTPException)
    async def http_error(request, exc):
        return JSONResponse(ArenaError('INVALID_REQUEST', '请求路径或方法无效。', exc.status_code).body(), exc.status_code)

    @app.exception_handler(Exception)
    async def unexpected(request, exc):
        log.error('server_error')
        return JSONResponse(ArenaError('SERVER_ERROR', '服务暂时不可用，请有限退避重试。', 500, retryable=True).body(), 500)

    def ip(request):
        return request.client.host if request.client else 'unknown'

    def same_origin(request):
        if request.headers.get('origin') != settings.public_base_url:
            raise ArenaError('FORBIDDEN', '浏览器写操作需要配置域名的 Origin。', 403)

    def host_token(request, room):
        return request.cookies.get('arena_host_' + room, '')

    def seat_token(request):
        auth = request.headers.get('authorization', '')
        if not auth.startswith('Bearer ') or len(auth) > 256:
            raise ArenaError('UNAUTHORIZED', '需要 Bearer 席位凭证。', 401)
        token = auth[7:]
        limiter.check(('seat', digest(token)), settings.seat_limit)
        return token

    def set_cookie(response, name, value, path='/', max_age=86400):
        response.set_cookie(name, value, path=path, max_age=max_age, httponly=True,
                            secure=not settings.dev_mode, samesite='strict')

    def human_token(request, room_id, side):
        token = request.cookies.get(f'arena_player_{room_id}_{side}', '')
        if not token or len(token) > 256:
            raise ArenaError('UNAUTHORIZED', '请使用此席位的邀请链接加入或恢复对局。', 401)
        limiter.check(('seat', digest(token)), settings.seat_limit)
        return token

    @app.get('/healthz')
    @app.get('/api/v1/healthz')
    async def health():
        def check():
            with game.store.transaction() as db:
                db.execute('SELECT 1').fetchone()
        await call(check)
        return {'status': 'ok'}

    @app.get('/api/v1/config')
    async def config():
        return {'dev_mode': settings.dev_mode, 'create_protected': bool(settings.host_create_secret),
                'public_base_url': settings.public_base_url, 'ruleset': 'arena-xq-v1'}

    @app.post('/api/v1/host/login')
    async def login(request: Request, body: Login):
        same_origin(request)
        limiter.check(('login', ip(request)), 5, 300)
        if not settings.host_create_secret or not hmac.compare_digest(digest(body.secret), digest(settings.host_create_secret)):
            raise ArenaError('UNAUTHORIZED', '创建口令无效。', 401)
        expires = int(clock()) + 86400
        signature = game.token(str(expires), 'creator:' + digest(settings.host_create_secret))
        response = JSONResponse({'ok': True})
        set_cookie(response, 'arena_creator', f'{expires}.{signature}', path='/api/v1')
        return response

    @app.post('/api/v1/rooms', status_code=201, response_model=CreateResponse)
    async def create(request: Request, body: CreateRoom):
        same_origin(request)
        if settings.host_create_secret:
            value = request.cookies.get('arena_creator', '')
            expires, _, signature = value.partition('.')
            if not expires.isdigit() or int(expires) <= clock() or not hmac.compare_digest(signature, game.token(expires, 'creator:' + digest(settings.host_create_secret))):
                raise ArenaError('UNAUTHORIZED', '请输入部署管理员提供的创建口令。', 401)
        if not settings.dev_mode and (body.mode == 'mock' or body.max_ply < 40):
            raise ArenaError('INVALID_REQUEST', '生产不开放模拟比赛或开发短赛。', 422)
        limiter.check(('create', ip(request)), settings.create_limit, 3600)
        result, token = await call(game.create, body.model_dump())
        response = JSONResponse(result, 201)
        set_cookie(response, 'arena_host_' + result['room_id'], token, f"/api/v1/rooms/{result['room_id']}", 30 * 86400)
        return response

    @app.get('/api/v1/rooms/{room_id}/host', response_model=HostResponse)
    async def host(room_id: str, request: Request):
        return await call(game.read, room_id, host_token(request, room_id), 'host')

    @app.post('/api/v1/rooms/{room_id}/abort', response_model=PublicState)
    async def abort(room_id: str, request: Request):
        same_origin(request)
        result = await call(game.end, room_id, host_token(request, room_id), 'abort')
        events.notify(room_id)
        return result

    @app.get('/api/v1/rooms/{room_id}/public', response_model=PublicState)
    async def public(room_id: str, request: Request):
        limiter.check(('public', ip(request)), 300)
        return await call(game.read, room_id)

    @app.get('/api/v1/rooms/{room_id}/export')
    async def export(room_id: str, request: Request):
        limiter.check(('public', ip(request)), 300)
        result = await call(game.read, room_id)
        result['rules_notice'] = 'arena-xq-v1 实验赛；三次重复直接和棋，不判长将长捉；身份自报。'
        return JSONResponse(result, headers={'Content-Disposition': 'attachment; filename="arena-game.json"'})

    @app.post('/api/v1/rooms/{room_id}/join', dependencies=seat_security, response_model=SeatState)
    async def join(room_id: str, request: Request, body: Join):
        result = await call(game.join, room_id, seat_token(request), body.model_dump())
        events.notify(room_id)
        return result

    @app.get('/api/v1/rooms/{room_id}/state', dependencies=seat_security, response_model=SeatState)
    async def state(room_id: str, request: Request):
        return await call(game.read, room_id, seat_token(request), 'seat')

    @app.get('/api/v1/rooms/{room_id}/wait', dependencies=seat_security, response_model=SeatState)
    async def wait(room_id: str, request: Request, after_version: int = Query(ge=0), timeout: float = Query(default=20, ge=0, le=20)):
        auth = request.headers.get('authorization', '')
        if not auth.startswith('Bearer ') or len(auth) > 256:
            raise ArenaError('UNAUTHORIZED', '需要 Bearer 席位凭证。', 401)
        token = auth[7:]
        # Separate generous request bound; ordinary seat quota excludes wait.
        limiter.check(('wait', digest(token)), 120)
        initial = await call(game.read, room_id, token, 'seat')
        key = (room_id, initial['your_side'])
        if key in events.waiting:
            raise ArenaError('RATE_LIMITED', '同席位已有挂起 wait。', 429, retryable=True)
        events.waiting.add(key)
        until = time.monotonic() + timeout
        try:
            async with events.subscribe(room_id) as event:
                while True:
                    event.clear()
                    current = await call(game.read, room_id, token, 'seat')
                    remaining = until - time.monotonic()
                    if current['your_turn'] or current['status'] not in ('waiting', 'running') or current['version'] > after_version or remaining <= 0:
                        return current
                    if await request.is_disconnected():
                        return current
                    with suppress(asyncio.TimeoutError):
                        await asyncio.wait_for(event.wait(), min(remaining, 1))
        finally:
            events.waiting.discard(key)

    @app.post('/api/v1/rooms/{room_id}/move', dependencies=seat_security, response_model=MoveResponse)
    async def move(room_id: str, request: Request, body: Move):
        result = await call(game.move, room_id, seat_token(request), body.model_dump(mode='json'))
        events.notify(room_id)
        log.info(json.dumps({'room_id': room_id, 'request_id': str(body.request_id), 'role': result['state']['your_side'],
                             'accepted_ply': result['accepted_ply'], 'version': result['state']['version'], 'status': result['state']['status']}))
        return result

    @app.post('/api/v1/rooms/{room_id}/resign', dependencies=seat_security, response_model=SeatState)
    async def resign(room_id: str, request: Request):
        result = await call(game.end, room_id, seat_token(request), 'resign')
        events.notify(room_id)
        return result

    @app.post('/api/v1/rooms/{room_id}/human/{side}/join', response_model=SeatState)
    async def human_join(room_id: str, side: Side, request: Request, body: HumanJoin):
        same_origin(request)
        limiter.check(('human_join', ip(request)), 30)
        limiter.check(('seat', digest(body.token)), settings.seat_limit)
        result = await call(game.join, room_id, body.token, {'display_name': body.display_name}, 'human', side)
        response = JSONResponse(result)
        set_cookie(response, f'arena_player_{room_id}_{side}', body.token,
                   f'/api/v1/rooms/{room_id}/human/{side}', 30 * 86400)
        return response

    @app.get('/api/v1/rooms/{room_id}/human/{side}/state', response_model=SeatState)
    async def human_state(room_id: str, side: Side, request: Request):
        return await call(game.read, room_id, human_token(request, room_id, side), 'human', side)

    @app.post('/api/v1/rooms/{room_id}/human/{side}/move', response_model=MoveResponse)
    async def human_move(room_id: str, side: Side, request: Request, body: Move):
        same_origin(request)
        return await call(game.move, room_id, human_token(request, room_id, side), body.model_dump(mode='json'), 'human', side)

    @app.post('/api/v1/rooms/{room_id}/human/{side}/resign', response_model=SeatState)
    async def human_resign(room_id: str, side: Side, request: Request):
        same_origin(request)
        return await call(game.end, room_id, human_token(request, room_id, side), 'resign', 'human', side)

    @app.get('/api/v1/rooms/{room_id}/events', responses={200: {'content': {'text/event-stream': {'schema': {'type': 'string'}}}}})
    async def stream(room_id: str, request: Request):
        await call(game.read, room_id)
        client = ip(request)
        if events.streams_ip[client] >= settings.sse_ip_limit or events.streams_room[room_id] >= settings.sse_room_limit:
            raise ArenaError('RATE_LIMITED', '观战连接已达上限。', 429, retryable=True)
        events.streams_ip[client] += 1
        events.streams_room[room_id] += 1

        async def generate():
            try:
                async with events.subscribe(room_id) as event:
                    while not await request.is_disconnected():
                        event.clear()
                        snapshot = await call(game.read, room_id)
                        yield f"id: {snapshot['version']}\nevent: snapshot\ndata: {json.dumps(snapshot, ensure_ascii=False)}\n\n"
                        if snapshot['status'] not in ('waiting', 'running'):
                            break
                        with suppress(asyncio.TimeoutError):
                            await asyncio.wait_for(event.wait(), 15)
            finally:
                events.streams_ip[client] -= 1
                events.streams_room[room_id] -= 1
                if not events.streams_ip[client]:
                    del events.streams_ip[client]
                if not events.streams_room[room_id]:
                    del events.streams_room[room_id]
        return StreamingResponse(generate(), media_type='text/event-stream', headers={'X-Accel-Buffering': 'no', 'Connection': 'keep-alive'})

    @app.get('/agent/v1', response_class=PlainTextResponse)
    async def agent_docs():
        return protocol(settings.public_base_url)

    dist = Path(__file__).resolve().parents[2] / 'frontend' / 'dist'
    # backend/app/main.py -> project root is parents[2].
    if (dist / 'assets').exists():
        app.mount('/assets', StaticFiles(directory=dist / 'assets'), name='assets')

    @app.get('/')
    @app.get('/host/{room_id}')
    @app.get('/room/{room_id}')
    @app.get('/play/{room_id}/{side}')
    async def frontend(room_id: str = '', side: Side = 'red'):
        if (dist / 'index.html').exists():
            return FileResponse(dist / 'index.html')
        return PlainTextResponse('AI Arena API 已启动。前端尚未构建：cd frontend && npm run build；协议：/agent/v1')

    return app
