import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

const defaultAllowedHost = 'arthurmao.synology.me'
const publicHost = process.env.FINSIGHT_PUBLIC_HOST || ''
const publicHmrProtocol = process.env.FINSIGHT_PUBLIC_HMR_PROTOCOL || 'wss'
const publicHmrClientPort = Number(process.env.FINSIGHT_PUBLIC_HMR_CLIENT_PORT || 0) || undefined
const enablePublicHmr = Boolean(publicHost && publicHmrClientPort)
const allowedHosts = Array.from(new Set([defaultAllowedHost, publicHost].filter(Boolean)))

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: '0.0.0.0',
    port: 5173,
    strictPort: true,
    allowedHosts,
    hmr: enablePublicHmr
      ? {
          protocol: publicHmrProtocol,
          host: publicHost,
          clientPort: publicHmrClientPort,
        }
      : undefined,
    proxy: {
      '/api/eval': {
        target: 'http://127.0.0.1:10081',
        changeOrigin: true,
      },
      '/api/chat': {
        target: 'http://127.0.0.1:10081',
        changeOrigin: true,
      },
      '/api/wiki': {
        target: 'http://127.0.0.1:10081',
        changeOrigin: true,
      },
      '/api/analysis': {
        target: 'http://127.0.0.1:10081',
        changeOrigin: true,
      },
      '/api/factchecker': {
        target: 'http://127.0.0.1:10081',
        changeOrigin: true,
      },
      '/api/tracking': {
        target: 'http://127.0.0.1:10081',
        changeOrigin: true,
      },
      '/api/legal': {
        target: 'http://127.0.0.1:10081',
        changeOrigin: true,
      },
      '/api/settings': {
        target: 'http://127.0.0.1:10081',
        changeOrigin: true,
      },
      '/api/system': {
        target: 'http://127.0.0.1:10081',
        changeOrigin: true,
      },
      '/api/downloads': {
        target: 'http://127.0.0.1:10081',
        changeOrigin: true,
      },
      '/api/workflow': {
        target: 'http://127.0.0.1:10081',
        changeOrigin: true,
      },
      '/api/pdf_page': {
        target: 'http://127.0.0.1:10081',
        changeOrigin: true,
      },
      '/api/source': {
        target: 'http://127.0.0.1:10081',
        changeOrigin: true,
      },
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ''),
      },
      '/pdfapi': {
        target: 'http://127.0.0.1:5000',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/pdfapi/, '/api'),
      },
    },
  },
})
