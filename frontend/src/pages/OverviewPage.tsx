import { useQuery } from '@tanstack/react-query'
import { GitBranch, Bug, Code2, TestTube2, Bot, ArrowRight, AlertCircle, CheckCircle2, Clock } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Card, Skeleton, EmptyState, Button } from '@/components/ui'
import { useAuthStore } from '@/stores'
import { api } from '@/services/api'
import { formatRelativeTime, statusBadgeStyle, cn } from '@/utils'

const SEV_COLORS: Record<string, string> = {
  critical: '#EF4444',
  high: '#F97316',
  medium: '#F59E0B',
  low: '#3B82F6',
  informational: '#6366F1',
}

export default function OverviewPage() {
  const user = useAuthStore((s) => s.user)

  const { data: overview, isLoading: overviewLoading } = useQuery({
    queryKey: ['analytics-overview'],
    queryFn: () => api.get<any>('/analytics/overview'),
  })

  const { data: repos } = useQuery({
    queryKey: ['repositories'],
    queryFn: () => api.get<any[]>('/repositories'),
  })

  const { data: agents } = useQuery({
    queryKey: ['agent-executions-recent'],
    queryFn: () => api.get<any[]>('/agents/executions'),
  })

  const kpis = [
    { label: 'Repositories', value: overview?.connected_repositories ?? 0, icon: GitBranch, color: '#3B82F6', to: '/repositories' },
    { label: 'Issues Detected', value: overview?.issues_detected ?? 0, icon: Bug, color: '#EF4444', to: '/bugs' },
    { label: 'Code Reviews', value: overview?.code_reviews_count ?? 0, icon: Code2, color: '#22C55E', to: '/reviews' },
    { label: 'Tests Generated', value: overview?.generated_tests_count ?? 0, icon: TestTube2, color: '#F59E0B', to: '/tests' },
  ]

  const severityData: { severity: string; count: number }[] = overview?.severity_distribution ?? []
  const totalIssues = overview?.issues_detected ?? 0

  return (
    <div className="p-6 max-w-7xl mx-auto">
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-[#FAFAFA]">
          Welcome back, {user?.full_name || user?.username}
        </h1>
        <p className="text-sm text-[#71717A] mt-1">Here's your engineering intelligence overview</p>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
        {kpis.map(({ label, value, icon: Icon, color, to }) => (
          <Link key={label} to={to}>
            <Card className="p-4 hover:border-[#3B82F6]/40 transition-colors">
              <div className="flex items-center justify-between mb-3">
                <div className="w-8 h-8 rounded-lg flex items-center justify-center" style={{ background: `${color}20` }}>
                  <Icon className="w-4 h-4" style={{ color }} />
                </div>
              </div>
              {overviewLoading ? (
                <Skeleton className="h-7 w-16 mb-1" />
              ) : (
                <div className="text-2xl font-bold text-[#FAFAFA]">{value.toLocaleString()}</div>
              )}
              <div className="text-xs text-[#71717A] mt-1">{label}</div>
            </Card>
          </Link>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card className="p-5 col-span-1">
          <h3 className="text-sm font-semibold text-[#FAFAFA] mb-4">Issue Severity</h3>
          {overviewLoading ? (
            <div className="space-y-3">{[1, 2, 3, 4].map((i) => <Skeleton key={i} className="h-6" />)}</div>
          ) : totalIssues === 0 ? (
            <EmptyState icon={<CheckCircle2 className="w-8 h-8" />} title="No issues detected" description="Run a bug analysis to scan your repositories" />
          ) : (
            <div className="space-y-3">
              {severityData.map(({ severity, count }) => {
                const pct = totalIssues ? Math.round((count / totalIssues) * 100) : 0
                const color = SEV_COLORS[severity.toLowerCase()] ?? '#3B82F6'
                return (
                  <div key={severity}>
                    <div className="flex justify-between text-xs mb-1">
                      <span className="capitalize" style={{ color }}>{severity}</span>
                      <span className="text-[#71717A]">{count}</span>
                    </div>
                    <div className="h-1.5 bg-[#27272A] rounded-full overflow-hidden">
                      <div className="h-full rounded-full transition-all" style={{ width: `${pct}%`, background: color }} />
                    </div>
                  </div>
                )
              })}
            </div>
          )}
        </Card>

        <Card className="p-5 col-span-1">
          <div className="flex items-center justify-between mb-4">
            <h3 className="text-sm font-semibold text-[#FAFAFA]">Recent Repositories</h3>
            <Link to="/repositories" className="text-xs text-[#3B82F6] hover:text-[#60A5FA] flex items-center gap-1">
              View all <ArrowRight className="w-3 h-3" />
            </Link>
          </div>
          {!repos?.length ? (
            <EmptyState
              icon={<GitBranch className="w-8 h-8" />}
              title="No repositories"
              description="Import a GitHub repository to get started"
              action={<Link to="/repositories"><Button size="sm">Connect Repository</Button></Link>}
            />
          ) : (
            <div className="space-y-3">
              {repos.slice(0, 5).map((repo: any) => (
                <Link key={repo.id} to={`/repositories/${repo.id}`}>
                  <div className="flex items-center gap-3 p-2 rounded hover:bg-[#27272A] transition-colors">
                    <GitBranch className="w-4 h-4 text-[#3B82F6] shrink-0" />
                    <div className="min-w-0">
                      <div className="text-sm text-[#FAFAFA] truncate">{repo.full_name}</div>
                      <div className="text-xs text-[#71717A]">{repo.primary_language || 'Unknown'} · {formatRelativeTime(repo.last_synced_at || repo.created_at)}</div>
                    </div>
                    <span className={cn('text-xs px-1.5 py-0.5 rounded border ml-auto shrink-0', statusBadgeStyle(repo.status))}>
                      {repo.status}
                    </span>
                  </div>
                </Link>
              ))}
            </div>
          )}
        </Card>

        <Card className="p-5 col-span-1">
          <div className="flex items-center justify-between mb-4">
            <h3 className="text-sm font-semibold text-[#FAFAFA]">Agent Activity</h3>
            <Link to="/agents" className="text-xs text-[#3B82F6] hover:text-[#60A5FA] flex items-center gap-1">
              View all <ArrowRight className="w-3 h-3" />
            </Link>
          </div>
          {!agents?.length ? (
            <EmptyState icon={<Bot className="w-8 h-8" />} title="No agent runs yet" description="Launch an orchestrator workflow to begin" action={<Link to="/agents"><Button size="sm">Run Agents</Button></Link>} />
          ) : (
            <div className="space-y-3">
              {agents.slice(0, 5).map((ex: any) => (
                <div key={ex.id} className="flex items-start gap-3 p-2 rounded hover:bg-[#27272A]">
                  {ex.status === 'completed' ? (
                    <CheckCircle2 className="w-4 h-4 text-green-400 mt-0.5 shrink-0" />
                  ) : ex.status === 'failed' ? (
                    <AlertCircle className="w-4 h-4 text-red-400 mt-0.5 shrink-0" />
                  ) : (
                    <Clock className="w-4 h-4 text-yellow-400 mt-0.5 shrink-0" />
                  )}
                  <div className="min-w-0">
                    <div className="text-xs font-medium text-[#FAFAFA] truncate">{ex.workflow_type}</div>
                    <div className="text-xs text-[#71717A] truncate">{ex.goal?.slice(0, 48)}</div>
                    <div className="text-[11px] text-[#52525B] mt-0.5">{formatRelativeTime(ex.created_at)}</div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>

      <Card className="mt-6 p-5">
        <h3 className="text-sm font-semibold text-[#FAFAFA] mb-4">Quick Actions</h3>
        <div className="flex flex-wrap gap-3">
          <Link to="/repositories"><Button variant="outline" size="sm"><GitBranch className="w-4 h-4" /> Import Repository</Button></Link>
          <Link to="/bugs"><Button variant="outline" size="sm"><Bug className="w-4 h-4" /> Run Bug Analysis</Button></Link>
          <Link to="/reviews"><Button variant="outline" size="sm"><Code2 className="w-4 h-4" /> Review Code</Button></Link>
          <Link to="/agents"><Button variant="outline" size="sm"><Bot className="w-4 h-4" /> Launch Agents</Button></Link>
          <Link to="/assistant"><Button variant="outline" size="sm"><AlertCircle className="w-4 h-4" /> Ask AI Assistant</Button></Link>
        </div>
      </Card>
    </div>
  )
}
