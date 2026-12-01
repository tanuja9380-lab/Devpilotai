import { clsx, type ClassValue } from 'clsx'

export function cn(...inputs: ClassValue[]) {
  // Simple class merger without the clsx dependency
  return inputs
    .flatMap((v) => {
      if (!v) return []
      if (typeof v === 'string') return [v]
      if (typeof v === 'object' && !Array.isArray(v)) {
        return Object.entries(v as Record<string, unknown>)
          .filter(([, ok]) => ok)
          .map(([k]) => k)
      }
      if (Array.isArray(v)) return v.filter(Boolean) as string[]
      return []
    })
    .join(' ')
}

export function formatRelativeTime(dateStr: string | null | undefined): string {
  if (!dateStr) return 'Never'
  const date = new Date(dateStr)
  const diff = Date.now() - date.getTime()
  const mins = Math.floor(diff / 60000)
  if (mins < 1) return 'Just now'
  if (mins < 60) return `${mins}m ago`
  const hours = Math.floor(mins / 60)
  if (hours < 24) return `${hours}h ago`
  const days = Math.floor(hours / 24)
  if (days < 30) return `${days}d ago`
  return date.toLocaleDateString()
}

export function statusBadgeStyle(status: string): string {
  const map: Record<string, string> = {
    pending: 'default',
    running: 'info',
    completed: 'success',
    failed: 'critical',
    indexed: 'success',
    indexing: 'info',
  }
  return map[status?.toLowerCase()] ?? 'default'
}

export function truncate(str: string, n = 60): string {
  return str.length > n ? str.slice(0, n) + '…' : str
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`
}
