import { test, expect, type APIRequestContext } from '@playwright/test'
import { randomUUID } from 'node:crypto'

const base = 'http://localhost:8010'
async function create(request: APIRequestContext, mode = 'mock') {
  const r = await request.post('/api/v1/rooms', { headers: { Origin: base }, data: { mode, max_ply: 40 } })
  expect(r.status()).toBe(201)
  return r.json()
}
async function join(request: APIRequestContext, room: any, side: 'red' | 'black', name: string = side) {
  const r = await request.post(`/api/v1/rooms/${room.room_id}/join`, { headers: { Authorization: `Bearer ${room[side + '_invite'].token}` }, data: { display_name: name, agent_type: 'mock' } })
  expect(r.status()).toBe(200)
  return r.json()
}
async function move(request: APIRequestContext, room: any, side: string, version: number, move: string, comment = '') {
  const r = await request.post(`/api/v1/rooms/${room.room_id}/move`, { headers: { Authorization: `Bearer ${room[side + '_invite'].token}` }, data: { move, expected_version: version, request_id: randomUUID(), comment } })
  expect(r.status()).toBe(200)
  return (await r.json()).state
}

test('create, copy private prompts, host restore, abort and new room', async ({ page, context }) => {
  await context.grantPermissions(['clipboard-read', 'clipboard-write'])
  await page.goto('/')
  await expect(page.getByRole('heading', { name: '创建比赛' })).toBeVisible()
  await page.getByPlaceholder('红方 AI').fill('我的红棋手')
  await page.getByPlaceholder('黑方 AI').fill('我的黑棋手')
  await page.getByRole('button', { name: '创建比赛' }).click()
  await expect(page).toHaveURL(/\/host\//)
  const original = page.url()
  await page.getByRole('button', { name: '复制红方参赛指令' }).click()
  const red = await page.evaluate(() => navigator.clipboard.readText())
  expect(red).toContain('红方')
  expect(red).toContain('私有席位令牌')
  await page.getByRole('button', { name: '复制黑方参赛指令' }).click()
  const black = await page.evaluate(() => navigator.clipboard.readText())
  expect(black).toContain('黑方')
  expect(red.match(/令牌：(\w+)/)?.[1] !== black.match(/令牌：(\w+)/)?.[1]).toBeTruthy()
  await page.reload()
  await expect(page.getByRole('button', { name: '复制红方参赛指令' })).toBeVisible()
  page.once('dialog', dialog => dialog.accept())
  await page.getByRole('button', { name: '终止比赛', exact: true }).click()
  await expect(page.locator('.status-pill')).toHaveText('已终止')
  await page.getByRole('button', { name: '重新开局' }).click()
  await expect.poll(() => page.url()).not.toBe(original)
  await expect(page.locator('.status-pill')).toHaveText('等待棋手')
  await page.screenshot({ path: `../artifacts/host-${test.info().project.name}.png`, fullPage: true })
})

test('real HTTP updates, replay preserved, XSS data and reconnect', async ({ page, request, context }) => {
  const room = await create(request)
  await page.goto('/room/' + room.room_id)
  await expect(page.getByRole('heading', { name: '暂无走棋记录' })).toBeVisible()
  await join(request, room, 'red', '<img src=x onerror=alert(1)>')
  await join(request, room, 'black')
  await expect(page.locator('.status-pill')).toHaveText('对弈中')
  await move(request, room, 'red', 2, 'b2e2', '<script>alert("x")</script>')
  await expect(page.getByRole('button', { name: '回放第 1 手 b2e2' })).toBeVisible()
  await expect(page.locator('[data-square=e2]')).toHaveCount(1)
  await page.getByRole('button', { name: '回到首局', exact: true }).click()
  await move(request, room, 'black', 3, 'b9c7')
  await expect(page.getByRole('button', { name: '回放第 2 手 b9c7' })).toBeVisible()
  await expect(page.locator('.board-top')).toContainText('第 0 / 2 手')
  await expect(page.locator('[data-square=b2]')).toHaveCount(1)
  await expect(page.locator('.move-log script')).toHaveCount(0)
  await expect(page.locator('.player-card img')).toHaveCount(0)
  await page.getByRole('button', { name: /回到直播/ }).click()
  await expect(page.locator('[data-square=c7]')).toHaveCount(1)
  await context.setOffline(true)
  await move(request, room, 'red', 4, 'h0g2')
  await context.setOffline(false)
  await expect(page.getByRole('button', { name: '回放第 3 手 h0g2' })).toBeVisible({ timeout: 25000 })
  await page.screenshot({ path: `../artifacts/arena-${test.info().project.name}.png`, fullPage: true })
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBeTruthy()
  const publicData = await request.get(`/api/v1/rooms/${room.room_id}/public`)
  expect(await publicData.text()).not.toContain(room.red_invite.token)
})

test('two simulated HTTP clients complete a match with live observer', async ({ page, request, playwright }) => {
  const room = await create(request)
  await page.goto('/room/' + room.room_id)
  const clients = await Promise.all(['red', 'black'].map(side => playwright.request.newContext({ baseURL: base, extraHTTPHeaders: { Authorization: `Bearer ${room[side + '_invite'].token}` } })))
  async function play(client: APIRequestContext, side: string) {
    let state = await (await client.post(`/api/v1/rooms/${room.room_id}/join`, { data: { display_name: `模拟 ${side}`, agent_type: 'mock' } })).json()
    while (['running', 'waiting'].includes(state.status)) {
      if (!state.your_turn) {
        state = await (await client.get(`/api/v1/rooms/${room.room_id}/wait?after_version=${state.version}&timeout=20`, { timeout: 35000 })).json()
      } else {
        const r = await client.post(`/api/v1/rooms/${room.room_id}/move`, { data: { expected_version: state.version, request_id: randomUUID(), move: state.legal_moves[(state.ply * 7) % state.legal_moves.length], comment: '浏览器 E2E 模拟客户端' } })
        expect(r.status()).toBe(200)
        state = (await r.json()).state
      }
    }
    return state
  }
  const states = await Promise.all(clients.map((client, i) => play(client, i ? 'black' : 'red')))
  expect(states[0].status).toBe('finished')
  expect(states[1].result).toEqual(states[0].result)
  await expect(page.locator('.result-banner')).toBeVisible()
  await expect(page.locator('.move-row')).toHaveCount(states[0].ply)
  await Promise.all(clients.map(c => c.dispose()))
})

test('missing host cookie never restores invitations', async ({ page, request }) => {
  const room = await create(request)
  await page.context().clearCookies()
  await page.goto('/host/' + room.room_id)
  await expect(page.getByRole('alert')).toContainText('房主会话')
  await expect(page.getByRole('button', { name: '复制红方参赛指令' })).toHaveCount(0)
  await page.goto('/')
  await page.screenshot({ path: `../artifacts/home-${test.info().project.name}.png`, fullPage: true })
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBeTruthy()
})
