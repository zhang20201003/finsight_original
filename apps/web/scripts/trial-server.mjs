import fs from 'node:fs'
import http from 'node:http'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const __dirname = path.dirname(fileURLToPath(import.meta.url))
const rootDir = path.resolve(__dirname, '..')
const distDir = path.join(rootDir, 'dist')
const host = process.env.TRIAL_HOST || '0.0.0.0'
const port = Number(process.env.TRIAL_PORT || 1349)

const proxyRules = [
  { prefix: '/api/eval', target: 'http://127.0.0.1:10081' },
  { prefix: '/api/chat', target: 'http://127.0.0.1:10081' },
  { prefix: '/api/wiki', target: 'http://127.0.0.1:10081' },
  { prefix: '/api/analysis', target: 'http://127.0.0.1:10081' },
  { prefix: '/api/factchecker', target: 'http://127.0.0.1:10081' },
  { prefix: '/api/tracking', target: 'http://127.0.0.1:10081' },
  { prefix: '/api/legal', target: 'http://127.0.0.1:10081' },
  { prefix: '/api/settings', target: 'http://127.0.0.1:10081' },
  { prefix: '/api/system', target: 'http://127.0.0.1:10081' },
  { prefix: '/api/downloads', target: 'http://127.0.0.1:10081' },
  { prefix: '/api/workflow', target: 'http://127.0.0.1:10081' },
  { prefix: '/api/pdf_page', target: 'http://127.0.0.1:10081' },
  { prefix: '/api/source', target: 'http://127.0.0.1:10081' },
  { prefix: '/api', target: 'http://127.0.0.1:8000', rewrite: (url) => url.replace(/^\/api/, '') || '/' },
  { prefix: '/pdfapi', target: 'http://127.0.0.1:5000', rewrite: (url) => url.replace(/^\/pdfapi/, '/api') },
]

const contentTypes = new Map([
  ['.html', 'text/html; charset=utf-8'],
  ['.js', 'text/javascript; charset=utf-8'],
  ['.mjs', 'text/javascript; charset=utf-8'],
  ['.css', 'text/css; charset=utf-8'],
  ['.json', 'application/json; charset=utf-8'],
  ['.svg', 'image/svg+xml'],
  ['.png', 'image/png'],
  ['.jpg', 'image/jpeg'],
  ['.jpeg', 'image/jpeg'],
  ['.gif', 'image/gif'],
  ['.webp', 'image/webp'],
  ['.ico', 'image/x-icon'],
  ['.woff', 'font/woff'],
  ['.woff2', 'font/woff2'],
  ['.ttf', 'font/ttf'],
  ['.map', 'application/json; charset=utf-8'],
])

const hopByHopHeaders = new Set([
  'connection',
  'keep-alive',
  'proxy-authenticate',
  'proxy-authorization',
  'te',
  'trailer',
  'transfer-encoding',
  'upgrade',
])

function json(res, statusCode, body) {
  const payload = JSON.stringify(body, null, 2)
  res.writeHead(statusCode, {
    'content-type': 'application/json; charset=utf-8',
    'content-length': Buffer.byteLength(payload),
    'cache-control': 'no-store',
  })
  res.end(payload)
}

function findProxyRule(urlPath) {
  return proxyRules.find((rule) => urlPath === rule.prefix || urlPath.startsWith(`${rule.prefix}/`))
}

function copyHeaders(headers, hostHeader) {
  const result = {}
  for (const [key, value] of Object.entries(headers)) {
    if (!hopByHopHeaders.has(key.toLowerCase())) {
      result[key] = value
    }
  }
  result.host = hostHeader
  return result
}

function proxyRequest(req, res, rule, parsedUrl) {
  const target = new URL(rule.target)
  const rewrittenPath = rule.rewrite ? rule.rewrite(parsedUrl.pathname) : parsedUrl.pathname
  const targetPath = `${rewrittenPath}${parsedUrl.search}`

  const upstream = http.request(
    {
      protocol: target.protocol,
      hostname: target.hostname,
      port: target.port,
      method: req.method,
      path: targetPath,
      headers: copyHeaders(req.headers, target.host),
      timeout: 10 * 60 * 1000,
    },
    (upstreamRes) => {
      const headers = copyHeaders(upstreamRes.headers, req.headers.host || '')
      delete headers.host
      res.writeHead(upstreamRes.statusCode || 502, headers)
      upstreamRes.pipe(res)
    },
  )

  upstream.on('timeout', () => upstream.destroy(new Error('upstream timeout')))
  upstream.on('error', (error) => {
    if (!res.headersSent) {
      json(res, 502, {
        error: 'Bad Gateway',
        target: rule.target,
        detail: error.message,
      })
      return
    }
    res.destroy(error)
  })

  req.pipe(upstream)
}

function safeFilePath(urlPath) {
  const decoded = decodeURIComponent(urlPath)
  const normalized = path.normalize(decoded).replace(/^(\.\.[/\\])+/, '')
  const filePath = path.join(distDir, normalized)
  if (!filePath.startsWith(distDir)) {
    return null
  }
  return filePath
}

function serveFile(req, res, filePath, cacheControl = 'public, max-age=3600') {
  fs.stat(filePath, (statError, stat) => {
    if (statError || !stat.isFile()) {
      json(res, 404, { error: 'Not Found' })
      return
    }

    const ext = path.extname(filePath).toLowerCase()
    res.writeHead(200, {
      'content-type': contentTypes.get(ext) || 'application/octet-stream',
      'content-length': stat.size,
      'cache-control': cacheControl,
    })

    if (req.method === 'HEAD') {
      res.end()
      return
    }

    fs.createReadStream(filePath).pipe(res)
  })
}

function serveStatic(req, res, parsedUrl) {
  if (req.method !== 'GET' && req.method !== 'HEAD') {
    json(res, 405, { error: 'Method Not Allowed' })
    return
  }

  const requestedPath = parsedUrl.pathname === '/' ? '/index.html' : parsedUrl.pathname
  const filePath = safeFilePath(requestedPath)
  if (!filePath) {
    json(res, 400, { error: 'Bad Request' })
    return
  }

  fs.stat(filePath, (statError, stat) => {
    if (!statError && stat.isFile()) {
      const isHashedAsset = parsedUrl.pathname.startsWith('/assets/')
      serveFile(req, res, filePath, isHashedAsset ? 'public, max-age=31536000, immutable' : 'public, max-age=3600')
      return
    }

    const indexPath = path.join(distDir, 'index.html')
    serveFile(req, res, indexPath, 'no-cache')
  })
}

const server = http.createServer((req, res) => {
  const parsedUrl = new URL(req.url || '/', 'http://trial.local')

  if (parsedUrl.pathname === '/__trial_health') {
    json(res, 200, {
      status: 'ok',
      port,
      distDir,
      proxyRules: proxyRules.map(({ prefix, target }) => ({ prefix, target })),
    })
    return
  }

  const rule = findProxyRule(parsedUrl.pathname)
  if (rule) {
    proxyRequest(req, res, rule, parsedUrl)
    return
  }

  serveStatic(req, res, parsedUrl)
})

server.listen(port, host, () => {
  console.log(`[trial] serving ${distDir}`)
  console.log(`[trial] listening on http://${host}:${port}`)
})
