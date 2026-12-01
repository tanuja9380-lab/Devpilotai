import { NavLink, useNavigate } from 'react-router-dom'
import {
  LayoutDashboard, GitBranch, Brain, Bug, Code2, TestTube2,
  Network, MessageSquare, Bot, BarChart3, Settings, LogOut,
  Zap, ChevronLeft, ChevronRight
} from 'lucide-react'
import { useAuthStore, useUIStore } from '@/stores'
import { api } from '@/services/api'
import { cn } from '@/utils'

const NAV_ITEMS = [
  { to: '/', icon: LayoutDashboard, label: 'Overview', end: true },
  { to: '/repositories', icon: GitBranch, label: 'Repositories' },
  { to: '/intelligence', icon: Brain, label: 'Code Intelligence' },
  { to: '/bugs', icon: Bug, label: 'Bug Analysis' },
  { to: '/reviews', icon: Code2, label: 'Code Review' },
  { to: '/tests', icon: TestTube2, label: 'Test Generation' },
  { to: '/architecture', icon: Network, label: 'Architecture' },
  { to: '/assistant', icon: MessageSquare, label: 'AI Assistant' },
  { to: '/agents', icon: Bot, label: 'Agent Monitor' },
  { to: '/analytics', icon: BarChart3, label: 'Analytics' },
  { to: '/settings', icon: Settings, label: 'Settings' },
]

export function Sidebar() {
  const { sidebarOpen, toggleSidebar } = useUIStore()
  const { user, clearAuth } = useAuthStore()
  const navigate = useNavigate()

  const handleLogout = async () => {
    try { await api.post('/auth/logout', {}) } catch {}
    clearAuth()
    navigate('/login')
  }

  return (
    <aside className={cn(
      'flex flex-col h-screen bg-[#111114] border-r border-[#27272A] transition-all duration-200 shrink-0',
      sidebarOpen ? 'w-56' : 'w-14'
    )}>
      {/* Logo */}
      <div className="flex items-center gap-2 px-3 py-4 border-b border-[#27272A]">
        <div className="w-7 h-7 rounded-md bg-[#3B82F6] flex items-center justify-center shrink-0">
          <Zap className="w-4 h-4 text-white" />
        </div>
        {sidebarOpen && (
          <div>
            <div className="text-sm font-bold text-[#FAFAFA]">DevPilot AI</div>
            <div className="text-[10px] text-[#71717A]">v1.0</div>
          </div>
        )}
        <button
          onClick={toggleSidebar}
          className="ml-auto text-[#71717A] hover:text-[#FAFAFA] transition-colors"
        >
          {sidebarOpen ? <ChevronLeft className="w-4 h-4" /> : <ChevronRight className="w-4 h-4" />}
        </button>
      </div>

      {/* Nav */}
      <nav className="flex-1 overflow-y-auto px-2 py-3 flex flex-col gap-0.5">
        {NAV_ITEMS.map(({ to, icon: Icon, label, end }) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            className={({ isActive }) =>
              cn(
                'flex items-center gap-3 px-2 py-2 rounded-md text-sm transition-colors group',
                isActive
                  ? 'bg-[#3B82F6]/15 text-[#3B82F6]'
                  : 'text-[#A1A1AA] hover:text-[#FAFAFA] hover:bg-[#27272A]'
              )
            }
            title={!sidebarOpen ? label : undefined}
          >
            <Icon className="w-4 h-4 shrink-0" />
            {sidebarOpen && <span className="truncate">{label}</span>}
          </NavLink>
        ))}
      </nav>

      {/* User */}
      <div className="border-t border-[#27272A] p-2">
        {sidebarOpen && user && (
          <div className="px-2 py-1 mb-1">
            <div className="text-xs font-medium text-[#FAFAFA] truncate">{user.username}</div>
            <div className="text-[11px] text-[#71717A] truncate">{user.email}</div>
          </div>
        )}
        <button
          onClick={handleLogout}
          className={cn(
            'flex items-center gap-3 w-full px-2 py-2 rounded-md text-sm text-[#A1A1AA] hover:text-red-400 hover:bg-red-500/10 transition-colors',
          )}
          title={!sidebarOpen ? 'Log Out' : undefined}
        >
          <LogOut className="w-4 h-4 shrink-0" />
          {sidebarOpen && 'Log Out'}
        </button>
      </div>
    </aside>
  )
}
