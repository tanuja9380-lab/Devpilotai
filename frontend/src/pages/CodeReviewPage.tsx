import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Code2 } from 'lucide-react'
import {
  Card, Button, Select, EmptyState, Skeleton, SeverityBadge, PageHeader, Badge, Alert, CodeBlock
} from '@/components/ui'
import { api } from '@/services/api'

export default function CodeReviewPage() {
  const [repoId, setRepoId] = useState('')
  const [reviewType, setReviewType] = useState<'pr' | 'commit' | 'raw_diff'>('pr')
  const [target, setTarget] = useState('')
  const [reviewing, setReviewing] = useState(false)
  const [result, setResult] = useState<any>(null)
  const [error, setError] = useState('')
  const [confirmPublish, setConfirmPublish] = useState(false)
  const [publishing, setPublishing] = useState(false)

  const { data: repos } = useQuery({ queryKey: ['repositories'], queryFn: () => api.get<any[]>('/repositories') })
  const { data: reviews, isLoading: reviewsLoading, refetch: refetchReviews } = useQuery({
    queryKey: ['reviews', repoId],
    queryFn: () => api.get<any[]>(`/reviews?repository_id=${repoId}`),
    enabled: !!repoId,
  })

  const startReview = async () => {
    if (!repoId || !target.trim()) return
    setReviewing(true)
    setError('')
    setResult(null)
    try {
      const payload: Record<string, unknown> = {
        repository_id: repoId,
        target_type: reviewType,
      }
      if (reviewType === 'pr') payload.pr_number = Number(target)
      else if (reviewType === 'commit') payload.commit_sha = target.trim()
      else payload.raw_diff = target

      const res = await api.post<any>('/reviews', payload)
      setResult(res)
      await refetchReviews()
    } catch (err: any) {
      setError(err.message || 'Review failed')
    } finally {
      setReviewing(false)
    }
  }

  const publishReview = async () => {
    if (!result?.id) return
    setPublishing(true)
    try {
      await api.post(`/reviews/${result.id}/publish`, { approved: true })
      setResult((r: any) => ({ ...r, published_to_github: true }))
      setConfirmPublish(false)
      await refetchReviews()
    } catch (err: any) {
      setError(err.message)
    } finally {
      setPublishing(false)
    }
  }

  const repoList = repos ?? []

  return (
    <div className="p-6">
      <PageHeader title="Code Review" description="AI-powered code review for PRs, commits, and diffs" />

      <Card className="p-4 mb-5 flex flex-wrap gap-3 items-end">
        <Select
          label="Repository"
          options={[{ value: '', label: 'Select repository…' }, ...repoList.map((r: any) => ({ value: r.id, label: r.full_name }))]}
          value={repoId}
          onChange={setRepoId}
          className="min-w-[180px]"
        />
        <Select
          label="Review type"
          options={[{ value: 'pr', label: 'Pull Request' }, { value: 'commit', label: 'Commit' }, { value: 'raw_diff', label: 'Raw Diff' }]}
          value={reviewType}
          onChange={(v) => setReviewType(v as any)}
          className="min-w-[140px]"
        />
        <div className="flex flex-col gap-1 flex-1 min-w-[180px]">
          <label className="text-xs font-medium text-[#A1A1AA]">
            {reviewType === 'pr' ? 'PR number' : reviewType === 'commit' ? 'Commit SHA' : 'Diff text'}
          </label>
          <input
            value={target}
            onChange={(e) => setTarget(e.target.value)}
            placeholder={reviewType === 'pr' ? '42' : reviewType === 'commit' ? 'abc1234' : 'Paste unified diff…'}
            className="w-full bg-[#18181B] border border-[#3F3F46] focus:border-[#3B82F6] rounded-lg px-3 py-2 text-sm text-[#FAFAFA] placeholder-[#52525B] outline-none"
          />
        </div>
        <Button onClick={startReview} loading={reviewing} disabled={!repoId || !target}>
          <Code2 className="w-4 h-4" /> Start Review
        </Button>
      </Card>

      {error && <Alert type="error" className="mb-4">{error}</Alert>}

      {result && (
        <Card className="mb-5 p-4">
          <div className="flex items-start justify-between mb-3">
            <div>
              <h2 className="text-sm font-semibold text-[#FAFAFA]">Review Summary</h2>
              <p className="text-xs text-[#71717A] mt-0.5">{result.summary}</p>
            </div>
            <div className="flex items-center gap-2">
              <Badge variant={result.published_to_github ? 'success' : 'default'}>
                {result.published_to_github ? 'published' : 'draft'}
              </Badge>
              {!result.published_to_github && (
                <Button size="sm" variant="outline" onClick={() => setConfirmPublish(true)}>
                  Publish to GitHub
                </Button>
              )}
            </div>
          </div>

          {confirmPublish && (
            <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
              <Card className="p-6 max-w-sm w-full mx-4">
                <h3 className="text-base font-semibold text-[#FAFAFA] mb-2">Publish Review?</h3>
                <p className="text-sm text-[#A1A1AA] mb-4">
                  This will post the review comments to GitHub on your behalf. The original code is not modified.
                </p>
                <div className="flex gap-2 justify-end">
                  <Button variant="ghost" onClick={() => setConfirmPublish(false)}>Cancel</Button>
                  <Button loading={publishing} onClick={publishReview}>Confirm & Publish</Button>
                </div>
              </Card>
            </div>
          )}

          {result.findings && result.findings.length > 0 && (
            <div className="flex flex-col gap-2 mt-3">
              {result.findings.map((c: any, i: number) => (
                <div key={i} className="bg-[#18181B] rounded-lg p-3">
                  <div className="flex items-center gap-2 mb-1">
                    <SeverityBadge severity={c.severity} />
                    <span className="text-xs font-medium text-[#FAFAFA]">{c.title}</span>
                  </div>
                  <p className="text-xs text-[#71717A] font-mono mb-1">{c.file_path}{c.line && `:${c.line}`}</p>
                  <p className="text-sm text-[#A1A1AA]">{c.reasoning || c.body}</p>
                  {c.suggested_change && <CodeBlock code={c.suggested_change} />}
                </div>
              ))}
            </div>
          )}
        </Card>
      )}

      {repoId && (
        <div>
          <h2 className="text-sm font-medium text-[#71717A] mb-3">Recent Reviews</h2>
          {reviewsLoading ? (
            <Skeleton className="h-16" />
          ) : (reviews ?? []).length === 0 ? (
            <EmptyState icon={<Code2 className="w-5 h-5" />} title="No reviews yet" />
          ) : (
            <div className="flex flex-col gap-2">
              {(reviews ?? []).map((r: any) => (
                <Card key={r.id} className="p-3 flex items-center gap-3 cursor-pointer" onClick={() => setResult(r)}>
                  <Badge variant={r.published_to_github ? 'success' : 'default'}>
                    {r.published_to_github ? 'published' : 'draft'}
                  </Badge>
                  <span className="text-sm text-[#FAFAFA] flex-1 truncate">{r.target_ref || r.summary}</span>
                  <span className="text-xs text-[#71717A]">{r.target_type}</span>
                </Card>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  )
}
