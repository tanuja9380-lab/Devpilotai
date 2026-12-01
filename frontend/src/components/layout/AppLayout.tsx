import { ReactNode } from 'react'
import { Sidebar } from './Sidebar'
import { useUIStore } from '@/stores'

export function AppLayout({ children }: { children: ReactNode }) {
  const { sidebarOpen } = useUIStore()
  return (
    <div className="flex h-screen overflow-hidden bg-[#09090B]">
      <Sidebar />
      <main className={`flex-1 overflow-y-auto transition-all duration-200`}>
        {children}
      </main>
    </div>
  )
}
