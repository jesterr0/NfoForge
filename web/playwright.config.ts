import { defineConfig } from '@playwright/test'
import { existsSync } from 'node:fs'

// The built page on the real server, with everything that leaves the machine faked (tests/web_server.py). Build first.
const venv = process.platform === 'win32' ? '../.venv/Scripts/python.exe' : '../.venv/bin/python'
const python = process.env.NFOFORGE_PYTHON || (existsSync(venv) ? venv : 'python')
// another run at the same time needs its own two
const port = Number(process.env.NFOFORGE_TEST_PORT) || 8799
// one with no profile yet, as NfoForge is first started
export const fresh = `http://127.0.0.1:${port + 1}`
const server = (at: number, options = '') => ({
  command: `"${python}" ../tests/web_server.py --port ${at} ${options}`,
  url: `http://127.0.0.1:${at}/api/health`,
  reuseExistingServer: false,
  timeout: 60_000,
})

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
  webServer: [server(port), server(port + 1, '--fresh')],
})
