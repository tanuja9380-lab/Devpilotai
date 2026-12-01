import { useQuery } from '@tanstack/react-query'
import { useState, useEffect, useRef } from 'react'
import { Network, RefreshCw, Download } from 'lucide-react'
import { Card, Button, Select, EmptyState, Skeleton, Badge, PageHeader, Alert, Tabs } from '@/components/ui'
import { api } from '@/services/api'

const DIAGRAM_TABS = [
  { id: 'high_level', label: 'High Level' },
  { id: 'component', label: 'Components' },
  { id: 'dependency_graph', label: 'Dependencies' },
  { id: 'api_interaction', label: 'API Flow' },
  { id: 'database_er', label: 'Database ER' },
]

function MermaidDiagram({ code }: { code: string }) {
  const ref = useRef<HTMLDivElement>(null)
  const [error, setError] = useState('')
  const [rendered, setRendered] = useState('')

  useEffect(() => {
    if (!code) return
    let cancelled = false
    setError('')
    setRendered('')
    import('mermaid')
      .then((m) => {
        m.default.initialize({ startOnLoad: false, theme: 'dark', darkMode: true })
        return m.default.render(`mermaid-${Date.now()}`, code)
      })
      .then(({ svg }) => {
        if (!cancelled) setRendered(svg)
      })
      .catch((e) => {
        if (!cancelled) setError(e?.message || 'Failed to render diagram')
      })
    return () => {
      cancelled = true
    }
  }, [code])

  if (error) return <div className="text-xs text-[#EF4444] p-4 bg-[#EF4444]/5 rounded-lg border border-[#EF4444]/20">{error}</div>
  if (!rendered) return <div className="flex items-center justify-center h-32 text-[#71717A] text-sm">Rendering diagram…</div>

  return (
    <div className="bg-[#0D0D0F] rounded-lg p-4 overflow-auto">
      <div ref={ref} className="mermaid-output" dangerouslySetInnerHTML={{ __html: rendered }} />
    </div>
  )
}

export default function ArchitecturePage() {
  const [repoId, setRepoId] = useState('')
  const [activeTab, setActiveTab] = useState('high_level')
  const [analysing, setAnalysing] = useState(false)
  const [error, setError] = useState('')

  const { data: repos } = useQuery({ queryKey: ['repositories'], queryFn: () => api.get<any[]>('/repositories') })
  const { data, isLoading, refetch } = useQuery({
    queryKey: ['architecture', repoId],
    queryFn: () => api.get<any>(`/architecture/${repoId}`),
    enabled: !!repoId,
  })

  const analyseArchitecture = async () => {
    if (!repoId) return
    setAnalysing(true)
    setError('')
    try {
      await api.post('/architecture/analyse', { repository_id: repoId, include_ai_summary: true })
      await refetch()
    } catch (err: any) {
      setError(err.message || 'Analysis failed')
    } finally {
      setAnalysing(false)
    }
  }

  const exportDiagram = (code: string) => {
    const blob = new Blob([code], { type: 'text/plain' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `architecture_${activeTab}.mmd`
    a.click()
    URL.revokeObjectURL(url)
  }

  const repoList = repos ?? []
  const diagrams: Record<string, string> = data?.diagrams ?? {}
  const currentDiagram = diagrams[activeTab] ?? ''
  const components: any[] = Array.isArray(data?.components) ? data.components : []
  const notes: any[] = Array.isArray(data?.architectural_notes) ? data.architectural_notes : []

  return (
    <div className="p-6">
      <PageHeader
        title="Architecture Intelligence"
        description="Visual architecture analysis and dependency mapping"
        actions={
          <Button size="sm" loading={analysing} onClick={analyseArchitecture} disabled={!repoId}>
            <RefreshCw className="w-4 h-4" /> Analyse
          </Button>
        }
      />

      <div className="flex flex-wrap gap-3 mb-5 items-end">
        <Select
          label="Repository"
          options={[{ value: '', label: 'Select repository…' }, ...repoList.map((r: any) => ({ value: r.id, label: r.full_name }))]}
          value={repoId}
          onChange={setRepoId}
          className="min-w-[220px]"
        />
      </div>

      {error && <Alert type="error" className="mb-4">{error}</Alert>}

      {!repoId ? (
        <EmptyState icon={<Network className="w-6 h-6" />} title="Select a repository" description="Choose a repository to view its architecture diagrams." />
      ) : isLoading ? (
        <Skeleton className="h-96" />
      ) : !data ? (
        <EmptyState
          icon={<Network className="w-6 h-6" />}
          title="No architecture analysis yet"
          description="Run an analysis to generate architecture diagrams."
          action={<Button size="sm" onClick={analyseArchitecture} loading={analysing}><RefreshCw className="w-4 h-4" /> Analyse Now</Button>}
        />
      ) : (
        <>
          {data.summary && (
            <Card className="p-4 mb-5">
              <h2 className="text-sm font-semibold text-[#FAFAFA] mb-2">Architecture Summary</h2>
              <p className="text-sm text-[#A1A1AA] leading-relaxed whitespace-pre-wrap">{data.summary}</p>
              {components.length > 0 && (
                <div className="flex flex-wrap gap-1.5 mt-3">
                  {components.map((c: any, i: number) => (
                    <Badge key={i} variant="default">
                      {typeof c === 'string' ? c : `${c.name} (${c.file_count ?? 0} files)`}
                    </Badge>
                  ))}
                </div>
              )}
              {notes.length > 0 && (
                <div className="mt-3 flex flex-col gap-1.5">
                  {notes.map((n: any, i: number) => {
                    const msg = typeof n === 'string' ? n : n.message
                    const isVerified = typeof n === 'object' && n.type === 'verified'
                    return (
                      <div key={i} className={`text-xs flex items-center gap-1.5 ${isVerified ? 'text-[#22C55E]' : 'text-[#F59E0B]'}`}>
                        <div className={`w-1.5 h-1.5 rounded-full shrink-0 ${isVerified ? 'bg-[#22C55E]' : 'bg-[#F59E0B]'}`} />
                        <span>{msg}</span>
                      </div>
                    )
                  })}
                </div>
              )}
            </Card>
          )}

          <Card className="p-4">
            <div className="flex items-center justify-between mb-4">
              <Tabs tabs={DIAGRAM_TABS} active={activeTab} onChange={setActiveTab} />
              {currentDiagram && (
                <Button size="sm" variant="ghost" onClick={() => exportDiagram(currentDiagram)}>
                  <Download className="w-4 h-4" /> Export
                </Button>
              )}
            </div>
            {currentDiagram ? (
              <MermaidDiagram code={currentDiagram} />
            ) : (
              <div className="flex items-center justify-center h-32 text-[#52525B] text-sm">
                No {activeTab.replace(/_/g, ' ')} diagram available
              </div>
            )}
          </Card>
        </>
      )}
    </div>
  )
}
