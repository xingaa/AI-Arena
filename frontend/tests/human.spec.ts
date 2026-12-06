import { test, expect, type Page } from '@playwright/test'
import { randomUUID } from 'node:crypto'

const base = 'http://localhost:8010'

async function createFromHome(page: Page, mode: '人人对战' | '人机对战', side = 'red') {
  await page.goto('/')
  await page.getByRole('button', { name: mode, exact: true }).click()
  if (mode === '人机对战') await page.getByLabel('我的执棋方').selectOption(side)
  await page.getByRole('button', { name: '创建比赛', exact: false }).click()
  await expect(page).toHaveURL(/\/host\//)
  const id = page.url().split('/').pop()!
  const response = await page.request.get('/api/v1/rooms/' + id + '/host')
  expect(response.status()).toBe(200)
  return response.json()
}

async function clickMove(page: Page, from: string, to: string) {
  const source = page.getByRole('button', { name: new RegExp(`^棋位 ${from} `) })
  await expect(source).toHaveAttribute('aria-disabled', 'false')
  await source.click()
  const target = page.getByRole('button', { name: new RegExp(`^棋位 ${to} `) })
  await expect(target).toHaveAttribute('aria-disabled', 'false')
  await target.click()
}

test('two browser players join, move, restore, replay and resign; spectators stay read-only', async ({ page, browser, context }, info) => {
  await context.grantPermissions(['clipboard-read', 'clipboard-write'])
  const room = await createFromHome(page, '人人对战')
  await page.getByRole('button', { name: '复制黑方玩家链接' }).click()
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(room.black_invite.url)
  const opponentContext = await browser.newContext({ ...info.project.use, baseURL: base })
  const audienceContext = await browser.newContext({ baseURL: base })
  try {
    const black = await opponentContext.newPage()
    const audience = await audienceContext.newPage()
    await page.getByRole('link', { name: '执红加入' }).click()
    await expect(page).toHaveURL(new RegExp(`/play/${room.room_id}/red$`))
    await page.getByLabel('你的昵称').fill('红方真人测试')
    await page.getByRole('button', { name: '加入红方' }).click()
    await expect(page.getByText('你已入座，等待对手加入。')).toBeVisible()
    await black.goto(room.black_invite.url)
    await black.getByLabel('你的昵称').fill('黑方真人测试')
    await black.getByRole('button', { name: '加入黑方' }).click()
    await expect(page.locator('.status-pill')).toHaveText('对弈中')
    await expect(black.getByRole('group', { name: /中国象棋棋盘，黑下红上/ })).toBeVisible()
    await audience.goto(room.spectator_url)
    await expect(audience.getByRole('img', { name: /中国象棋棋盘/ })).toBeVisible()
    await expect(audience.getByRole('button', { name: /^棋位 / })).toHaveCount(0)
    await clickMove(page, 'b2', 'e2')
    await expect(black.getByRole('button', { name: '回放第 1 手 b2e2' })).toBeVisible()
    await clickMove(black, 'b9', 'c7')
    await expect(page.getByRole('button', { name: '回放第 2 手 b9c7' })).toBeVisible()
    await page.reload()
    await expect(page.locator('.seat-identity')).toContainText('红方真人测试')
    await expect(page.getByRole('button', { name: /^棋位 h0 / })).toHaveAttribute('aria-disabled', 'false')
    await page.getByRole('button', { name: '回到首局', exact: true }).click()
    await expect(page.getByRole('button', { name: /^棋位 h0 / })).toHaveAttribute('aria-disabled', 'true')
    await page.getByRole('button', { name: /回到直播/ }).click()
    await clickMove(page, 'h0', 'g2')
    await expect(black.getByRole('button', { name: '回放第 3 手 h0g2' })).toBeVisible()
    await expect(audience.getByRole('button', { name: '回放第 3 手 h0g2' })).toBeVisible()
    await page.screenshot({ path: `../artifacts/human-red-${info.project.name}.png`, fullPage: true })
    await black.screenshot({ path: `../artifacts/human-black-${info.project.name}.png`, fullPage: true })
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy()
    expect(await black.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy()
    // A copied public player URL without the fragment grants no seat to a new browser.
    await audience.goto(base + `/play/${room.room_id}/red`)
    await expect(audience.getByText('当前浏览器没有此席位的凭证。', { exact: false })).toBeVisible()
    await expect(audience.getByRole('button', { name: /^棋位 g2 / })).toHaveAttribute('aria-disabled', 'true')
    black.once('dialog', dialog => dialog.accept())
    await black.getByRole('button', { name: '认输', exact: true }).click()
    await expect(page.locator('.status-pill')).toHaveText('红方获胜')
  } finally { await opponentContext.close(); await audienceContext.close() }
})

for (const humanSide of ['red', 'black'] as const) {
  test(`human plays ${humanSide} against external HTTP agent with cookie recovery`, async ({ page, context }, info) => {
    const room = await createFromHome(page, '人机对战', humanSide)
    const agentSide = humanSide === 'red' ? 'black' : 'red'
    const agentHeaders = { Authorization: 'Bearer ' + room[agentSide + '_invite'].token }
    expect(room[humanSide + '_invite'].kind).toBe('human')
    expect(room[agentSide + '_invite'].prompt).toContain('人机对战')
    await page.goto(room[humanSide + '_invite'].url)
    await page.getByLabel('你的昵称').fill('人机对战网页棋手')
    await page.getByRole('button', { name: humanSide === 'red' ? '加入红方' : '加入黑方' }).click()
    const joined = await page.request.post(`/api/v1/rooms/${room.room_id}/join`, {
      headers: agentHeaders, data: { display_name: 'HTTP 协议验收客户端', agent_type: 'protocol-check', model_label: '固定走法，非真实模型' },
    })
    expect(joined.status()).toBe(200)
    for (const [side, move, version] of [['red', 'b2e2', 2], ['black', 'b9c7', 3]] as const) {
      if (side === humanSide) await clickMove(page, move.slice(0, 2), move.slice(2))
      else {
        await expect.poll(async () => (await (await page.request.get(`/api/v1/rooms/${room.room_id}/public`)).json()).version).toBe(version)
        const response = await page.request.post(`/api/v1/rooms/${room.room_id}/move`, {
          headers: agentHeaders, data: { expected_version: version, request_id: randomUUID(), move },
        })
        expect(response.status()).toBe(200)
      }
    }
    await expect(page.getByRole('button', { name: '回放第 2 手 b9c7' })).toBeVisible()
    const before = (await (await page.request.get(`/api/v1/rooms/${room.room_id}/public`)).json())
    await context.clearCookies()
    await page.goto(room[humanSide + '_invite'].url)
    await page.getByLabel('你的昵称').fill('不能改变原昵称')
    await page.getByRole('button', { name: humanSide === 'red' ? '恢复红方席位' : '恢复黑方席位' }).click()
    await expect(page.locator('.seat-identity')).toContainText('人机对战网页棋手')
    const after = (await (await page.request.get(`/api/v1/rooms/${room.room_id}/public`)).json())
    expect(after.deadline_at).toBe(before.deadline_at)
    expect(after.ply).toBe(2)
    await page.screenshot({ path: `../artifacts/human-ai-${humanSide}-${info.project.name}.png`, fullPage: true })
    page.once('dialog', dialog => dialog.accept())
    await page.getByRole('button', { name: '认输', exact: true }).click()
    await expect(page.locator('.status-pill')).toHaveText(agentSide === 'red' ? '红方获胜' : '黑方获胜')
  })
}

test('lost move response retries the same intent without a duplicate move', async ({ page }) => {
  const room = await createFromHome(page, '人机对战')
  await page.goto(room.red_invite.url)
  await page.getByRole('button', { name: '加入红方' }).click()
  expect((await page.request.post(`/api/v1/rooms/${room.room_id}/join`, {
    headers: { Authorization: 'Bearer ' + room.black_invite.token }, data: { display_name: '协议验收客户端', agent_type: 'protocol-check' },
  })).status()).toBe(200)
  const requests: unknown[] = []
  await page.route(`**/api/v1/rooms/${room.room_id}/human/red/move`, async route => {
    requests.push(route.request().postDataJSON())
    if (requests.length === 1) { await route.fetch(); await route.abort('failed') }
    else await route.continue()
  })
  await clickMove(page, 'b2', 'e2')
  await expect(page.getByRole('button', { name: '重试这步' })).toBeEnabled()
  await page.getByRole('button', { name: '重试这步' }).click()
  await expect(page.getByRole('button', { name: '重试这步' })).toHaveCount(0)
  expect(requests).toHaveLength(2)
  expect(requests[0]).toEqual(requests[1])
  const state = (await (await page.request.get(`/api/v1/rooms/${room.room_id}/public`)).json())
  expect(state.ply).toBe(1)
  expect(state.history).toHaveLength(1)
  page.once('dialog', dialog => dialog.accept())
  await page.getByRole('button', { name: '认输', exact: true }).click()
  await expect(page.locator('.status-pill')).toHaveText('黑方获胜')
})
