import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Search, Bell, Menu, Loader2, FileText, CheckCheck, Download, Sparkles, LogOut } from 'lucide-react'
import { useAuth } from '../../pages/Login'
import { apiJson } from '../../lib/apiClient'

interface TopbarProps { sidebarCollapsed: boolean; onMenuClick: () => void; onSidebarToggle: () => void }
interface SearchResult { id: string; type: string; typeLabel: string; code: string; name: string; filename: string; pageUrl: string; mtime: string }
interface PdfTask { task_id: string; filename: string; status: string; stage?: string; created_at: string; markdown_ready?: boolean }
interface DownloadedReport { id: string; company: string; category: string; filename: string; relativePath: string; mtime: string }
interface WorkspaceArtifact { id: number | string; type: string; key?: string; title: string; path: string; source?: string; createdAt?: string; created_at?: string }

type NoticeKind = 'agent' | 'parse' | 'download'
type Notice = { id: string; kind: NoticeKind; title: string; body: string; time: string; to: string }

const READ_NOTICE_KEY = 'finsight_read_notice_ids'
const NOTICE_BASELINE_KEY = 'finsight_notice_baseline_ready'
const NOTICES_INITIAL_DELAY_MS = 5000
const TERMINAL_DONE = new Set(['completed', 'success', 'done', 'finished'])

function scheduleTopbarIdleWork(callback: () => void) {
  if (typeof window === 'undefined') return () => {}
  let cancelled = false
  let idleId = 0
  const timerId = window.setTimeout(() => {
    if (cancelled) return
    if ('requestIdleCallback' in window) {
      idleId = window.requestIdleCallback(() => {
        if (!cancelled) callback()
      }, { timeout: 3000 })
    } else {
      callback()
    }
  }, NOTICES_INITIAL_DELAY_MS)

  return () => {
    cancelled = true
    window.clearTimeout(timerId)
    if (idleId && 'cancelIdleCallback' in window) window.cancelIdleCallback(idleId)
  }
}

function formatTime(value: string) {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  return date.toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
}

function readNoticeIds() {
  try {
    const saved = localStorage.getItem(READ_NOTICE_KEY)
    const parsed = saved ? JSON.parse(saved) : []
    return Array.isArray(parsed) ? parsed.filter((item) => typeof item === 'string') : []
  } catch {
    return []
  }
}

function cleanFilename(value = '') {
  return value.replace(/\.pdf$/i, '').replace(/\.html$/i, '')
}

function roleLabel(role?: string) {
  return ({
    super_admin: '超级管理员',
    admin: '管理员',
    analyst: '分析师',
    reviewer: '复核员',
    viewer: '普通用户',
  } as Record<string, string>)[role || ''] || role || '用户'
}

function isAdminRole(role?: string) {
  return role === 'admin' || role === 'super_admin'
}

function artifactKind(item: WorkspaceArtifact): NoticeKind {
  const type = (item.type || '').toLowerCase()
  if (type.includes('download')) return 'download'
  if (type.includes('parse')) return 'parse'
  return 'agent'
}

function artifactTarget(item: WorkspaceArtifact) {
  const kind = artifactKind(item)
  if (kind === 'download') return `/search?download=${encodeURIComponent(item.path || item.key || '')}`
  if (kind === 'parse') return `/parse?task=${encodeURIComponent(item.key || item.path || '')}`
  if (item.path?.startsWith('/')) return item.path
  return '/analysis'
}

export default function Topbar({ sidebarCollapsed, onMenuClick, onSidebarToggle }: TopbarProps) {
  const navigate = useNavigate()
  const { user, logout } = useAuth()
  const searchBoxRef = useRef<HTMLDivElement>(null)
  const noticeBoxRef = useRef<HTMLDivElement>(null)
  const [query, setQuery] = useState('')
  const [results, setResults] = useState<SearchResult[]>([])
  const [searching, setSearching] = useState(false)
  const [openSearch, setOpenSearch] = useState(false)
  const [openNotices, setOpenNotices] = useState(false)
  const [readIds, setReadIds] = useState<string[]>(readNoticeIds)
  const [notices, setNotices] = useState<Notice[]>([])
  const [noticeLoading, setNoticeLoading] = useState(false)
  const noticesLoadedRef = useRef(false)
  const noticeRequestIdRef = useRef(0)
  const globalNotices = isAdminRole(user?.role)

  useEffect(() => { localStorage.setItem(READ_NOTICE_KEY, JSON.stringify(readIds)) }, [readIds])
  useEffect(() => {
    const onDown = (event: MouseEvent) => {
      if (searchBoxRef.current && !searchBoxRef.current.contains(event.target as Node)) {
        setOpenSearch(false)
      }
      if (noticeBoxRef.current && !noticeBoxRef.current.contains(event.target as Node)) {
        setOpenNotices(false)
      }
    }
    document.addEventListener('mousedown', onDown)
    return () => document.removeEventListener('mousedown', onDown)
  }, [])
  const loadTaskNotices = useCallback(async (options: { showLoading?: boolean } = {}) => {
    const requestId = ++noticeRequestIdRef.current
    const showLoading = options.showLoading !== false
    if (showLoading) setNoticeLoading(true)

    try {
      if (!globalNotices) {
        const data = await apiJson<{ artifacts: WorkspaceArtifact[] }>('/api/workspace/artifacts')
        const next = (data.artifacts || []).map((item) => ({
          id: `workspace:${item.type}:${item.id}`,
          kind: artifactKind(item),
          title: item.title || '个人任务已完成',
          body: item.source || item.type || 'workspace',
          time: item.createdAt || item.created_at || '',
          to: artifactTarget(item),
        } satisfies Notice))

        next.sort((a, b) => new Date(b.time).getTime() - new Date(a.time).getTime())
        if (requestId !== noticeRequestIdRef.current) return
        noticesLoadedRef.current = true
        setNotices(next)
        return
      }

      const [agentRes, parseRes, downloadRes] = await Promise.allSettled([
        fetch('/api/wiki/companies/recent-results?limit=40'),
        fetch('/pdfapi/tasks'),
        fetch('/api/downloads/reports?limit=40'),
      ])

      const next: Notice[] = []

      if (agentRes.status === 'fulfilled' && agentRes.value.ok) {
        const data = await agentRes.value.json()
        for (const item of data.results || []) {
          next.push({
            id: `agent:${item.id}`,
            kind: 'agent',
            title: `${item.name} ${item.typeLabel}已完成`,
            body: cleanFilename(item.filename),
            time: item.mtime,
            to: item.pageUrl,
          })
        }
      }

      if (parseRes.status === 'fulfilled' && parseRes.value.ok) {
        const data = await parseRes.value.json()
        for (const task of (data.tasks || []) as PdfTask[]) {
          const status = task.status || task.stage || ''
          if (!task.markdown_ready && !TERMINAL_DONE.has(status)) continue
          next.push({
            id: `parse:${task.task_id}`,
            kind: 'parse',
            title: 'PDF 解析已完成',
            body: cleanFilename(task.filename),
            time: task.created_at,
            to: `/parse?task=${encodeURIComponent(task.task_id)}`,
          })
        }
      }

      if (downloadRes.status === 'fulfilled' && downloadRes.value.ok) {
        const data = await downloadRes.value.json()
        for (const report of (data.reports || []) as DownloadedReport[]) {
          next.push({
            id: `download:${report.id}`,
            kind: 'download',
            title: `${report.company} PDF 下载完成`,
            body: `${report.category} · ${cleanFilename(report.filename)}`,
            time: report.mtime,
            to: `/search?download=${encodeURIComponent(report.relativePath)}`,
          })
        }
      }

      next.sort((a, b) => new Date(b.time).getTime() - new Date(a.time).getTime())

      if (requestId !== noticeRequestIdRef.current) return

      if (localStorage.getItem(NOTICE_BASELINE_KEY) !== '1') {
        setReadIds((current) => Array.from(new Set([...current, ...next.map((notice) => notice.id)])))
        localStorage.setItem(NOTICE_BASELINE_KEY, '1')
      }
      noticesLoadedRef.current = true
      setNotices(next)
    } catch {
      if (requestId === noticeRequestIdRef.current) setNotices([])
    } finally {
      if (requestId === noticeRequestIdRef.current) setNoticeLoading(false)
    }
  }, [globalNotices])

  useEffect(() => {
    const runQuietly = () => { loadTaskNotices({ showLoading: false }).catch(() => {}) }
    const timer = window.setInterval(runQuietly, 30000)
    const cancelInitialLoad = scheduleTopbarIdleWork(runQuietly)

    return () => {
      window.clearInterval(timer)
      cancelInitialLoad()
      noticeRequestIdRef.current += 1
    }
  }, [loadTaskNotices])

  useEffect(() => {
    if (!openNotices || noticeLoading || noticesLoadedRef.current) return
    loadTaskNotices().catch(() => {})
  }, [loadTaskNotices, noticeLoading, openNotices])
  useEffect(() => {
    const controller = new AbortController()
    const text = query.trim()
    if (!text) { setResults([]); setSearching(false); return () => controller.abort() }
    setSearching(true)
    const timer = window.setTimeout(async () => {
      try {
        const res = await fetch(`/api/wiki/reports/search?q=${encodeURIComponent(text)}&limit=8`, { signal: controller.signal })
        if (!res.ok) throw new Error(String(res.status))
        const data = await res.json()
        setResults(data.results || [])
      } catch {
        if (!controller.signal.aborted) setResults([])
      } finally {
        if (!controller.signal.aborted) setSearching(false)
      }
    }, 220)
    return () => { window.clearTimeout(timer); controller.abort() }
  }, [query])

  const unreadNotices = notices.filter((n) => !readIds.includes(n.id))
  const unread = unreadNotices.length
  const markRead = (id: string) => setReadIds((current) => current.includes(id) ? current : [...current, id])
  const markAllRead = () => setReadIds((current) => Array.from(new Set([...current, ...notices.map((notice) => notice.id)])))
  const openNotice = (notice: Notice) => {
    markRead(notice.id)
    setOpenNotices(false)
    navigate(notice.to)
  }
  const noticeIcon = (kind: NoticeKind) => {
    if (kind === 'parse') return <FileText className="h-4 w-4" />
    if (kind === 'download') return <Download className="h-4 w-4" />
    return <Sparkles className="h-4 w-4" />
  }
  const submitSearch = () => {
    if (results[0]) navigate(results[0].pageUrl)
    else if (query.trim()) navigate(`/analysis?search=${encodeURIComponent(query.trim())}`)
    setOpenSearch(false)
  }
  const handleLogout = () => {
    logout()
    navigate('/login', { replace: true })
  }
  const handleMenuClick = () => {
    if (window.matchMedia('(min-width: 1024px)').matches) {
      onSidebarToggle()
      return
    }
    onMenuClick()
  }

  return (
    <header
      className={`fixed left-0 right-0 top-0 z-30 flex items-center gap-3 border-b border-white/70 bg-white/72 px-4 shadow-[0_1px_0_rgba(255,255,255,0.78)_inset] backdrop-blur-2xl transition-all duration-300 sm:px-6 lg:gap-4 xl:pr-14 2xl:pr-16 ${sidebarCollapsed ? 'lg:left-20' : 'lg:left-64 xl:left-72'}`}
      style={{ height: 'var(--app-topbar-height)' }}
    >
      <button
        onClick={handleMenuClick}
        className="icon-button shrink-0"
        aria-label="切换侧边栏"
      >
        <Menu className="h-5 w-5" />
      </button>
      <div ref={searchBoxRef} className="relative min-w-0 flex-1 max-w-3xl">
        <Search className="absolute left-4 top-1/2 h-5 w-5 -translate-y-1/2 text-text-muted" />
        <input
          type="search"
          value={query}
          onChange={(e) => { setQuery(e.target.value); setOpenSearch(true) }}
          onFocus={() => setOpenSearch(true)}
          onKeyDown={(e) => { if (e.key === 'Enter') submitSearch() }}
          placeholder="搜索公司、股票代码或已生成报告..."
          className="h-11 w-full rounded-2xl border border-border bg-white/82 pl-12 pr-12 text-sm text-text shadow-sm backdrop-blur placeholder:text-text-muted/70 focus:border-primary focus:bg-white focus:outline-none focus:ring-4 focus:ring-primary/10"
        />
        {searching && <Loader2 className="absolute right-4 top-1/2 h-5 w-5 -translate-y-1/2 animate-spin text-primary" />}
        {openSearch && query.trim() && (
          <div className="absolute left-0 right-0 top-[calc(100%+10px)] z-50 overflow-hidden rounded-[22px] border border-border bg-white/96 shadow-[0_22px_70px_rgba(15,23,42,0.12)] backdrop-blur-xl">
            {results.length > 0 ? results.map((item) => (
              <Link key={item.id} to={item.pageUrl} onClick={() => setOpenSearch(false)} className="flex items-start gap-3 border-b border-border/70 px-4 py-3 last:border-0 hover:bg-primary/[0.035]">
                <span className="premium-icon mt-1 h-10 w-10 shrink-0 rounded-xl"><FileText className="h-5 w-5" /></span>
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-base font-semibold text-text">{item.name} {item.code}</span>
                  <span className="mt-1 block truncate text-sm text-text-muted">{item.typeLabel} · {item.filename}</span>
                  <span className="mt-1 block text-xs text-text-muted">{formatTime(item.mtime)}</span>
                </span>
              </Link>
            )) : <div className="px-4 py-5 text-sm text-text-muted">未找到已生成报告</div>}
          </div>
        )}
      </div>
      <div className="ml-auto flex shrink-0 items-center gap-2">
        <div ref={noticeBoxRef} className="relative">
          <button
            onClick={() => setOpenNotices((v) => !v)}
            className="inline-flex h-10 items-center gap-2 rounded-lg px-2 text-sm font-semibold text-text-muted transition hover:text-text focus:outline-none focus:ring-4 focus:ring-primary/10"
            aria-label="查看任务通知"
          >
            <span className="relative inline-flex h-5 w-5 items-center justify-center">
              <Bell className="h-[18px] w-[18px]" />
              {unread > 0 && <span className="absolute -right-2.5 -top-2.5 flex min-h-5 min-w-5 items-center justify-center rounded-full bg-error px-1.5 text-xs font-bold text-white">{unread}</span>}
            </span>
            <span className="hidden whitespace-nowrap md:inline">任务通知</span>
          </button>
          {openNotices && (
            <div className="absolute right-0 top-[calc(100%+10px)] w-[min(380px,calc(100vw-1.5rem))] overflow-hidden rounded-[22px] border border-border bg-white/96 shadow-[0_22px_70px_rgba(15,23,42,0.12)] backdrop-blur-xl">
              <div className="flex items-center justify-between border-b border-border px-4 py-3">
                <div>
                  <span className="font-semibold text-text">任务通知</span>
                  <p className="mt-0.5 text-xs text-text-muted">非对话任务完成后在这里提醒</p>
                </div>
                <button
                  onClick={markAllRead}
                  disabled={unread === 0}
                  className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs font-semibold text-text-muted hover:bg-bg hover:text-text disabled:opacity-40"
                >
                  <CheckCheck className="h-4 w-4 text-success" />
                  全部已读
                </button>
              </div>
              {noticeLoading && unreadNotices.length === 0 ? (
                <div className="flex items-center gap-2 px-4 py-5 text-sm text-text-muted">
                  <Loader2 className="h-4 w-4 animate-spin text-primary" />
                  正在同步任务状态...
                </div>
              ) : unreadNotices.length === 0 ? (
                <div className="px-4 py-8 text-center text-sm text-text-muted">
                  暂无新的任务通知
                </div>
              ) : (
                <div className="max-h-[420px] overflow-y-auto">
                  {unreadNotices.map((notice) => (
                    <button
                      key={notice.id}
                      onClick={() => openNotice(notice)}
                      className="flex w-full items-start gap-3 border-b border-border/70 px-4 py-3 text-left last:border-0 hover:bg-primary/[0.035]"
                    >
                      <span className="premium-icon mt-0.5 h-9 w-9 shrink-0 rounded-xl">
                        {noticeIcon(notice.kind)}
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-sm font-semibold text-text">{notice.title}</span>
                        <span className="mt-1 line-clamp-2 text-sm leading-5 text-text-muted">{notice.body}</span>
                        <span className="mt-1 block text-xs font-semibold text-text-muted">{formatTime(notice.time)}</span>
                      </span>
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
        {user && (
          <button
            onClick={() => navigate('/account')}
            className="hidden h-10 items-center gap-2 rounded-lg px-2 text-sm font-semibold text-text-muted transition hover:text-text focus:outline-none focus:ring-4 focus:ring-primary/10 sm:inline-flex"
            title="我的账户"
          >
            <span className="hidden max-w-[140px] truncate xl:inline">{user.full_name || user.username}</span>
            <span className="hidden rounded-full bg-bg px-2 py-0.5 text-xs text-text-muted lg:inline">{roleLabel(user.role)}</span>
          </button>
        )}
        {user && (
          <button
            onClick={handleLogout}
            className="inline-flex h-10 items-center gap-2 rounded-lg px-2 text-sm font-semibold text-text-muted transition hover:text-text focus:outline-none focus:ring-4 focus:ring-primary/10"
            title="退出登录"
            aria-label="退出登录"
          >
            <LogOut className="h-4 w-4" />
            <span className="hidden whitespace-nowrap md:inline">退出登录</span>
          </button>
        )}
      </div>
    </header>
  )
}
