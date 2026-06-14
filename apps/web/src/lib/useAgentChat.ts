import { useCallback, useEffect, useMemo, useSyncExternalStore } from 'react'
import { displayLabelForPrompt } from './quickQuestions'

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
    attachments: [],
    uploadingAttachments: false,
    input: '',
    sending: false,
    composing: false,
    loaded: false,
  }

  private listeners = new Set<Listener>()
  private abortController: AbortController | null = null
  private activeRunId: string | null = null
  private historyPromise: Promise<void> | null = null
  private initializePromise: Promise<void> | null = null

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
      await this.loadHistory()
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
    try {
      const res = await fetch(`${this.apiPrefix}/chat/sessions`)
      if (!res.ok) return this.state.sessions
      const data: ChatSessionSummary[] = await res.json()
      this.setState((prev) => ({ ...prev, sessions: data }))
      return data
    } catch {
      return this.state.sessions
    }
  }

  switchSession = async (sessionId: string) => {
    if (this.state.sending) return
    try {
      const res = await fetch(`${this.apiPrefix}/chat/session/${encodeURIComponent(sessionId)}`, { method: 'POST' })
      if (!res.ok) return
      this.historyPromise = null
      await this.fetchHistory({ force: true })
      await this.loadSessions(true)
    } catch {
      /* ignore */
    }
  }

  private fetchHistory = async ({ force = false }: { force?: boolean } = {}) => {
    if (!force && (this.state.sending || this.state.messages.some((message) => message.streaming))) return
    try {
      const res = await fetch(`${this.apiPrefix}/chat/history`)
      if (!res.ok) return
      const data: HistoryRecord[] = await res.json()
      if (!force && (this.state.sending || this.state.messages.some((message) => message.streaming))) return
      this.setState((prev) => ({
        ...prev,
        loaded: true,
        messages: data.map((m) => ({
          role: m.role as 'user' | 'assistant',
          content: m.role === 'user' ? displayLabelForPrompt(m.content) : m.content,
          createdAt: m.created_at || m.timestamp || undefined,
          attachments: m.attachments || undefined,
        })),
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

    this.setState((prev) => ({ ...prev, uploadingAttachments: true }))
    try {
      const payloadFiles = await Promise.all(selected.map(async (file) => ({
        filename: file.name || 'image',
        content_type: inferredContentType(file),
        data_url: await readFileAsDataUrl(file),
      })))
      const res = await fetch('/api/chat/attachments', {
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
        attachments: [...prev.attachments, ...uploaded].slice(0, MAX_ATTACHMENTS),
      }))
      return uploaded
    } finally {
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

  private async consumeEventStream(res: Response) {
    if (!res.ok) throw new Error('请求失败')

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
              eventName = ''
              continue
            }
            if (eventName === 'progress') {
              this.updateAssistantProgress(payload as AgentProgress)
              eventName = ''
              continue
            }
            if (eventName === 'replace' && typeof payload.content === 'string') {
              this.replaceAssistantContent(payload.content)
              eventName = ''
              continue
            }
            if (eventName === 'tool') {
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
              this.updateAssistantProgress({ status: 'completed', title: '任务完成', percent: 100, source: 'runtime' })
              eventName = ''
              continue
            }
            if (eventName === 'error') {
              this.updateAssistantProgress({ status: 'error', title: '任务异常', detail: payload.message || payload.content, source: 'runtime' })
              eventName = ''
              continue
            }
            if (payload.content) {
              this.appendAssistantDelta(payload.content)
              const inferred = this.inferProgressFromContent(payload.content)
              if (inferred) this.updateAssistantProgress(inferred)
            }
            eventName = ''
          } catch {
            if (data && data !== '[DONE]') {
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
      const activeRes = await fetch(`${this.apiPrefix}/chat/active`)
      if (!activeRes.ok) return
      const active: ActiveRunSnapshot = await activeRes.json()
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
      const streamRes = await fetch(`${this.apiPrefix}/chat/active/stream?offset=${encodeURIComponent(offset)}`, {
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

  sendMessage = async (text?: string, context?: AgentChatContext, displayMessage?: string) => {
    const content = (text || this.state.input).trim()
    const attachments = [...this.state.attachments]
    if ((!content && attachments.length === 0) || this.state.sending || this.state.uploadingAttachments) return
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

    try {
      const res = await fetch(`${this.apiPrefix}/chat/stream`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
        body: JSON.stringify({ message: content || visibleContent, display_message: visibleContent, context, attachments }),
        signal: abort.signal,
      })

      await this.consumeEventStream(res)
      this.finishStreamingMessage()
      await this.fetchHistory({ force: true })
      await this.loadSessions(true)
    } catch (e) {
      this.failStreamingMessage(e as Error)
    } finally {
      this.setState((prev) => ({ ...prev, sending: false }))
      this.abortController = null
      this.activeRunId = null
    }
  }

  clearChat = async () => {
    if (this.state.sending) return
    try {
      await fetch(`${this.apiPrefix}/chat/session`, { method: 'DELETE' })
    } catch {
      /* ignore */
    }
    this.setState((prev) => ({ ...prev, messages: [], loaded: true }))
    await this.loadSessions(true)
  }

  newChat = async () => {
    if (this.state.sending) return
    try {
      await fetch(`${this.apiPrefix}/chat/session`, { method: 'POST' })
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
        await fetch(`${this.apiPrefix}/chat/stop`, { method: 'POST' })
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

export function useAgentChat(apiPrefix: string) {
  const store = useMemo(() => getAgentChatStore(apiPrefix), [apiPrefix])
  const snapshot = useSyncExternalStore(store.subscribe, store.getSnapshot, store.getSnapshot)

  useEffect(() => {
    store.initialize()
  }, [store])

  const sendMessage = useCallback((text?: string, context?: AgentChatContext, displayMessage?: string) => store.sendMessage(text, context, displayMessage), [store])
  const newChat = useCallback(() => store.newChat(), [store])
  const clearChat = useCallback(() => store.clearChat(), [store])
  const refreshHistory = useCallback(() => store.refreshHistory(), [store])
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
    attachments: snapshot.attachments,
    uploadingAttachments: snapshot.uploadingAttachments,
    input: snapshot.input,
    setInput,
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
