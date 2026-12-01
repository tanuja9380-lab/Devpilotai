import { useQuery } from '@tanstack/react-query'
import { TrendingUp, Bug, TestTube2, Code2, GitBranch, Cpu } from 'lucide-react'
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
  PieChart, Pie, Cell
} from 'recharts'
import { Card, Skeleton, PageHeader } from '@/components/ui'
import { api } from '@/services/api'

const SEVERITY_COLORS: Record<string, string> = {
  critical: '#EF4444', high: '#F97316', medium: '#F59E0B', low: '#3B82F6', informational: '#6366F1',
}

const LANG_COLORS = ['#3B82F6', '#22C55E', '#F59E0B', '#EC4899', '#8B5CF6', '#06B6D4', '#F97316']

export default function AnalyticsPage() {
  const { data: overview, isLoading } = useQuery({
    queryKey: ['analytics-overview'],
    queryFn: () => api.get<any>('/analytics/overview'),
  })
  const { data: usage } = useQuery({
    queryKey: ['analytics-usage'],
    queryFn: () => api.get<any>('/analytics/usage'),
  })

  const kpis = [
    { label: 'Repositories', value: overview?.connected_repositories ?? 0, icon: GitBranch, color: '#3B82F6' },
    { label: 'Issues Detected', value: overview?.issues_detected ?? 0, icon: Bug, color: '#EF4444' },
    { label: 'Code Reviews', value: overview?.code_reviews_count ?? 0, icon: Code2, color: '#22C55E' },
    { label: 'Tests Generated', value: overview?.generated_tests_count ?? 0, icon: TestTube2, color: '#F59E0B' },
    { label: 'Agent Runs', value: overview?.agent_executions_count ?? 0, icon: Cpu, color: '#8B5CF6' },
    { label: 'AI Tokens Used', value: (usage?.total_tokens ?? 0).toLocaleString(), icon: TrendingUp, color: '#06B6D4' },
  ]

  const severityData = (overview?.severity_distribution ?? []).map((d: any) => ({
    name: d.severity,
    value: d.count,
    color: SEVERITY_COLORS[d.severity?.toLowerCase()] ?? '#3B82F6',
  }))

  const langData = (overview?.language_distribution ?? []).map((d: any) => ({
    name: d.language,
    value: d.files,
  }))

  const moduleUsage = usage?.token_breakdown_by_module ?? []

  if (isLoading) {
    return (
      <div className="p-6">
        <PageHeader title="Analytics" description="Usage metrics and insights" />
        <div className="grid grid-cols-2 md:grid-cols-3 gap-4 mb-6">
          {[...Array(6)].map((_, i) => <Skeleton key={i} className="h-24" />)}
        </div>
      </div>
    )
  }

  return (
    <div className="p-6">
      <PageHeader title="Analytics" description="Usage metrics and insights across all repositories" />

      <div className="grid grid-cols-2 md:grid-cols-3 gap-4 mb-6">
        {kpis.map((kpi) => (
          <Card key={kpi.label} className="p-4">
            <div className="flex items-start gap-3">
              <div className="w-9 h-9 rounded-lg flex items-center justify-center shrink-0" style={{ backgroundColor: kpi.color + '22' }}>
                <kpi.icon className="w-5 h-5" style={{ color: kpi.color }} />
              </div>
              <div>
                <p className="text-xs text-[#71717A]">{kpi.label}</p>
                <p className="text-xl font-bold text-[#FAFAFA]">{kpi.value}</p>
              </div>
            </div>
          </Card>
        ))}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-5 mb-5">
        {severityData.length > 0 && (
          <Card className="p-4">
            <h2 className="text-sm font-semibold text-[#FAFAFA] mb-4">Issues by Severity</h2>
            <ResponsiveContainer width="100%" height={200}>
              <PieChart>
                <Pie data={severityData} cx="50%" cy="50%" innerRadius={55} outerRadius={80} dataKey="value" nameKey="name">
                  {severityData.map((entry: any, i: number) => <Cell key={i} fill={entry.color} />)}
                </Pie>
                <Tooltip
                  contentStyle={{ background: '#111114', border: '1px solid #27272A', borderRadius: 8 }}
                  itemStyle={{ color: '#FAFAFA' }}
                />
              </PieChart>
            </ResponsiveContainer>
            <div className="flex flex-wrap gap-2 justify-center mt-2">
              {severityData.map((d: any) => (
                <div key={d.name} className="flex items-center gap-1.5 text-xs text-[#A1A1AA] capitalize">
                  <div className="w-2 h-2 rounded-full" style={{ backgroundColor: d.color }} />
                  {d.name}: {d.value}
                </div>
              ))}
            </div>
          </Card>
        )}

        {langData.length > 0 && (
          <Card className="p-4">
            <h2 className="text-sm font-semibold text-[#FAFAFA] mb-4">Language Distribution</h2>
            <ResponsiveContainer width="100%" height={200}>
              <BarChart data={langData} layout="vertical" margin={{ left: 10 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#27272A" horizontal={false} />
                <XAxis type="number" tick={{ fill: '#71717A', fontSize: 11 }} />
                <YAxis type="category" dataKey="name" tick={{ fill: '#A1A1AA', fontSize: 11 }} width={70} />
                <Tooltip
                  contentStyle={{ background: '#111114', border: '1px solid #27272A', borderRadius: 8 }}
                  itemStyle={{ color: '#FAFAFA' }}
                />
                <Bar dataKey="value" radius={[0, 4, 4, 0]}>
                  {langData.map((_: any, i: number) => <Cell key={i} fill={LANG_COLORS[i % LANG_COLORS.length]} />)}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </Card>
        )}
      </div>

      {moduleUsage.length > 0 && (
        <Card className="p-4">
          <h2 className="text-sm font-semibold text-[#FAFAFA] mb-4">Token Usage by Module</h2>
          <ResponsiveContainer width="100%" height={200}>
            <BarChart data={moduleUsage}>
              <CartesianGrid strokeDasharray="3 3" stroke="#27272A" />
              <XAxis dataKey="module" tick={{ fill: '#71717A', fontSize: 11 }} />
              <YAxis tick={{ fill: '#71717A', fontSize: 11 }} />
              <Tooltip
                contentStyle={{ background: '#111114', border: '1px solid #27272A', borderRadius: 8 }}
                itemStyle={{ color: '#FAFAFA' }}
              />
              <Bar dataKey="tokens" fill="#3B82F6" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </Card>
      )}

      {!overview && (
        <div className="text-center py-16 text-[#52525B] text-sm">
          No analytics data yet — import a repository and run analysis to see metrics here.
        </div>
      )}
    </div>
  )
}
