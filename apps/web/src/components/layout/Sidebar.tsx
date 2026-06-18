import { useMemo } from 'react'
import { NavLink } from 'react-router-dom'
import { Search, FileText, BarChart3, ShieldCheck, TrendingUp, Scale, MessageCircle, Settings, HelpCircle, ChevronLeft, ChevronRight, LayoutDashboard, UserRound, UsersRound, MonitorCog } from 'lucide-react'
import { Tooltip } from '../ui'
import { useAuth } from '../../pages/Login'
import { preloadRoute } from '../../lib/routePreload'

const navItems = [
  { to: '/', icon: LayoutDashboard, label: '工作平台' },
  { to: '/search', icon: Search, label: '搜索下载' },
  { to: '/parse', icon: FileText, label: '财报解析' },
  { to: '/analysis', icon: BarChart3, label: '智能分析' },
  { to: '/verify', icon: ShieldCheck, label: '事实核查' },
  { to: '/tracking', icon: TrendingUp, label: '持续跟踪' },
  { to: '/legal', icon: Scale, label: '法务合规' },
]
const bottomItems = [
  { to: '/account', icon: UserRound, label: '账户' },
  { to: '/settings', icon: Settings, label: '设置' },
  { to: '/help', icon: HelpCircle, label: '帮助' },
]
const adminItems = [
  { to: '/admin/users', icon: UsersRound, label: '用户审批' },
  { to: '/system-dashboard', icon: MonitorCog, label: '系统平台' },
]
const assistantItem = { to: '/chat', icon: MessageCircle, label: '问答助手' }

interface SidebarProps { collapsed: boolean; mobileOpen?: boolean; onToggle: () => void; onCloseMobile?: () => void }
type SidebarItem = { to: string; icon: typeof LayoutDashboard; label: string }
type SidebarLinkVariant = 'nav' | 'assistant' | 'utility'

export default function Sidebar({ collapsed, mobileOpen = false, onToggle, onCloseMobile }: SidebarProps) {
  const { hasPermission } = useAuth()
  const canManageUsers = hasPermission('user.manage')
  const canConfigureSystem = hasPermission('system.config')
  const visibleNavItems = useMemo(() => canManageUsers ? [...navItems, ...adminItems] : navItems, [canManageUsers])
  const visibleBottomItems = useMemo(
    () => bottomItems.filter((item) => item.to !== '/settings' || canConfigureSystem),
    [canConfigureSystem],
  )
  const renderLink = (item: SidebarItem, compact: boolean, variant: SidebarLinkVariant = 'nav') => {
    const sizeClass = variant === 'nav'
      ? 'min-h-10 rounded-[12px] px-3 py-2 text-[0.94rem]'
      : variant === 'assistant'
        ? 'min-h-10 rounded-[12px] px-2.5 py-2 text-sm'
        : 'min-h-9 rounded-[11px] px-2 py-1.5 text-xs'
    const iconClass = variant === 'nav' ? 'h-[18px] w-[18px]' : 'h-4 w-4'
    const link = (
      <NavLink key={item.to} to={item.to} onClick={onCloseMobile} className={({ isActive }) =>
        `group flex items-center gap-2.5 font-semibold transition-all duration-200 ${sizeClass} ${
          isActive ? 'bg-slate-950 text-white shadow-[0_10px_24px_rgba(15,23,42,0.12)]' : 'text-slate-600 hover:bg-slate-100/80 hover:text-slate-950'
        } ${compact ? 'w-full justify-center px-0' : ''}`
      } onPointerEnter={() => preloadRoute(item.to)} onFocus={() => preloadRoute(item.to)}>
        <item.icon className={`${iconClass} shrink-0`} />
        {!compact && <span className="truncate whitespace-nowrap">{item.label}</span>}
      </NavLink>
    )
    return compact ? <Tooltip key={item.to} content={item.label} className="w-full">{link}</Tooltip> : link
  }

  return (
    <>
      {mobileOpen && <button className="fixed inset-0 z-40 bg-slate-950/35 backdrop-blur-md lg:hidden" onClick={onCloseMobile} aria-label="关闭侧边栏" />}
      <aside className={`fixed bottom-0 left-0 top-0 z-50 flex flex-col overflow-hidden border-r border-white/70 bg-white/82 text-slate-700 shadow-[14px_0_42px_rgba(15,23,42,0.07)] backdrop-blur-2xl transition-all duration-300 ease-out ${collapsed ? 'lg:w-20' : 'lg:w-64 xl:w-72'} w-72 ${mobileOpen ? 'translate-x-0' : '-translate-x-full lg:translate-x-0'}`}>
        <div className={`flex items-center border-b border-border ${collapsed ? 'justify-center px-0' : 'gap-3 px-5'}`} style={{ height: 'var(--app-topbar-height)' }}>
          <div className="relative flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-slate-950 text-[16px] font-bold text-white tracking-tighter shadow-[0_12px_26px_rgba(15,23,42,0.16)] transition-all duration-200">
            <span className="relative z-10">FS</span>
            <div className="pointer-events-none absolute inset-0 rounded-2xl bg-gradient-to-br from-white/18 to-transparent" />
          </div>
          {!collapsed && <span className="whitespace-nowrap text-[21px] font-bold tracking-tight text-slate-950" style={{ fontFamily: "'Inter', -apple-system, BlinkMacSystemFont, 'SF Pro Display', system-ui, sans-serif" }}>FinSight</span>}
        </div>
        <nav className="sidebar-scrollbarless mt-3 flex-1 space-y-0.5 overflow-y-auto overflow-x-hidden px-2.5 pb-1">{visibleNavItems.map((item) => renderLink(item, collapsed))}</nav>
        {!collapsed && (
          <div className="mx-2.5 mb-2.5 rounded-xl border border-slate-200/90 bg-white/82 px-3 py-2.5 text-left shadow-[0_8px_20px_rgba(15,23,42,0.04),0_1px_0_rgba(255,255,255,0.86)_inset]">
            <div className="text-xs font-bold leading-4 text-slate-900">Research OS</div>
            <div className="mt-1 text-xs font-medium leading-4 text-slate-700">
              基于全链路可审计的财报分析平台。
            </div>
          </div>
        )}
        <div className="border-t border-border px-2.5 py-2">
          {renderLink(assistantItem, collapsed, 'assistant')}
        </div>
        <div className={`border-t border-border px-2.5 py-2 ${collapsed ? 'flex flex-col gap-1' : 'grid grid-cols-3 gap-1.5'}`}>
          {visibleBottomItems.map((item) => renderLink(item, collapsed, 'utility'))}
        </div>
        <button onClick={onToggle} className="hidden h-12 items-center justify-center border-t border-border text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-950 lg:flex" aria-label="折叠侧边栏">
          {collapsed ? <ChevronRight className="h-5 w-5" /> : <ChevronLeft className="h-5 w-5" />}
        </button>
      </aside>
    </>
  )
}
