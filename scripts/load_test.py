"""5 games / 50 live SSE observers; public HTTP only, isolated test deployment."""
import argparse
import asyncio
import json
from pathlib import Path
import time
import uuid
import httpx


def p95(values):
    return round(sorted(values)[max(0, int(len(values)*.95)-1)] * 1000, 2) if values else None


async def run(base):
    timings, delivery, started, received = [], [], {}, set()
    limits = httpx.Limits(max_connections=100, max_keepalive_connections=100)
    async with httpx.AsyncClient(base_url=base, timeout=40, limits=limits, trust_env=False) as client:
        rooms = []
        for _ in range(5):
            response = await client.post('/api/v1/rooms', headers={'Origin': base}, json={'mode':'mock','max_ply':40})
            response.raise_for_status()
            rooms.append(response.json())
        ready = [asyncio.Event() for _ in range(50)]
        counts = [0] * 50
        async def observe(room, number):
            async with client.stream('GET', f"/api/v1/rooms/{room['room_id']}/events") as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if line.startswith('data: '):
                        state = json.loads(line[6:]); counts[number] += 1; ready[number].set()
                        key = (room['room_id'], state['version'])
                        marker = (*key, number)
                        if key in started and marker not in received:
                            delivery.append(time.perf_counter()-started[key]); received.add(marker)
                        if state['status'] == 'finished':
                            return
        observers = [asyncio.create_task(observe(room, i*10+j)) for i, room in enumerate(rooms) for j in range(10)]
        await asyncio.wait_for(asyncio.gather(*(event.wait() for event in ready)), 30)
        async def game(room):
            path = f"/api/v1/rooms/{room['room_id']}"
            headers = {s:{'Authorization':'Bearer '+room[s+'_invite']['token']} for s in ('red','black')}
            for side in ('red', 'black'):
                response = await client.post(path+'/join', headers=headers[side], json={'display_name':'load-'+side,'agent_type':'mock'})
                response.raise_for_status()
            state = (await client.get(path+'/state', headers=headers['red'])).json()
            while state['status'] == 'running':
                side = state['turn']
                t = time.perf_counter()
                response = await client.get(path+'/state', headers=headers[side]); response.raise_for_status()
                timings.append(time.perf_counter()-t); state = response.json()
                body = {'expected_version':state['version'],'request_id':str(uuid.uuid4()),'move':state['legal_moves'][(state['ply']*11)%len(state['legal_moves'])]}
                t = time.perf_counter(); started[(room['room_id'], state['version']+1)] = t
                response = await client.post(path+'/move', headers=headers[side], json=body); response.raise_for_status()
                timings.append(time.perf_counter()-t); state=response.json()['state']
                await asyncio.sleep(.03)
            return {'room_id':room['room_id'],'ply':state['ply'],'result':state['result']}
        games = await asyncio.gather(*(game(room) for room in rooms))
        await asyncio.wait_for(asyncio.gather(*observers), 30)
        for index, room in enumerate(rooms, 1):
            response = await client.get(f"/api/v1/rooms/{room['room_id']}/public")
            response.raise_for_status()
            Path(f'artifacts/load-game-{index}.json').write_text(json.dumps(response.json(),ensure_ascii=False,indent=2),encoding='utf-8')
        report = {'scope':'local Windows host, not a constrained 1–2 vCPU deployment', 'games':games,
                  'observers':50, 'sse_events_per_observer_min':min(counts), 'http_samples':len(timings),
                  'http_p95_ms':p95(timings),'sse_delivery_samples':len(delivery),'sse_p95_ms':p95(delivery),
                  'target_http_p95_ms':500,'target_sse_p95_ms':2000}
        report['passed_local_targets'] = report['http_p95_ms'] < 500 and report['sse_p95_ms'] < 2000
        Path('artifacts/load-test.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps(report,ensure_ascii=True,indent=2))
        assert report['passed_local_targets']


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--base',default='http://127.0.0.1:8011')
    asyncio.run(run(parser.parse_args().base))
