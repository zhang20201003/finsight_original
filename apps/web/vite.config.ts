import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { createViteProxy } from './scripts/proxy-config.js'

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
    proxy: createViteProxy({ includeAuth: true, includeEval: true }),
  },
})
