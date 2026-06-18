const DEFAULT_BACKEND_URL = 'http://127.0.0.1:10081'
const DEFAULT_REPORT_FINDER_URL = 'http://127.0.0.1:8000'
const DEFAULT_PDFAPI_URL = 'http://127.0.0.1:5000'

const BACKEND_PREFIXES = [
  '/api/chat',
  '/api/wiki',
  '/api/analysis',
  '/api/factchecker',
  '/api/tracking',
  '/api/legal',
  '/api/settings',
  '/api/system',
  '/api/downloads',
  '/api/workflow',
  '/api/workspace',
  '/api/pdf',
  '/api/pdf_page',
  '/api/source',
]

function firstEnv(names) {
  for (const name of names) {
    const value = process.env[name]
    if (value && value.trim()) return value.trim()
  }
  return ''
}

function resolveUrl(value, envNames, fallback) {
  return (value || firstEnv(envNames) || fallback).replace(/\/+$/, '')
}

export function createProxyRules(options = {}) {
  const backendUrl = resolveUrl(
    options.backendUrl,
    ['FINSIGHT_BACKEND_URL', 'TRIAL_BACKEND_URL'],
    DEFAULT_BACKEND_URL,
  )
  const reportFinderUrl = resolveUrl(
    options.reportFinderUrl,
    ['FINSIGHT_REPORT_FINDER_URL', 'TRIAL_REPORT_FINDER_URL'],
    DEFAULT_REPORT_FINDER_URL,
  )
  const pdfApiUrl = resolveUrl(
    options.pdfApiUrl,
    ['FINSIGHT_PDFAPI_URL', 'TRIAL_PDFAPI_URL'],
    DEFAULT_PDFAPI_URL,
  )

  const backendPrefixes = [
    ...(options.includeAuth === false ? [] : ['/api/auth']),
    ...(options.includeEval === false ? [] : ['/api/eval']),
    ...BACKEND_PREFIXES,
  ]

  return [
    ...backendPrefixes.map((prefix) => ({ prefix, target: backendUrl })),
    { prefix: '/api', target: reportFinderUrl, rewrite: (url) => url.replace(/^\/api/, '') || '/' },
    { prefix: '/pdfapi', target: pdfApiUrl, rewrite: (url) => url.replace(/^\/pdfapi/, '/api') },
  ]
}

export function createViteProxy(options = {}) {
  return Object.fromEntries(
    createProxyRules(options).map((rule) => [
      rule.prefix,
      {
        target: rule.target,
        changeOrigin: true,
        ...(rule.rewrite ? { rewrite: rule.rewrite } : {}),
      },
    ]),
  )
}
