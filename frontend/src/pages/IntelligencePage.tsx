import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Search, Brain, FileCode } from 'lucide-react'
import { Card, Button, EmptyState, Skeleton, Badge, PageHeader, Alert } from '@/components/ui'
import { api } from '@/services/api'

export default function IntelligencePage() {
  const [repoId, setRepoId] = useState('')
  const [query, setQuery] = useState('')
  const [searching, setSearching] = useState(false)
  const [hits, setHits] = useState<any[] | null>(null)
  const [error, setError] = useState('')

  const { data: repos } = useQuery({ queryKey: ['repositories'], queryFn: () => api.get<any[]>('/repositories') })

  const runSearch = async (q: string) => {
    if (!q.trim() || !repoId) {
      if (!repoId) setError('Please select a repository first.')
      return
    }
    setSearching(true)
    setError('')
    setHits(null)
    try {
      const r = await api.post<any[]>('/intelligence/search', {
        repository_id: repoId,
        query: q,
        top_k: 8,
      })
      setHits(r)
    } catch (err: any) {
      setError(err.message || 'Search failed')
    } finally {
      setSearching(false)
    }
  }

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    runSearch(query)
  }

  const repoList = repos ?? []

  return (
    <div className="p-6">
      <PageHeader title="Code Intelligence" description="Semantic search and codebase understanding powered by RAG" />

      <Card className="p-4 mb-5">
        <form onSubmit={handleSubmit} className="flex flex-col gap-3">
          <div className="flex gap-3">
            <select
              value={repoId}
              onChange={(e) => setRepoId(e.target.value)}
              className="bg-[#18181B] border border-[#3F3F46] rounded-lg px-3 py-2 text-sm text-[#FAFAFA] outline-none focus:border-[#3B82F6] min-w-[200px]"
            >
              <option value="">Select a repository…</option>
              {repoList.map((r: any) => <option key={r.id} value={r.id}>{r.full_name}</option>)}
            </select>
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="e.g. Where is authentication implemented? How does payment work?"
              className="flex-1 bg-[#18181B] border border-[#3F3F46] focus:border-[#3B82F6] rounded-lg px-3 py-2 text-sm text-[#FAFAFA] placeholder-[#52525B] outline-none"
            />
            <Button type="submit" loading={searching} disabled={!query.trim() || !repoId}>
              <Search className="w-4 h-4" /> Search
            </Button>
          </div>
        </form>
        <div className="flex flex-wrap gap-2 mt-3">
          {['Explain the architecture', 'Where is authentication?', 'How does the payment flow work?', 'Find the main entry point'].map((s) => (
            <button
              key={s}
              type="button"
              onClick={() => { setQuery(s); if (repoId) runSearch(s) }}
              className="text-xs bg-[#27272A] hover:bg-[#3F3F46] text-[#A1A1AA] px-2 py-1 rounded-md transition-colors"
            >
              {s}
            </button>
          ))}
        </div>
      </Card>

      {error && <Alert type="error" className="mb-4">{error}</Alert>}

      {searching && (
        <div className="flex flex-col gap-3">
          {[...Array(3)].map((_, i) => <Skeleton key={i} className="h-24" />)}
        </div>
      )}

      {hits !== null && !searching && (
        <div className="flex flex-col gap-4">
          {hits.length > 0 ? (
            <div>
              <h2 className="text-xs font-medium text-[#71717A] mb-3">Matching Code Chunks ({hits.length})</h2>
              <div className="flex flex-col gap-2">
                {hits.map((r: any, i: number) => (
                  <Card key={i} className="p-3">
                    <div className="flex items-center gap-2 mb-2">
                      <FileCode className="w-3.5 h-3.5 text-[#3B82F6] shrink-0" />
                      <span className="text-xs font-mono text-[#FAFAFA]">{r.file_path}</span>
                      {r.start_line && (
                        <Badge variant="default">L{r.start_line}{r.end_line && r.end_line !== r.start_line ? `-${r.end_line}` : ''}</Badge>
                      )}
                      <Badge variant="default">{r.language}</Badge>
                      {r.score != null && (
                        <span className="ml-auto text-xs text-[#52525B]">{(r.score * 100).toFixed(0)}% match</span>
                      )}
                    </div>
                    {r.symbol_name && (
                      <p className="text-xs text-[#71717A] mb-1"><span className="font-mono">{r.symbol_name}</span> ({r.symbol_type})</p>
                    )}
                    {r.content && (
                      <pre className="text-xs text-[#D4D4D8] bg-[#0D0D0F] rounded-md p-3 overflow-x-auto font-mono leading-relaxed max-h-40 overflow-y-auto">
                        {r.content.slice(0, 600)}{r.content.length > 600 ? '\n…' : ''}
                      </pre>
                    )}
                  </Card>
                ))}
              </div>
            </div>
          ) : (
            <EmptyState
              icon={<Search className="w-5 h-5" />}
              title="No results found"
              description="Try a different query or make sure the repository has been indexed."
            />
          )}
        </div>
      )}

      {hits === null && !searching && !error && (
        <EmptyState
          icon={<Brain className="w-6 h-6" />}
          title="Ask anything about your codebase"
          description="Select an indexed repository and use natural language to search functions, architecture, and execution flows."
        />
      )}
    </div>
  )
}
