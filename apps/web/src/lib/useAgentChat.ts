import { useCallback, useEffect, useMemo, useSyncExternalStore } from 'react'
import { displayLabelForPrompt } from './quickQuestions'
import { fetchWithAuth } from './fetchWithAuth'

export interface AgentAttachment {
  id: string
  filename: string
  content_type: string
  size: number
  path: string
  url?: string
  kind: 'image' | 'document'
}

export interface AgentMessage {
  role: 'user' | 'assistant'
  content: string
  createdAt?: string
  streaming?: boolean
  progress?: AgentProgress
  attachments?: AgentAttachment[]
}

export type AgentProgressStatus = 'queued' | 'running' | 'completed' | 'error' | 'stopped'

export interface AgentProgress {
  status: AgentProgressStatus
  title: string
  detail?: string
  current?: number
  total?: number
  percent?: number
  source?: string
  tool?: string
  updated_at?: string
}

export interface AgentChatContext {
  company?: {
    code?: string
    name?: string
    dir?: string
  }
  report?: {
    type?: string
    title?: string
    filename?: string
    url?: string
    mtime?: string
  }
  page?: {
    title?: string
  }
}

interface HistoryRecord {
  role: string
  content: string
  created_at?: string | null
  timestamp?: string | null
  attachments?: AgentAttachment[] | null
}

export interface ChatSessionSummary {
  session_id: string
  title: string
  preview: string
  message_count: number
  first_message_at: string | null
  last_message_at: string | null
  current: boolean
}

interface AgentChatSnapshot {
  messages: AgentMessage[]
  sessions: ChatSessionSummary[]
  currentSessionId: string | null
  loadingSessions: boolean
  sessionsLoaded: boolean
  attachments: AgentAttachment[]
  uploadingAttachments: boolean
  input: string
  sending: boolean
  composing: boolean
  loaded: boolean
}

interface ActiveRunSnapshot {
  running: boolean
  status?: string
  run_id?: string
  session_id?: string
  content?: string
  progress?: AgentProgress
  event_count?: number
  started_at?: string
  updated_at?: string
  diagnostic?: {
    scope?: 'session' | 'profile'
    profile?: string
    profile_label?: string
    severity?: 'info' | 'warning' | 'error'
    issue?: string
    title?: string
    detail?: string
    recovery_action?: string
  }
}

type Listener = () => void

function nowIso() {
  return new Date().toISOString()
}

const MAX_ATTACHMENTS = 6
const MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024
const MAX_DOCUMENT_ATTACHMENT_BYTES = 25 * 1024 * 1024
const SESSION_FETCH_TIMEOUT_MS = 8000
const SUPPORTED_DOCUMENT_TYPES = new Set([
  'application/pdf',
  'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
  'application/msword',
  'text/markdown',
  'text/x-markdown',
  'text/plain',
  'text/csv',
  'application/json',
  'application/rtf',
  'text/rtf',
])
const DOCUMENT_CONTENT_TYPES_BY_EXT: Record<string, string> = {
  pdf: 'application/pdf',
  docx: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
  doc: 'application/msword',
  md: 'text/markdown',
  markdown: 'text/markdown',
  txt: 'text/plain',
  csv: 'text/csv',
  json: 'application/json',
  rtf: 'application/rtf',
}

function extensionOf(filename: string) {
  return (filename.split('.').pop() || '').toLowerCase()
}

function inferredContentType(file: File) {
  return file.type || DOCUMENT_CONTENT_TYPES_BY_EXT[extensionOf(file.name)] || 'application/octet-stream'
}

function isSupportedAttachment(file: File) {
  const type = inferredContentType(file)
  return type.startsWith('image/') || SUPPORTED_DOCUMENT_TYPES.has(type)
}

function readFileAsDataUrl(file: File) {
  return new Promise<string>((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result || ''))
    reader.onerror = () => reject(reader.error || new Error('图片读取失败'))
    reader.readAsDataURL(file)
  })
}

function createTempAttachmentId() {
  return typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function'
    ? `tmp-${crypto.randomUUID()}`
    : `tmp-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`
}

function stripRenderedAttachmentMarkdown(content: string, attachments?: AgentAttachment[] | null) {
  if (!attachments?.length) return content
  const attachmentNames = new Set(attachments.map((item) => item.filename).filter(Boolean))
  return content
    .split('\n')
    .filter((line) => {
      const text = line.trim()
      const imageMatch = text.match(/^!\[(?:图片|image):\s*([^\]]+)\]\((?:\/api\/chat\/attachments\/|https?:\/\/[^)]+\/api\/chat\/attachments\/)[^)]+\)$/i)
      if (imageMatch) return !attachmentNames.has(imageMatch[1])
      const fileMatch = text.match(/^\[(?:文档|document):\s*([^\]]+)\]\((?:\/api\/chat\/attachments\/|https?:\/\/[^)]+\/api\/chat\/attachments\/)[^)]+\)$/i)
      if (fileMatch) return !attachmentNames.has(fileMatch[1])
      return true
    })
    .join('\n')
    .trim()
}

function hasVisibleMessagePayload(message: AgentMessage | HistoryRecord) {
  return Boolean(message.content?.trim() || message.attachments?.length)
}

function hasVisibleSessionPayload(session: ChatSessionSummary) {
  return Number(session.message_count || 0) > 0
    && Boolean(session.title?.trim() || session.preview?.trim())
}

function isFileSearchCommand(preview?: string | null) {
  const text = String(preview || '').trim()
  return /(^|\s)(rg|grep|find)\s/.test(text)
    || text.includes('resolve_company.py')
    || text.includes('note_detail_lookup.py')
    || text.includes('/home/maoyd/wiki/')
}

function toolDisplayName(tool?: string | null, preview?: string | null) {
  const name = String(tool || '').trim()
  if (name === 'search_files') return 'Search file'
  if (name === 'read_file') return 'Read file'
  if (name === 'terminal' && isFileSearchCommand(preview)) return 'Search file'
  if (name === 'execute_code') return 'Code execution'
  if (!name) return '工具'
  return name
}

class AgentChatStore {
  private readonly apiPrefix: string

  private state: AgentChatSnapshot = {
    messages: [],
    sessions: [],
    currentSessionId: null,
    loadingSessions: false,
    sessionsLoaded: false,
    attachments: [],
    uploadingAttachments: false,
    input: '',
    sending: false,
    composing: false,
    loaded: false,
  }

  private listeners = new Set<Listener>()
  private abortController: AbortController | null = null
  private sessionsAbortController: AbortController | null = null
  private activeRunId: string | null = null
  private firstEventTimer: ReturnType<typeof setTimeout> | null = null
  private historyPromise: Promise<void> | null = null
  private initializePromise: Promise<void> | null = null
  private sessionsPromise: Promise<ChatSessionSummary[]> | null = null

  constructor(apiPrefix: string) {
    this.apiPrefix = apiPrefix
  }

  subscribe = (listener: Listener) => {
    this.listeners.add(listener)
    return () => this.listeners.delete(listener)
  }

  getSnapshot = () => this.state

  private setState(updater: AgentChatSnapshot | ((prev: AgentChatSnapshot) => AgentChatSnapshot)) {
    this.state = typeof updater === 'function' ? updater(this.state) : updater
    this.listeners.forEach((listener) => listener())
  }

  private setCurrentSession(sessionId?: string | null) {
    const nextSessionId = sessionId || null
    this.setState((prev) => ({
      ...prev,
      currentSessionId: nextSessionId,
      sessions: prev.sessions.map((session) => ({
        ...session,
        current: Boolean(nextSessionId && session.session_id === nextSessionId),
      })),
    }))
  }

  private historyUrl(sessionId = this.state.currentSessionId) {
    if (!sessionId) return `${this.apiPrefix}/chat/history`
    return `${this.apiPrefix}/chat/history?session_id=${encodeURIComponent(sessionId)}`
  }

  private activeUrl(path: string, sessionId = this.state.currentSessionId, extra = '') {
    const params = new URLSearchParams()
    if (sessionId) params.set('session_id', sessionId)
    if (extra) {
      const extraParams = new URLSearchParams(extra)
      extraParams.forEach((value, key) => params.set(key, value))
    }
    const query = params.toString()
    return `${this.apiPrefix}${path}${query ? `?${query}` : ''}`
  }

  loadHistory = async () => {
    if (this.state.loaded || this.state.messages.length > 0 || this.state.sending) return
    if (this.historyPromise) return this.historyPromise
    this.historyPromise = this.fetchHistory().finally(() => {
      this.historyPromise = null
    })
    return this.historyPromise
  }

  initialize = async () => {
    if (this.initializePromise) return this.initializePromise
    this.initializePromise = (async () => {
      await Promise.allSettled([this.loadSessions(), this.loadHistory()])
      await this.resumeActiveRun()
    })().finally(() => {
      this.initializePromise = null
    })
    return this.initializePromise
  }

  refreshHistory = async () => {
    if (this.state.sending) return this.state.messages.length
    this.historyPromise = null
    await this.fetchHistory({ force: true })
    return this.state.messages.length
  }

  loadSessions = async (force = false) => {
    if (this.state.sending && !force) return this.state.sessions
    if (this.sessionsPromise && !force) return this.sessionsPromise
    this.sessionsAbortController?.abort()
    const abort = new AbortController()
    const timeoutId = setTimeout(() => abort.abort(), SESSION_FETCH_TIMEOUT_MS)
    this.sessionsAbortController = abort
    this.setState((prev) => ({ ...prev, loadingSessions: true }))
    const promise = this.fetchSessions(abort.signal).finally(() => {
      clearTimeout(timeoutId)
      if (this.sessionsAbortController === abort) {
        this.sessionsAbortController = null
        this.sessionsPromise = null
        this.setState((prev) => ({ ...prev, loadingSessions: false }))
      }
    })
    this.sessionsPromise = promise
    return promise
  }

  private fetchSessions = async (signal?: AbortSignal) => {
    try {
      const res = await fetchWithAuth(`${this.apiPrefix}/chat/sessions`, { signal })
      if (!res.ok) return this.state.sessions
      const data = await res.json()
      const sessions: ChatSessionSummary[] = (Array.isArray(data) ? data : data.sessions || []).filter(hasVisibleSessionPayload)
      const visibleSessionIds = new Set(sessions.map((session) => session.session_id))
      const currentSessionId = sessions.find((session) => session.current)?.session_id
        || (this.state.currentSessionId && visibleSessionIds.has(this.state.currentSessionId) ? this.state.currentSessionId : null)
        || sessions[0]?.session_id
        || null
      this.setState((prev) => ({
        ...prev,
        currentSessionId,
        sessions: sessions.map((session) => ({
          ...session,
          current: Boolean(currentSessionId && session.session_id === currentSessionId),
        })),
        sessionsLoaded: true,
      }))
      return sessions
    } catch {
      return this.state.sessions
    }
  }

  switchSession = async (sessionId: string) => {
    if (this.state.sending) return
    try {
      const res = await fetchWithAuth(`${this.apiPrefix}/chat/session/${encodeURIComponent(sessionId)}`, { method: 'POST' })
      if (!res.ok) return
      this.setCurrentSession(sessionId)
      this.historyPromise = null
      await this.fetchHistory({ force: true, sessionId })
      await this.loadSessions(true)
    } catch {
      /* ignore */
    }
  }

  private fetchHistory = async ({ force = false, sessionId }: { force?: boolean; sessionId?: string | null } = {}) => {
    if (!force && (this.state.sending || this.state.messages.some((message) => message.streaming))) return
    try {
      const res = await fetchWithAuth(this.historyUrl(sessionId))
      if (!res.ok) return
      const payload = await res.json()
      const data: HistoryRecord[] = Array.isArray(payload) ? payload : payload.messages || []
      const responseSessionId = Array.isArray(payload) ? sessionId : payload.session_id
      if (!force && (this.state.sending || this.state.messages.some((message) => message.streaming))) return
      this.setState((prev) => ({
        ...prev,
        loaded: true,
        currentSessionId: responseSessionId || prev.currentSessionId,
        sessions: responseSessionId
          ? prev.sessions.map((session) => ({ ...session, current: session.session_id === responseSessionId }))
          : prev.sessions,
        messages: data.map((m) => {
          const attachments = m.attachments || undefined
          const content = stripRenderedAttachmentMarkdown(m.content, attachments)
          return {
            role: m.role as 'user' | 'assistant',
            content: m.role === 'user' ? displayLabelForPrompt(content) : content,
            createdAt: m.created_at || m.timestamp || undefined,
            attachments,
          }
        }).filter(hasVisibleMessagePayload),
      }))
    } catch {
      /* ignore */
    }
  }

  setInput = (input: string) => {
    this.setState((prev) => ({ ...prev, input }))
  }

  setComposing = (composing: boolean) => {
    this.setState((prev) => ({ ...prev, composing }))
  }

  uploadAttachments = async (files: FileList | File[]) => {
    if (this.state.sending) return this.state.attachments
    const incoming = Array.from(files).filter(Boolean)
    if (!incoming.length) return this.state.attachments
    const available = Math.max(0, MAX_ATTACHMENTS - this.state.attachments.length)
    if (available <= 0) throw new Error(`每条消息最多上传 ${MAX_ATTACHMENTS} 个附件`)

    const selected = incoming.slice(0, available)
    for (const file of selected) {
      const contentType = inferredContentType(file)
      if (!isSupportedAttachment(file)) throw new Error('目前支持图片、PDF、Word、Markdown、TXT、CSV、JSON 和 RTF')
      const maxBytes = contentType.startsWith('image/') ? MAX_ATTACHMENT_BYTES : MAX_DOCUMENT_ATTACHMENT_BYTES
      if (file.size > maxBytes) {
        const limit = Math.floor(maxBytes / 1024 / 1024)
        throw new Error(`单个附件不能超过 ${limit}MB`)
      }
    }

    const prepared = selected.map((file) => {
      const contentType = inferredContentType(file)
      const previewUrl = URL.createObjectURL(file)
      const tempAttachment: AgentAttachment = {
        id: createTempAttachmentId(),
        filename: file.name || 'image',
        content_type: contentType,
        size: file.size,
        path: file.name || 'local-file',
        url: previewUrl,
        kind: contentType.startsWith('image/') ? 'image' : 'document',
      }
      return {
        previewUrl,
        tempAttachment,
        payloadPromise: readFileAsDataUrl(file).then((data_url) => ({
          filename: file.name || 'image',
          content_type: contentType,
          data_url,
        })),
      }
    })
    const tempAttachments = prepared.map((item) => item.tempAttachment)
    const tempIds = new Set(tempAttachments.map((item) => item.id))
    this.setState((prev) => ({
      ...prev,
      uploadingAttachments: true,
      attachments: [...prev.attachments, ...tempAttachments].slice(0, MAX_ATTACHMENTS),
    }))
    try {
      const payloadFiles = await Promise.all(prepared.map((item) => item.payloadPromise))
      const res = await fetchWithAuth('/api/chat/attachments', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ files: payloadFiles }),
      })
      if (!res.ok) {
        let detail = '附件上传失败'
        try {
          const body = await res.json()
          detail = body.detail || body.message || detail
        } catch {
          /* ignore */
        }
        throw new Error(detail)
      }
      const data: { attachments?: AgentAttachment[] } = await res.json()
      const uploaded = data.attachments || []
      this.setState((prev) => ({
        ...prev,
        attachments: prev.attachments
          .flatMap((item) => {
            if (!tempIds.has(item.id)) return [item]
            const index = tempAttachments.findIndex((temp) => temp.id === item.id)
            return uploaded[index] ? [uploaded[index]] : []
          })
          .slice(0, MAX_ATTACHMENTS),
      }))
      return uploaded
    } catch (error) {
      this.setState((prev) => ({
        ...prev,
        attachments: prev.attachments.filter((item) => !tempIds.has(item.id)),
      }))
      throw error
    } finally {
      prepared.forEach((item) => URL.revokeObjectURL(item.previewUrl))
      this.setState((prev) => ({ ...prev, uploadingAttachments: false }))
    }
  }

  removeAttachment = (id: string) => {
    this.setState((prev) => ({
      ...prev,
      attachments: prev.attachments.filter((item) => item.id !== id),
    }))
  }

  private appendAssistantDelta(content: string) {
    if (!content) return
    this.setState((prev) => {
      const last = prev.messages[prev.messages.length - 1]
      if (last?.role === 'assistant') {
        return {
          ...prev,
          messages: [...prev.messages.slice(0, -1), { ...last, content: last.content + content }],
        }
      }
      return {
        ...prev,
        messages: [...prev.messages, { role: 'assistant', content, createdAt: nowIso(), streaming: true }],
      }
    })
  }

  private replaceAssistantContent(content: string) {
    this.setState((prev) => {
      const last = prev.messages[prev.messages.length - 1]
      if (last?.role === 'assistant') {
        return {
          ...prev,
          messages: [...prev.messages.slice(0, -1), { ...last, content }],
        }
      }
      return {
        ...prev,
        messages: [...prev.messages, { role: 'assistant', content, createdAt: nowIso(), streaming: true }],
      }
    })
  }

  private updateAssistantProgress(progress: AgentProgress) {
    this.setState((prev) => {
      const last = prev.messages[prev.messages.length - 1]
      if (last?.role === 'assistant') {
        return {
          ...prev,
          messages: [...prev.messages.slice(0, -1), { ...last, progress }],
        }
      }
      return {
        ...prev,
        messages: [...prev.messages, { role: 'assistant', content: '', createdAt: nowIso(), streaming: true, progress }],
      }
    })
  }

  private clearFirstEventTimer() {
    if (this.firstEventTimer) {
      clearTimeout(this.firstEventTimer)
      this.firstEventTimer = null
    }
  }

  private startFirstEventTimer() {
    this.clearFirstEventTimer()
    this.firstEventTimer = setTimeout(() => {
      this.updateAssistantProgress({
        status: 'running',
        title: '等待模型首轮输出',
        detail: '本地模型正在读取上下文并生成首轮结果；如需停止，可点击停止按钮。',
        percent: 8,
        source: 'runtime',
      })
    }, 8000)
  }

  private inferProgressFromContent(content: string): AgentProgress | null {
    const lines = content.split('\n').slice(-12).reverse()
    for (const raw of lines) {
      const line = raw.trim()
      const match = line.match(/(?:\[[^\]]+\]\s*)?\[(\d{1,3})\/(\d{1,3})\]\s*(.+)/)
      if (!match) continue
      const current = Number(match[1])
      const total = Number(match[2])
      const body = match[3].replace(/\s+\[[█░▓▒#=\-\s]{3,}\]\s*/, ' · ')
      const [title, ...detailParts] = body.split(' · ')
      return {
        status: current >= total ? 'completed' : 'running',
        title: title.trim() || '正在执行任务',
        detail: detailParts.join(' · ').trim() || undefined,
        current,
        total,
        percent: total > 0 ? Math.max(0, Math.min(100, Math.round((current / total) * 100))) : undefined,
        source: 'agent_output',
      }
    }
    return null
  }

  private finishStreamingMessage() {
    this.setState((prev) => {
      const last = prev.messages[prev.messages.length - 1]
      if (last?.role === 'assistant') {
        return {
          ...prev,
          messages: [
            ...prev.messages.slice(0, -1),
            { ...last, streaming: false, progress: last.progress ? { ...last.progress, status: last.progress.status === 'error' ? 'error' : 'completed', percent: 100 } : last.progress },
          ],
        }
      }
      return prev
    })
  }

  private failStreamingMessage(error: Error) {
    this.setState((prev) => {
      const last = prev.messages[prev.messages.length - 1]
      if (last?.role === 'assistant') {
        return {
          ...prev,
          messages: [
            ...prev.messages.slice(0, -1),
            {
              ...last,
              content:
                error.name === 'AbortError'
                  ? last.content || '[已停止]'
                  : `[错误] ${error.message}`,
              streaming: false,
            },
          ],
        }
      }
      return prev
    })
  }

  private async responseErrorMessage(res: Response, fallback: string) {
    try {
      const payload = await res.json()
      const detail = payload?.detail
      if (typeof detail === 'string') return detail
      if (detail && typeof detail === 'object') return detail.message || detail.error || fallback
      return payload?.message || payload?.error || fallback
    } catch {
      const text = await res.text().catch(() => '')
      return text || fallback
    }
  }

  private async consumeEventStream(res: Response) {
    if (!res.ok) throw new Error(await this.responseErrorMessage(res, `请求失败（HTTP ${res.status}）`))

    const reader = res.body?.getReader()
    if (!reader) throw new Error('不支持流式响应')

    const decoder = new TextDecoder()
    let buffer = ''
    let eventName = ''

    while (true) {
      const result = await reader.read()
      if (result.done) break
      buffer += decoder.decode(result.value, { stream: true })
      const lines = buffer.split('\n')
      buffer = lines.pop() || ''

      for (const line of lines) {
        const trimmed = line.trim()
        if (!trimmed || trimmed.startsWith(':')) continue

        if (trimmed.startsWith('event:')) {
          eventName = trimmed.slice(6).trim()
          continue
        }

        if (trimmed.startsWith('data:')) {
          const data = trimmed.slice(5).trim()
          if (data === '[DONE]') continue
          try {
            const payload = JSON.parse(data)
            if (eventName === 'run' && payload.run_id) {
              this.activeRunId = payload.run_id
              if (payload.session_id) this.setCurrentSession(payload.session_id)
              this.startFirstEventTimer()
              eventName = ''
              continue
            }
            if (eventName === 'progress') {
              if (payload?.title === '任务已启动') {
                this.startFirstEventTimer()
              } else {
                this.clearFirstEventTimer()
              }
              this.updateAssistantProgress(payload as AgentProgress)
              eventName = ''
              continue
            }
            if (eventName === 'replace' && typeof payload.content === 'string') {
              this.clearFirstEventTimer()
              this.replaceAssistantContent(payload.content)
              eventName = ''
              continue
            }
            if (eventName === 'tool') {
              this.clearFirstEventTimer()
              const displayTool = toolDisplayName(payload.tool, payload.preview)
              const toolProgress: AgentProgress = {
                status: payload.error ? 'error' : 'running',
                title: payload.status === 'completed' ? `${displayTool} 执行完成` : `正在执行 ${displayTool}`,
                detail: payload.preview || (payload.duration ? `耗时 ${payload.duration}s` : undefined),
                source: 'tool',
                tool: displayTool,
              }
              this.updateAssistantProgress(toolProgress)
              eventName = ''
              continue
            }
            if (eventName === 'reasoning' && payload.text) {
              this.clearFirstEventTimer()
              this.updateAssistantProgress({
                status: 'running',
                title: '正在推理',
                detail: String(payload.text).slice(0, 180),
                source: 'reasoning',
              })
              eventName = ''
              continue
            }
            if (eventName === 'done') {
              this.clearFirstEventTimer()
              if (typeof payload.content === 'string') {
                this.replaceAssistantContent(payload.content)
              }
              this.updateAssistantProgress({ status: 'completed', title: '任务完成', percent: 100, source: 'runtime' })
              eventName = ''
              continue
            }
            if (eventName === 'error') {
              this.clearFirstEventTimer()
              this.updateAssistantProgress({ status: 'error', title: '任务异常', detail: payload.message || payload.content, source: 'runtime' })
              eventName = ''
              continue
            }
            if (payload.content) {
              this.clearFirstEventTimer()
              this.appendAssistantDelta(payload.content)
              const inferred = this.inferProgressFromContent(payload.content)
              if (inferred) this.updateAssistantProgress(inferred)
            }
            eventName = ''
          } catch {
            if (data && data !== '[DONE]') {
              this.clearFirstEventTimer()
              this.appendAssistantDelta(data)
            }
            eventName = ''
          }
        }
      }
    }
  }

  private resumeActiveRun = async () => {
    if (this.state.sending || this.state.messages.some((message) => message.streaming)) return
    try {
      const activeRes = await fetchWithAuth(this.activeUrl('/chat/active'))
      if (!activeRes.ok) return
      const active: ActiveRunSnapshot = await activeRes.json()
      if (active.session_id) this.setCurrentSession(active.session_id)
      if (!active.running || !active.run_id) {
        const diagnostic = active.diagnostic
        if (diagnostic?.detail && diagnostic.scope !== 'profile') {
          const content = [
            `[${diagnostic.title || '运行状态'}] ${diagnostic.detail}`,
            diagnostic.recovery_action ? `建议：${diagnostic.recovery_action}` : '',
          ].filter(Boolean).join('\n\n')
          this.setState((prev) => {
            const last = prev.messages[prev.messages.length - 1]
            if (last?.role === 'assistant' && last.content === content) return prev
            return {
              ...prev,
              loaded: true,
              messages: [...prev.messages.filter((message) => !message.streaming), { role: 'assistant', content, createdAt: nowIso() }],
            }
          })
          return
        }
        await this.fetchHistory({ force: true })
        return
      }

      const abort = new AbortController()
      this.abortController = abort
      this.activeRunId = active.run_id
      this.setState((prev) => ({
        ...prev,
        sending: true,
        loaded: true,
        messages: [
          ...prev.messages.filter((message) => !message.streaming),
          { role: 'assistant', content: active.content || '', createdAt: active.started_at || nowIso(), streaming: true },
        ],
      }))
      if (active.progress) this.updateAssistantProgress(active.progress)

      const offset = Math.max(0, active.event_count || 0)
      const streamRes = await fetchWithAuth(this.activeUrl('/chat/active/stream', active.session_id || this.state.currentSessionId, `offset=${encodeURIComponent(String(offset))}`), {
        headers: { Accept: 'text/event-stream' },
        signal: abort.signal,
      })
      await this.consumeEventStream(streamRes)
      this.finishStreamingMessage()
      await this.fetchHistory({ force: true })
      await this.loadSessions(true)
    } catch (e) {
      if ((e as Error).name !== 'AbortError') {
        this.finishStreamingMessage()
        this.setState((prev) => ({ ...prev, sending: false }))
        await this.fetchHistory({ force: true })
      }
    } finally {
      this.setState((prev) => ({ ...prev, sending: false }))
      this.abortController = null
      this.activeRunId = null
    }
  }

  private reconnectActiveRun = async () => {
    const activeRes = await fetchWithAuth(this.activeUrl('/chat/active'))
    if (!activeRes.ok) return false
    const active: ActiveRunSnapshot = await activeRes.json()
    if (active.session_id) this.setCurrentSession(active.session_id)
    if (!active.run_id) return false
    if (!active.running) {
      if (active.content) this.replaceAssistantContent(active.content)
      if (active.progress) this.updateAssistantProgress(active.progress)
      await this.fetchHistory({ force: true })
      return true
    }
    this.activeRunId = active.run_id
    if (active.progress) this.updateAssistantProgress(active.progress)
    const offset = Math.max(0, active.event_count || 0)
    const streamRes = await fetchWithAuth(this.activeUrl('/chat/active/stream', active.session_id || this.state.currentSessionId, `offset=${encodeURIComponent(String(offset))}`), {
      headers: { Accept: 'text/event-stream' },
      signal: this.abortController?.signal,
    })
    await this.consumeEventStream(streamRes)
    return true
  }

  private recoverCompletedRunFromHistory = async (messageCountBeforeSend: number) => {
    const pendingMessages = this.state.messages
    await this.fetchHistory({ force: true })
    const last = this.state.messages[this.state.messages.length - 1]
    const recovered = this.state.messages.length >= messageCountBeforeSend + 2 && last?.role === 'assistant' && !last.streaming
    if (!recovered) {
      this.setState((prev) => ({ ...prev, messages: pendingMessages }))
    }
    return recovered
  }

  sendMessage = async (text?: string, context?: AgentChatContext, displayMessage?: string) => {
    const content = (text || this.state.input).trim()
    const attachments = [...this.state.attachments]
    if ((!content && attachments.length === 0) || this.state.sending || this.state.uploadingAttachments) return
    const messageCountBeforeSend = this.state.messages.length
    const visibleContent = (displayMessage || content).trim() || (attachments.length ? '请分析这些附件' : content)
    const userCreatedAt = nowIso()
    const assistantCreatedAt = nowIso()

    this.setState((prev) => ({
      ...prev,
      input: '',
      attachments: [],
      sending: true,
      messages: [
        ...prev.messages,
        { role: 'user', content: visibleContent, createdAt: userCreatedAt, attachments },
        { role: 'assistant', content: '', createdAt: assistantCreatedAt, streaming: true, progress: { status: 'queued', title: '任务已提交', detail: '正在连接智能体', percent: 0, source: 'runtime' } },
      ],
    }))
    const abort = new AbortController()
    this.abortController = abort
    const payload = {
      message: content || visibleContent,
      session_id: this.state.currentSessionId,
      display_message: visibleContent,
      context,
      attachments,
    }

    try {
      const res = await fetchWithAuth(`${this.apiPrefix}/chat/stream`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
        body: JSON.stringify(payload),
        signal: abort.signal,
      })

      await this.consumeEventStream(res)
      this.finishStreamingMessage()
      await this.fetchHistory({ force: true })
      await this.loadSessions(true)
    } catch (e) {
      const error = e as Error
      if (error.name === 'AbortError') {
        this.failStreamingMessage(error)
        return
      }
      this.updateAssistantProgress({
        status: 'running',
        title: '正在恢复状态流',
        detail: this.activeRunId
          ? '后台 Hermes run 已创建，正在重新连接工具调用状态。'
          : '连接中断，正在检查后台 Hermes run 是否已经启动。',
        source: 'runtime',
      })
      try {
        const reconnected = await this.reconnectActiveRun()
        const recoveredFromHistory = reconnected ? false : await this.recoverCompletedRunFromHistory(messageCountBeforeSend)
        if (!reconnected && !recoveredFromHistory) {
          this.failStreamingMessage(error)
          return
        }
        this.finishStreamingMessage()
        await this.fetchHistory({ force: true })
        await this.loadSessions(true)
      } catch (reconnectError) {
        this.failStreamingMessage(reconnectError as Error)
        return
      }
    } finally {
      this.clearFirstEventTimer()
      this.setState((prev) => ({ ...prev, sending: false }))
      this.abortController = null
      this.activeRunId = null
    }
  }

  clearChat = async () => {
    if (this.state.sending) return
    try {
      const res = await fetchWithAuth(this.activeUrl('/chat/session'), { method: 'DELETE' })
      if (res.ok) {
        const data = await res.json().catch(() => null)
        if (data?.session_id) this.setCurrentSession(data.session_id)
      }
    } catch {
      /* ignore */
    }
    this.setState((prev) => ({ ...prev, messages: [], loaded: true }))
    await this.loadSessions(true)
  }

  newChat = async () => {
    if (this.state.sending) return
    try {
      const res = await fetchWithAuth(`${this.apiPrefix}/chat/session`, { method: 'POST' })
      if (res.ok) {
        const data = await res.json().catch(() => null)
        if (data?.session_id) this.setCurrentSession(data.session_id)
      }
    } catch {
      /* ignore */
    }
    this.historyPromise = null
    this.setState((prev) => ({ ...prev, messages: [], input: '', loaded: true }))
    await this.loadSessions(true)
  }

  stop = async () => {
    if (this.activeRunId) {
      try {
        await fetchWithAuth(this.activeUrl('/chat/stop'), { method: 'POST' })
      } catch {
        /* ignore */
      }
    }
    this.abortController?.abort()
  }
}

const stores = new Map<string, AgentChatStore>()

function getAgentChatStore(apiPrefix: string) {
  const key = apiPrefix.replace(/\/$/, '')
  let store = stores.get(key)
  if (!store) {
    store = new AgentChatStore(key)
    stores.set(key, store)
  }
  return store
}

interface UseAgentChatOptions {
  autoInitialize?: boolean
}

export function useAgentChat(apiPrefix: string, options: UseAgentChatOptions = {}) {
  const { autoInitialize = true } = options
  const store = useMemo(() => getAgentChatStore(apiPrefix), [apiPrefix])
  const snapshot = useSyncExternalStore(store.subscribe, store.getSnapshot, store.getSnapshot)

  useEffect(() => {
    if (autoInitialize) store.initialize()
  }, [autoInitialize, store])

  const sendMessage = useCallback((text?: string, context?: AgentChatContext, displayMessage?: string) => store.sendMessage(text, context, displayMessage), [store])
  const newChat = useCallback(() => store.newChat(), [store])
  const clearChat = useCallback(() => store.clearChat(), [store])
  const refreshHistory = useCallback(() => store.refreshHistory(), [store])
  const initialize = useCallback(() => store.initialize(), [store])
  const loadSessions = useCallback(() => store.loadSessions(), [store])
  const switchSession = useCallback((sessionId: string) => store.switchSession(sessionId), [store])
  const stop = useCallback(() => store.stop(), [store])
  const setInput = useCallback((value: string) => store.setInput(value), [store])
  const setComposing = useCallback((value: boolean) => store.setComposing(value), [store])
  const uploadAttachments = useCallback((files: FileList | File[]) => store.uploadAttachments(files), [store])
  const removeAttachment = useCallback((id: string) => store.removeAttachment(id), [store])

  return {
    messages: snapshot.messages,
    sessions: snapshot.sessions,
    loadingSessions: snapshot.loadingSessions,
    sessionsLoaded: snapshot.sessionsLoaded,
    attachments: snapshot.attachments,
    uploadingAttachments: snapshot.uploadingAttachments,
    input: snapshot.input,
    setInput,
    initialize,
    sending: snapshot.sending,
    composing: snapshot.composing,
    setComposing,
    sendMessage,
    newChat,
    refreshHistory,
    loadSessions,
    switchSession,
    clearChat,
    stop,
    uploadAttachments,
    removeAttachment,
  }
}
