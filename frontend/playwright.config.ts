import { defineConfig, devices } from '@playwright/test'
import path from 'node:path'
export default defineConfig({
  testDir: './tests', fullyParallel: false, workers: 1, retries: 0, timeout: 60000,
  reporter: [['list']],
  use: { baseURL: 'http://localhost:8010', channel: process.env.PW_CHANNEL || 'chrome', screenshot: 'only-on-failure', trace: 'off' },
  projects: [{ name: 'desktop', use: { ...devices['Desktop Chrome'], viewport: { width: 1440, height: 1080 } } },
    { name: 'mobile', use: { ...devices['iPhone 13'], defaultBrowserType: 'chromium' } }],
  webServer: {
    command: `${process.platform === 'win32' ? '..\\.venv\\Scripts\\python.exe' : '../.venv/bin/python'} ../scripts/serve.py --test --port 8010`,
    cwd: path.resolve('.'), url: 'http://localhost:8010/healthz', reuseExistingServer: !process.env.CI, timeout: 30000,
  },
})
