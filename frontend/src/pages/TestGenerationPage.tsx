import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { TestTube2, Download, Play } from 'lucide-react'
import {
  Card, Button, Select, EmptyState, Skeleton, Badge, PageHeader, Alert, CodeBlock
} from '@/components/ui'
import { api } from '@/services/api'

export default function TestGenerationPage() {
  const [repoId, setRepoId] = useState('')
  const [filePath, setFilePath] = useState('')
  const [symbolName, setSymbolName] = useState('')
  const [generating, setGenerating] = useState(false)
  const [executing, setExecuting] = useState(false)
  const [execResult, setExecResult] = useState<any>(null)
  const [result, setResult] = useState<any>(null)
  const [error, setError] = useState('')

  const { data: repos } = useQuery({ queryKey: ['repositories'], queryFn: () => api.get<any[]>('/repositories') })
  const { data: tests, isLoading, refetch } = useQuery({
    queryKey: ['tests', repoId],
    queryFn: () => api.get<any[]>(`/tests/repository/${repoId}`),
    enabled: !!repoId,
  })

  const generate = async () => {
    if (!repoId || !filePath.trim()) return
    setGenerating(true)
    setError('')
    setResult(null)
    setExecResult(null)
    try {
      const res = await api.post<any>('/tests/generate', {
        repository_id: repoId,
        target_file: filePath,
        target_symbol: symbolName || undefined,
      })
      setResult(res)
      await refetch()
    } catch (err: any) {
      setError(err.message || 'Test generation failed')
    } finally {
      setGenerating(false)
    }
  }

  const executeTest = async () => {
    if (!result?.id) return
    setExecuting(true)
    setExecResult(null)
    try {
      const res = await api.post<any>('/tests/execute', { generated_test_id: result.id })
      setExecResult(res)
    } catch (err: any) {
      setError(err.message || 'Test execution failed')
    } finally {
      setExecuting(false)
    }
  }

  const downloadTest = (code: string, name: string) => {
    const blob = new Blob([code], { type: 'text/plain' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `test_${name.replace(/[^a-z0-9]/gi, '_')}.py`
    a.click()
    URL.revokeObjectURL(url)
  }

  const repoList = repos ?? []
  const cases = result?.test_cases_summary ?? []

  return (
    <div className="p-6">
      <PageHeader title="Test Generation" description="AI-generated unit and edge-case tests for your code" />

      <Card className="p-4 mb-5 flex flex-wrap gap-3 items-end">
        <Select
          label="Repository"
          options={[{ value: '', label: 'Select repository…' }, ...repoList.map((r: any) => ({ value: r.id, label: r.full_name }))]}
          value={repoId}
          onChange={setRepoId}
          className="min-w-[180px]"
        />
        <div className="flex flex-col gap-1 flex-1 min-w-[200px]">
          <label className="text-xs font-medium text-[#A1A1AA]">File path</label>
          <input
            value={filePath}
            onChange={(e) => setFilePath(e.target.value)}
            placeholder="src/utils/helpers.py"
            className="w-full bg-[#18181B] border border-[#3F3F46] focus:border-[#3B82F6] rounded-lg px-3 py-2 text-sm text-[#FAFAFA] placeholder-[#52525B] outline-none"
          />
        </div>
        <div className="flex flex-col gap-1 min-w-[150px]">
          <label className="text-xs font-medium text-[#A1A1AA]">Function/class (optional)</label>
          <input
            value={symbolName}
            onChange={(e) => setSymbolName(e.target.value)}
            placeholder="parse_config"
            className="w-full bg-[#18181B] border border-[#3F3F46] focus:border-[#3B82F6] rounded-lg px-3 py-2 text-sm text-[#FAFAFA] placeholder-[#52525B] outline-none"
          />
        </div>
        <Button onClick={generate} loading={generating} disabled={!repoId || !filePath}>
          <TestTube2 className="w-4 h-4" /> Generate Tests
        </Button>
      </Card>

      {error && <Alert type="error" className="mb-4">{error}</Alert>}

      {result && (
        <Card className="mb-5 p-4">
          <div className="flex items-center justify-between mb-3">
            <div>
              <h2 className="text-sm font-semibold text-[#FAFAFA]">Generated Tests</h2>
              <p className="text-xs text-[#71717A] mt-0.5">
                {cases.length} test cases for <span className="font-mono">{result.target_file}</span>
              </p>
            </div>
            <div className="flex gap-2">
              <Button size="sm" variant="secondary" loading={executing} onClick={executeTest}>
                <Play className="w-4 h-4" /> Run Isolated
              </Button>
              <Button size="sm" variant="outline" onClick={() => downloadTest(result.test_code, result.target_file)}>
                <Download className="w-4 h-4" /> Download
              </Button>
            </div>
          </div>
          {execResult && (
            <Alert type={execResult.status === 'passed' ? 'success' : execResult.status === 'unavailable' ? 'warning' : 'error'} className="mb-3">
              <div className="font-medium">Execution Status: {execResult.status} ({execResult.execution_environment})</div>
              {execResult.failure_analysis && <div className="text-xs mt-1">{execResult.failure_analysis}</div>}
              {execResult.stdout && <pre className="text-xs mt-2 font-mono whitespace-pre-wrap">{execResult.stdout}</pre>}
              {execResult.stderr && <pre className="text-xs mt-1 font-mono whitespace-pre-wrap">{execResult.stderr}</pre>}
            </Alert>
          )}
          {result.explanation && <p className="text-sm text-[#A1A1AA] mb-3">{result.explanation}</p>}
          <CodeBlock code={result.test_code ?? ''} language="python" />
          {cases.length > 0 && (
            <div className="mt-3">
              <p className="text-xs font-medium text-[#71717A] mb-2">Test cases included:</p>
              <div className="flex flex-col gap-1">
                {cases.map((tc: any, i: number) => (
                  <div key={i} className="flex items-center gap-2 text-xs text-[#A1A1AA]">
                    <div className="w-1.5 h-1.5 rounded-full bg-[#3B82F6] shrink-0" />
                    <span className="font-medium">{tc.name}</span>
                    {tc.category && <Badge variant="default">{tc.category}</Badge>}
                    <span className="text-[#71717A]">{tc.description}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </Card>
      )}

      {repoId && (
        <div>
          <h2 className="text-sm font-medium text-[#71717A] mb-3">Recent Generated Tests</h2>
          {isLoading ? <Skeleton className="h-20" /> : (tests ?? []).length === 0 ? (
            <EmptyState icon={<TestTube2 className="w-5 h-5" />} title="No tests generated yet" />
          ) : (
            <div className="flex flex-col gap-2">
              {(tests ?? []).map((t: any) => (
                <Card key={t.id} className="p-3 flex items-center gap-3 cursor-pointer" onClick={() => { setResult(t); setExecResult(null) }}>
                  <TestTube2 className="w-4 h-4 text-[#F59E0B] shrink-0" />
                  <div className="flex-1 min-w-0">
                    <p className="text-sm text-[#FAFAFA] font-mono truncate">{t.target_file}</p>
                    <p className="text-xs text-[#71717A]">{t.test_cases_summary?.length ?? 0} test cases</p>
                  </div>
                  <Button size="sm" variant="ghost" onClick={(e) => { e.stopPropagation(); downloadTest(t.test_code, t.target_file) }}>
                    <Download className="w-3.5 h-3.5" />
                  </Button>
                </Card>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  )
}
