import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  GitBranch, Bug, Plus, ExternalLink,
  RefreshCw, Trash2, AlertCircle, CheckCircle2, Clock, Loader2
} from 'lucide-react'
import {
  Card, Badge, Button, Input, Alert, EmptyState, Skeleton, PageHeader
} from '@/components/ui'
import { api } from '@/services/api'
import { formatRelativeTime } from '@/utils'

function statusIcon(status: string) {
  if (status === 'indexed') return <CheckCircle2 className="w-3.5 h-3.5 text-[#22C55E]" />
  if (status === 'indexing' || status === 'pending') return <Loader2 className="w-3.5 h-3.5 text-[#3B82F6] animate-spin" />
  if (status === 'failed') return <AlertCircle className="w-3.5 h-3.5 text-[#EF4444]" />
  return <Clock className="w-3.5 h-3.5 text-[#71717A]" />
}

export default function RepositoriesPage() {
  const navigate = useNavigate()
  const [importUrl, setImportUrl] = useState('')
  const [importing, setImporting] = useState(false)
  const [importError, setImportError] = useState('')
  const [deletingId, setDeletingId] = useState<string | null>(null)

  const { data, isLoading, refetch } = useQuery({
    queryKey: ['repositories'],
    queryFn: () => api.get<any[]>('/repositories'),
    refetchInterval: 10000,
  })

  const repos = data ?? []

  const handleImport = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!importUrl.trim()) return
    setImportError('')
    const fullName = importUrl
      .trim()
      .replace(/^https?:\/\/github\.com\//i, '')
      .replace(/\.git$/i, '')
      .replace(/\/+$/, '')
    if (!/^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/.test(fullName)) {
      setImportError('Enter a repository as owner/repo (for example: pallets/itsdangerous) or a full GitHub repository URL.')
      return
    }
    setImporting(true)
    try {
      await api.post('/repositories/import', { full_name: fullName })
      setImportUrl('')
      await refetch()
    } catch (err: any) {
      setImportError(err.message || 'Failed to import repository')
    } finally {
      setImporting(false)
    }
  }

  const handleDelete = async (id: string) => {
    if (!confirm('Remove this repository from DevPilot AI? The original repo is not affected.')) return
    setDeletingId(id)
    try {
      await api.delete(`/repositories/${id}`)
      await refetch()
    } catch {}
    setDeletingId(null)
  }

  const handleAnalyse = async (id: string) => {
    try {
      await api.post(`/repositories/${id}/analyse`, {})
      await refetch()
    } catch {}
  }

  return (
    <div className="p-6">
      <PageHeader
        title="Repositories"
        description="Connect and analyse GitHub repositories"
        actions={<Button size="sm" onClick={() => refetch()} variant="ghost"><RefreshCw className="w-4 h-4" /> Refresh</Button>}
      />

      <Card className="p-4 mb-6">
        <h2 className="text-sm font-medium text-[#FAFAFA] mb-3">Import a Repository</h2>
        {importError && <Alert type="error" className="mb-3">{importError}</Alert>}
        <form onSubmit={handleImport} className="flex gap-2">
          <Input
            placeholder="owner/repo or https://github.com/owner/repo"
            value={importUrl}
            onChange={(e) => setImportUrl(e.target.value)}
            className="flex-1"
          />
          <Button type="submit" loading={importing} size="md">
            <Plus className="w-4 h-4" /> Import
          </Button>
        </form>
        <p className="text-xs text-[#71717A] mt-2">
          Public repositories can be imported without authentication. Connect GitHub OAuth in Settings for private repos.
        </p>
      </Card>

      {isLoading ? (
        <div className="grid gap-3">
          {[...Array(3)].map((_, i) => <Skeleton key={i} className="h-24" />)}
        </div>
      ) : repos.length === 0 ? (
        <EmptyState
          icon={<GitBranch className="w-6 h-6" />}
          title="No repositories yet"
          description="Import a public GitHub repo above, or connect your GitHub account to access private repos."
        />
      ) : (
        <div className="grid gap-3">
          {repos.map((repo) => (
            <Card
              key={repo.id}
              className="p-4 hover:border-[#3F3F46] transition-colors cursor-pointer"
              onClick={() => navigate(`/repositories/${repo.id}`)}
            >
              <div className="flex items-start justify-between gap-4">
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 mb-1">
                    <GitBranch className="w-4 h-4 text-[#3B82F6] shrink-0" />
                    <span className="text-sm font-semibold text-[#FAFAFA] truncate">{repo.full_name}</span>
                    {repo.is_private && <Badge variant="default">Private</Badge>}
                    <div className="flex items-center gap-1">
                      {statusIcon(repo.status)}
                      <span className="text-xs text-[#71717A] capitalize">{repo.status}</span>
                    </div>
                  </div>
                  {repo.description && (
                    <p className="text-xs text-[#71717A] mb-2 line-clamp-1">{repo.description}</p>
                  )}
                  <div className="flex flex-wrap items-center gap-3 text-xs text-[#52525B]">
                    {repo.primary_language && <span className="text-[#A1A1AA]">{repo.primary_language}</span>}
                    <span>Branch: {repo.selected_branch}</span>
                    <span>{repo.file_count ?? 0} files indexed</span>
                    <span>Synced {formatRelativeTime(repo.last_synced_at || repo.created_at)}</span>
                  </div>
                </div>
                <div className="flex items-center gap-1 shrink-0" onClick={(e) => e.stopPropagation()}>
                  <Button
                    variant="ghost" size="sm"
                    onClick={() => handleAnalyse(repo.id)}
                    title="Index & analyse repository"
                  >
                    <Bug className="w-3.5 h-3.5" />
                  </Button>
                  <a
                    href={repo.html_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="p-1.5 text-[#71717A] hover:text-[#FAFAFA] transition-colors"
                    title="Open on GitHub"
                  >
                    <ExternalLink className="w-3.5 h-3.5" />
                  </a>
                  <Button
                    variant="ghost" size="sm"
                    onClick={() => handleDelete(repo.id)}
                    loading={deletingId === repo.id}
                    title="Remove repository"
                  >
                    <Trash2 className="w-3.5 h-3.5 text-[#EF4444]" />
                  </Button>
                </div>
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  )
}
