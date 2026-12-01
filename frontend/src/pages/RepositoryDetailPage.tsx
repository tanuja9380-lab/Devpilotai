import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useParams, Link } from 'react-router-dom'
import {
  GitBranch, FileCode, RefreshCw, Bug, Network,
  ChevronRight, Loader2, ExternalLink
} from 'lucide-react'
import { Card, Button, Badge, Skeleton, EmptyState, Alert, Tabs } from '@/components/ui'
import { api } from '@/services/api'
import { formatRelativeTime, cn } from '@/utils'

function FileTree({ files, onSelect, selectedPath }: { files: any[]; onSelect: (f: any) => void; selectedPath: string }) {
  return (
    <div className="text-xs font-mono">
      {files.slice(0, 300).map((f) => (
        <button
          key={f.id}
          onClick={() => onSelect(f)}
          className={cn(
            'w-full text-left px-2 py-1 flex items-center gap-1.5 rounded hover:bg-[#27272A] transition-colors',
            selectedPath === f.path ? 'bg-[#27272A] text-[#FAFAFA]' : 'text-[#A1A1AA]'
          )}
        >
          <FileCode className="w-3 h-3 shrink-0 text-[#3B82F6]" />
          <span className="truncate">{f.path}</span>
          {f.language && f.language !== 'unknown' && (
            <span className="ml-auto text-[#52525B] shrink-0">{f.language}</span>
          )}
        </button>
      ))}
      {files.length > 300 && <p className="text-[#52525B] px-2 py-1">+{files.length - 300} more files</p>}
    </div>
  )
}

export default function RepositoryDetailPage() {
  const { id } = useParams<{ id: string }>()
  const [selectedFile, setSelectedFile] = useState<any>(null)
  const [fileContent, setFileContent] = useState<string | null>(null)
  const [loadingContent, setLoadingContent] = useState(false)
  const [analysing, setAnalysing] = useState(false)
  const [activeTab, setActiveTab] = useState('files')

  const { data: repo, isLoading, refetch } = useQuery({
    queryKey: ['repository', id],
    queryFn: () => api.get<any>(`/repositories/${id}`),
    enabled: !!id,
  })

  const { data: filesData, refetch: refetchFiles } = useQuery({
    queryKey: ['repository-files', id],
    queryFn: () => api.get<any[]>(`/repositories/${id}/files`),
    enabled: !!id,
  })

  const { data: branchesData } = useQuery({
    queryKey: ['repository-branches', id],
    queryFn: () => api.get<any[]>(`/repositories/${id}/branches`),
    enabled: !!id,
  })

  const loadFileContent = async (file: any) => {
    setSelectedFile(file)
    setFileContent(null)
    setLoadingContent(true)
    try {
      const res = await api.get<{ content: string }>(`/repositories/${id}/files/content?path=${encodeURIComponent(file.path)}`)
      setFileContent(res.content)
    } catch {
      setFileContent('// Could not load file content')
    } finally {
      setLoadingContent(false)
    }
  }

  const triggerAnalysis = async () => {
    setAnalysing(true)
    try {
      await api.post(`/repositories/${id}/analyse`, {})
      await refetch()
      await refetchFiles()
    } catch {}
    setAnalysing(false)
  }

  const files = filesData ?? []
  const branches = branchesData ?? []

  if (isLoading) return <div className="p-6"><Skeleton className="h-24 mb-4" /><Skeleton className="h-64" /></div>
  if (!repo) return <div className="p-6"><Alert type="error">Repository not found.</Alert></div>

  return (
    <div className="p-6">
      <div className="flex items-start gap-4 mb-6">
        <div className="flex-1">
          <div className="flex items-center gap-2 text-xs text-[#71717A] mb-1">
            <Link to="/repositories" className="hover:text-[#FAFAFA]">Repositories</Link>
            <ChevronRight className="w-3 h-3" />
            <span className="text-[#FAFAFA]">{repo.full_name}</span>
          </div>
          <h1 className="text-xl font-bold text-[#FAFAFA]">{repo.full_name}</h1>
          {repo.description && <p className="text-sm text-[#71717A] mt-0.5">{repo.description}</p>}
          <div className="flex flex-wrap items-center gap-3 mt-2 text-xs text-[#52525B]">
            {repo.primary_language && <Badge variant="default">{repo.primary_language}</Badge>}
            <span>Branch: <strong className="text-[#A1A1AA]">{repo.selected_branch}</strong></span>
            <span>{repo.file_count ?? 0} files</span>
            <span>Synced {formatRelativeTime(repo.last_synced_at)}</span>
            <Badge variant={repo.status === 'indexed' ? 'success' : repo.status === 'failed' ? 'critical' : 'info'}>
              {repo.status}
            </Badge>
          </div>
        </div>
        <div className="flex gap-2 shrink-0">
          <Button size="sm" variant="ghost" onClick={() => refetch()}><RefreshCw className="w-4 h-4" /></Button>
          <Button size="sm" loading={analysing} onClick={triggerAnalysis}><Bug className="w-4 h-4" /> Index & Analyse</Button>
          {repo.html_url && (
            <a href={repo.html_url} target="_blank" rel="noopener noreferrer">
              <Button size="sm" variant="outline"><ExternalLink className="w-4 h-4" /> GitHub</Button>
            </a>
          )}
        </div>
      </div>

      <Tabs
        tabs={[
          { id: 'files', label: 'Files' },
          { id: 'branches', label: 'Branches' },
          { id: 'summary', label: 'Summary' },
        ]}
        active={activeTab}
        onChange={setActiveTab}
      />
      <div className="mt-4">
        {activeTab === 'files' && (
          <div className="flex gap-4 h-[600px]">
            <Card className="w-72 shrink-0 overflow-y-auto p-2">
              {files.length === 0 ? (
                <EmptyState icon={<FileCode className="w-5 h-5" />} title="No files indexed" description="Run analysis to index files." />
              ) : (
                <FileTree files={files} onSelect={loadFileContent} selectedPath={selectedFile?.path ?? ''} />
              )}
            </Card>
            <Card className="flex-1 overflow-hidden flex flex-col">
              {selectedFile ? (
                <>
                  <div className="flex items-center gap-2 px-4 py-2 border-b border-[#27272A]">
                    <FileCode className="w-4 h-4 text-[#3B82F6]" />
                    <span className="text-sm font-mono text-[#FAFAFA]">{selectedFile.path}</span>
                    <Badge variant="default" className="ml-auto">{selectedFile.language}</Badge>
                  </div>
                  <div className="flex-1 overflow-auto p-4">
                    {loadingContent ? (
                      <div className="flex items-center justify-center h-32"><Loader2 className="w-5 h-5 animate-spin text-[#3B82F6]" /></div>
                    ) : (
                      <pre className="text-xs font-mono text-[#D4D4D8] leading-relaxed whitespace-pre-wrap">{fileContent}</pre>
                    )}
                  </div>
                </>
              ) : (
                <EmptyState icon={<FileCode className="w-6 h-6" />} title="Select a file" description="Click a file to view its contents." />
              )}
            </Card>
          </div>
        )}

        {activeTab === 'branches' && (
          <Card className="p-4">
            {branches.length === 0 ? (
              <EmptyState icon={<GitBranch className="w-5 h-5" />} title="No branches found" />
            ) : (
              <div className="flex flex-col gap-2">
                {branches.map((b: any) => (
                  <div key={b.name} className="flex items-center gap-3 py-2 border-b border-[#27272A] last:border-0">
                    <GitBranch className="w-4 h-4 text-[#3B82F6] shrink-0" />
                    <span className="text-sm text-[#FAFAFA]">{b.name}</span>
                    {b.is_default && <Badge variant="info">default</Badge>}
                    {b.head_commit_sha && <span className="ml-auto text-xs font-mono text-[#52525B]">{b.head_commit_sha.slice(0, 7)}</span>}
                  </div>
                ))}
              </div>
            )}
          </Card>
        )}

        {activeTab === 'summary' && (
          <Card className="p-4">
            {repo.summary_cache ? (
              <p className="text-sm text-[#A1A1AA] leading-relaxed whitespace-pre-wrap">{repo.summary_cache}</p>
            ) : (
              <EmptyState
                icon={<Network className="w-5 h-5" />}
                title="No summary yet"
                description="Run analysis to generate a repository summary."
                action={<Button size="sm" onClick={triggerAnalysis} loading={analysing}><RefreshCw className="w-4 h-4" /> Generate Summary</Button>}
              />
            )}
          </Card>
        )}
      </div>
    </div>
  )
}
