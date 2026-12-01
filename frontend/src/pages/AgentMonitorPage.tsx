import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Bot, Play, ChevronDown, ChevronUp, Clock, CheckCircle2, AlertCircle, Loader2 } from 'lucide-react'
import {
  Card, Button, Select, EmptyState, Skeleton, Badge, PageHeader, Alert
} from '@/components/ui'
import { api } from '@/services/api'
import { formatRelativeTime, cn } from '@/utils'

const WORKFLOWS = [
  { value: 'full_analysis', label: 'Full Repository Analysis' },
  { value: 'bug_detection', label: 'Bug Detection' },
  { value: 'code_review', label: 'Code Review' },
  { value: 'test_generation', label: 'Test Generation' },
  { value: 'architecture_analysis', label: 'Architecture Analysis' },
]

function statusIcon(status: string) {
  if (status === 'completed') return <CheckCircle2 className="w-4 h-4 text-[#22C55E]" />
  if (status === 'failed') return <AlertCircle className="w-4 h-4 text-[#EF4444]" />
  if (status === 'running') return <Loader2 className="w-4 h-4 text-[#3B82F6] animate-spin" />
  return <Clock className="w-4 h-4 text-[#71717A]" />
}

export default function AgentMonitorPage() {
  const [repoId, setRepoId] = useState('')
  const [workflow, setWorkflow] = useState('full_analysis')
  const [goal, setGoal] = useState('')
  const [running, setRunning] = useState(false)
  const [error, setError] = useState('')
  const [expanded, setExpanded] = useState<string | null>(null)

  const { data: repos } = useQuery({ queryKey: ['repositories'], queryFn: () => api.get<any[]>('/repositories') })
  const { data, isLoading, refetch } = useQuery({
    queryKey: ['agent-executions'],
    queryFn: () => api.get<any[]>('/agents/executions'),
    refetchInterval: 5000,
  })

  const startWorkflow = async () => {
    setRunning(true)
    setError('')
    try {
      await api.post('/agents/run', {
        repository_id: repoId || undefined,
        workflow_type: workflow,
        goal: goal || undefined,
      })
      await refetch()
    } catch (err: any) {
      setError(err.message || 'Failed to start workflow')
    } finally {
      setRunning(false)
    }
  }

  const repoList = repos ?? []
  const executions = data ?? []

  return (
    <div className="p-6">
      <PageHeader title="Agent Monitor" description="Orchestrate and monitor AI agent workflows" />

      <Card className="p-4 mb-5">
        <h2 className="text-sm font-medium text-[#FAFAFA] mb-3">Launch Workflow</h2>
        <div className="flex flex-wrap gap-3 items-end">
          <Select
            label="Repository (optional)"
            options={[{ value: '', label: 'No specific repo' }, ...repoList.map((r: any) => ({ value: r.id, label: r.full_name }))]}
            value={repoId}
            onChange={setRepoId}
            className="min-w-[180px]"
          />
          <Select
            label="Workflow"
            options={WORKFLOWS}
            value={workflow}
            onChange={setWorkflow}
            className="min-w-[180px]"
          />
          <div className="flex flex-col gap-1 flex-1 min-w-[200px]">
            <label className="text-xs font-medium text-[#A1A1AA]">Goal (optional)</label>
            <input
              value={goal}
              onChange={(e) => setGoal(e.target.value)}
              placeholder="Describe what you want the agent to focus on…"
              className="w-full bg-[#18181B] border border-[#3F3F46] focus:border-[#3B82F6] rounded-lg px-3 py-2 text-sm text-[#FAFAFA] placeholder-[#52525B] outline-none"
            />
          </div>
          <Button onClick={startWorkflow} loading={running}>
            <Play className="w-4 h-4" /> Run
          </Button>
        </div>
        {error && <Alert type="error" className="mt-3">{error}</Alert>}
      </Card>

      <h2 className="text-sm font-medium text-[#71717A] mb-3">Execution History</h2>
      {isLoading ? (
        <div className="flex flex-col gap-3">{[...Array(3)].map((_, i) => <Skeleton key={i} className="h-16" />)}</div>
      ) : executions.length === 0 ? (
        <EmptyState icon={<Bot className="w-6 h-6" />} title="No executions yet" description="Launch a workflow above to get started." />
      ) : (
        <div className="flex flex-col gap-2">
          {executions.map((exec: any) => (
            <Card key={exec.id} className="overflow-hidden">
              <button
                className="w-full text-left p-4 flex items-center gap-3"
                onClick={() => setExpanded(expanded === exec.id ? null : exec.id)}
              >
                {statusIcon(exec.status)}
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 mb-0.5">
                    <span className="text-sm font-medium text-[#FAFAFA]">{exec.workflow_type?.replace(/_/g, ' ')}</span>
                    <Badge variant={exec.status === 'completed' ? 'success' : exec.status === 'failed' ? 'critical' : 'info'}>
                      {exec.status}
                    </Badge>
                  </div>
                  <div className="flex items-center gap-3 text-xs text-[#71717A]">
                    <span>{formatRelativeTime(exec.created_at)}</span>
                    {(exec.prompt_tokens || exec.completion_tokens) && (
                      <span>{((exec.prompt_tokens ?? 0) + (exec.completion_tokens ?? 0)).toLocaleString()} tokens</span>
                    )}
                    {exec.latency_ms ? <span>{exec.latency_ms} ms</span> : null}
                  </div>
                </div>
                {expanded === exec.id ? <ChevronUp className="w-4 h-4 text-[#71717A] shrink-0" /> : <ChevronDown className="w-4 h-4 text-[#71717A] shrink-0" />}
              </button>
              {expanded === exec.id && (
                <div className="border-t border-[#27272A] p-4">
                  {exec.goal && <p className="text-sm text-[#A1A1AA] mb-3">{exec.goal}</p>}
                  {exec.steps_trace && exec.steps_trace.length > 0 && (
                    <div className="flex flex-col gap-1.5">
                      {exec.steps_trace.map((step: any, i: number) => (
                        <div key={i} className="flex items-start gap-2 text-xs">
                          <div className={cn('w-1.5 h-1.5 rounded-full mt-1 shrink-0', step.status === 'completed' ? 'bg-[#22C55E]' : step.status === 'failed' ? 'bg-[#EF4444]' : 'bg-[#3B82F6]')} />
                          <div>
                            <span className="text-[#FAFAFA] font-medium">{step.agent || step.step}</span>
                            {step.summary && <p className="text-[#71717A] mt-0.5 leading-relaxed">{step.summary.slice(0, 200)}{step.summary.length > 200 ? '…' : ''}</p>}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                  {exec.error_message && (
                    <Alert type="error" className="mt-3">{exec.error_message}</Alert>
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
