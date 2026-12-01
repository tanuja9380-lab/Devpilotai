import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Bug, RefreshCw, ChevronDown, ChevronUp, Search } from 'lucide-react'
import {
  Card, Badge, Button, Select, EmptyState, Skeleton, SeverityBadge, PageHeader, CodeBlock, Alert
} from '@/components/ui'
import { api } from '@/services/api'

const SEVERITIES = ['all', 'critical', 'high', 'medium', 'low', 'informational']

export default function BugAnalysisPage() {
  const [params] = useSearchParams()
  const [repoId, setRepoId] = useState(params.get('repo') ?? '')
  const [severity, setSeverity] = useState('all')
  const [search, setSearch] = useState('')
  const [expanded, setExpanded] = useState<string | null>(null)
  const [triggering, setTriggering] = useState(false)
  const [scanError, setScanError] = useState('')

  const { data: repos } = useQuery({
    queryKey: ['repositories'],
    queryFn: () => api.get<any[]>('/repositories'),
  })

  const { data: analyses, refetch: refetchAnalyses } = useQuery({
    queryKey: ['bug-analyses', repoId],
    queryFn: () => api.get<any[]>(`/analysis/bugs/repository/${repoId}`),
    enabled: !!repoId,
  })

  const latestAnalysisId = analyses?.[0]?.id

  const { data: issuesData, isLoading, refetch: refetchIssues } = useQuery({
    queryKey: ['bug-issues', latestAnalysisId, severity, search],
    queryFn: () => {
      const q = new URLSearchParams()
      if (severity !== 'all') q.set('severity', severity)
      if (search) q.set('search', search)
      return api.get<any[]>(`/analysis/bugs/${latestAnalysisId}/issues?${q}`)
    },
    enabled: !!latestAnalysisId,
  })

  const issues = issuesData ?? []

  const triggerScan = async () => {
    if (!repoId) return
    setTriggering(true)
    setScanError('')
    try {
      await api.post('/analysis/bugs', { repository_id: repoId, include_ai: true })
      await refetchAnalyses()
      await refetchIssues()
    } catch (err: any) {
      setScanError(err.message || 'Scan failed')
    } finally {
      setTriggering(false)
    }
  }

  const repoList = repos ?? []
  const severityCount = (s: string) => issues.filter((i) => i.severity?.toLowerCase() === s).length

  return (
    <div className="p-6">
      <PageHeader
        title="Bug Analysis"
        description="Static analysis and AI-assisted bug detection"
        actions={
          <Button size="sm" loading={triggering} onClick={triggerScan} disabled={!repoId}>
            <RefreshCw className="w-4 h-4" /> Run Scan
          </Button>
        }
      />

      <Card className="p-4 mb-5 flex flex-wrap gap-3 items-end">
        <Select
          label="Repository"
          options={[{ value: '', label: 'Select repository…' }, ...repoList.map((r: any) => ({ value: r.id, label: r.full_name }))]}
          value={repoId}
          onChange={setRepoId}
          className="min-w-[200px]"
        />
        <Select
          label="Severity"
          options={SEVERITIES.map((s) => ({ value: s, label: s === 'all' ? 'All severities' : s.charAt(0).toUpperCase() + s.slice(1) }))}
          value={severity}
          onChange={setSeverity}
          className="min-w-[140px]"
        />
        <div className="flex flex-col gap-1 flex-1 min-w-[180px]">
          <label className="text-xs font-medium text-[#A1A1AA]">Search</label>
          <div className="relative">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-[#52525B]" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Filter by title or file…"
              className="w-full bg-[#18181B] border border-[#3F3F46] focus:border-[#3B82F6] rounded-lg pl-8 pr-3 py-2 text-sm text-[#FAFAFA] placeholder-[#52525B] outline-none"
            />
          </div>
        </div>
      </Card>

      {scanError && <Alert type="error" className="mb-4">{scanError}</Alert>}

      {issues.length > 0 && (
        <div className="flex flex-wrap gap-2 mb-5">
          {['critical', 'high', 'medium', 'low'].map((s) => severityCount(s) > 0 && (
            <button key={s} onClick={() => setSeverity(s)} className="flex items-center gap-1.5 cursor-pointer">
              <SeverityBadge severity={s} /><span className="text-xs text-[#71717A]">{severityCount(s)}</span>
            </button>
          ))}
          <span className="text-xs text-[#52525B] ml-2">Total: {issues.length} issues</span>
        </div>
      )}

      {!repoId ? (
        <EmptyState icon={<Bug className="w-6 h-6" />} title="Select a repository" description="Choose an indexed repository to view or run bug analysis." />
      ) : isLoading ? (
        <div className="flex flex-col gap-3">{[...Array(4)].map((_, i) => <Skeleton key={i} className="h-20" />)}</div>
      ) : issues.length === 0 ? (
        <EmptyState
          icon={<Bug className="w-6 h-6" />}
          title="No issues found"
          description="Run a scan to detect bugs and security issues."
          action={<Button size="sm" onClick={triggerScan} loading={triggering}><RefreshCw className="w-4 h-4" /> Run Scan</Button>}
        />
      ) : (
        <div className="flex flex-col gap-2">
          {issues.map((issue: any) => (
            <Card key={issue.id} className="overflow-hidden">
              <button
                className="w-full text-left p-4 flex items-start gap-3"
                onClick={() => setExpanded(expanded === issue.id ? null : issue.id)}
              >
                <SeverityBadge severity={issue.severity} />
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 mb-1">
                    <span className="text-sm font-medium text-[#FAFAFA]">{issue.title}</span>
                    <Badge variant="default" className="text-[10px]">{issue.detection_method}</Badge>
                  </div>
                  <div className="flex items-center gap-3 text-xs text-[#71717A]">
                    <span className="font-mono truncate max-w-xs">{issue.file_path}</span>
                    {issue.line_start && <span>L{issue.line_start}{issue.line_end && issue.line_end !== issue.line_start ? `-${issue.line_end}` : ''}</span>}
                    <span>Confidence: {issue.confidence}</span>
                  </div>
                </div>
                {expanded === issue.id ? <ChevronUp className="w-4 h-4 text-[#71717A] shrink-0" /> : <ChevronDown className="w-4 h-4 text-[#71717A] shrink-0" />}
              </button>
              {expanded === issue.id && (
                <div className="border-t border-[#27272A] p-4 flex flex-col gap-3">
                  <p className="text-sm text-[#A1A1AA]">{issue.description}</p>
                  {issue.explanation && (
                    <div>
                      <p className="text-xs font-medium text-[#71717A] mb-1">Explanation</p>
                      <p className="text-sm text-[#A1A1AA]">{issue.explanation}</p>
                    </div>
                  )}
                  {(issue.recommended_solution || issue.recommendation) && (
                    <div>
                      <p className="text-xs font-medium text-[#71717A] mb-1">Recommendation</p>
                      <p className="text-sm text-[#A1A1AA]">{issue.recommended_solution || issue.recommendation}</p>
                    </div>
                  )}
                  {issue.suggested_fix && (
                    <div>
                      <p className="text-xs font-medium text-[#71717A] mb-1">Suggested Fix</p>
                      <CodeBlock code={issue.suggested_fix} language="python" />
                    </div>
                  )}
                </div>
              )}
            </Card>
          ))}
        </div>
      )}
    </div>
  )
}
