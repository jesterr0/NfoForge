import { defineConfig } from '@playwright/test'
import { existsSync } from 'node:fs'

// The built page on the real server, with everything that leaves the machine faked (tests/web_server.py). Build first.
const venv = process.platform === 'win32' ? '../.venv/Scripts/python.exe' : '../.venv/bin/python'
const python = process.env.NFOFORGE_PYTHON || (existsSync(venv) ? venv : 'python')
const port = 8799

export default defineConfig({
  testDir: './tests',
  outputDir: './test-results',
  // one server that works on one release at a time
  workers: 1,
  forbidOnly: Boolean(process.env.CI),
  reporter: process.env.CI ? [['github'], ['list']] : 'list',
  expect: { timeout: 15_000 },
  use: {
    baseURL: `http://127.0.0.1:${port}`,
    viewport: { width: 1280, height: 900 },
    colorScheme: 'light',
    screenshot: 'only-on-failure',
    trace: 'retain-on-failure',
  },
  webServer: {
    command: `"${python}" ../tests/web_server.py --port ${port}`,
    url: `http://127.0.0.1:${port}/api/health`,
    reuseExistingServer: false,
    timeout: 60_000,
  },
})
