import { useQuery } from '@tanstack/react-query'
import { useState, useRef, useEffect } from 'react'
import { Send, Bot, User, StopCircle, MessageSquare } from 'lucide-react'
import { Button, Card, EmptyState, PageHeader } from '@/components/ui'
import { api, streamChat } from '@/services/api'
import { cn } from '@/utils'

interface Message { role: 'user' | 'assistant'; content: string; citations?: any[] }

export default function AssistantPage() {
  const repos = useQuery({ queryKey: ['repositories'], queryFn: () => api.get<any[]>('/repositories') })
  const [selectedRepo, setSelectedRepo] = useState('')
  const [input, setInput] = useState('')
  const [messages, setMessages] = useState<Message[]>([])
  const [streaming, setStreaming] = useState(false)
  const [conversationId, setConversationId] = useState<string | undefined>()
  const bottomRef = useRef<HTMLDivElement>(null)
  const abortRef = useRef<(() => void) | null>(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  const sendMessage = async () => {
    if (!input.trim() || streaming) return
    const userMsg = input.trim()
    setInput('')
    setMessages((m) => [...m, { role: 'user', content: userMsg }])
    setStreaming(true)
    let assistantContent = ''

    const { abort } = await streamChat(
      { repository_id: selectedRepo || undefined, conversation_id: conversationId, message: userMsg },
      (token) => {
        assistantContent += token
        setMessages((m) => {
          const updated = [...m]
          const last = updated[updated.length - 1]
          if (last?.role === 'assistant') {
            updated[updated.length - 1] = { ...last, content: assistantContent }
          } else {
            updated.push({ role: 'assistant', content: assistantContent })
          }
          return updated
        })
      },
      (meta) => {
        if (meta.conversation_id) setConversationId(meta.conversation_id)
        if (meta.citations?.length) {
          setMessages((m) => {
            const updated = [...m]
            const last = updated[updated.length - 1]
            if (last?.role === 'assistant') {
              updated[updated.length - 1] = { ...last, citations: meta.citations }
              return updated
            }
            return [...updated, { role: 'assistant', content: '', citations: meta.citations }]
          })
        }
      },
      () => { setStreaming(false) },
      (err) => {
        setMessages((m) => {
          const updated = [...m]
          const last = updated[updated.length - 1]
          if (last?.role === 'assistant' && !last.content) {
            updated[updated.length - 1] = { ...last, content: `Error: ${err}` }
            return updated
          }
          return [...updated, { role: 'assistant', content: `Error: ${err}` }]
        })
        setStreaming(false)
      }
    )
    abortRef.current = abort
  }

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendMessage() }
  }

  const repoList = repos.data ?? []

  return (
    <div className="flex flex-col h-full p-6">
      <PageHeader title="AI Assistant" description="Ask questions about your codebase" />

      <div className="mb-4 flex items-center gap-3">
        <span className="text-xs text-[#71717A] shrink-0">Context:</span>
        <select
          value={selectedRepo}
          onChange={(e) => { setSelectedRepo(e.target.value); setMessages([]); setConversationId(undefined) }}
          className="bg-[#18181B] border border-[#3F3F46] rounded-lg px-3 py-1.5 text-sm text-[#FAFAFA] outline-none focus:border-[#3B82F6] flex-1 max-w-xs"
        >
          <option value="">No repository (general questions)</option>
          {repoList.map((r: any) => (
            <option key={r.id} value={r.id}>{r.full_name}</option>
          ))}
        </select>
        {messages.length > 0 && (
          <Button variant="ghost" size="sm" onClick={() => { setMessages([]); setConversationId(undefined) }}>
            Clear chat
          </Button>
        )}
      </div>

      <Card className="flex-1 overflow-y-auto p-4 mb-4 min-h-0">
        {messages.length === 0 ? (
          <EmptyState
            icon={<MessageSquare className="w-6 h-6" />}
            title="Ask anything about your code"
            description="Select a repository and ask about its architecture, functions, bugs, or how features work. The AI will cite specific files and line numbers."
          />
        ) : (
          <div className="flex flex-col gap-4">
            {messages.map((msg, i) => (
              <div key={i} className={cn('flex gap-3', msg.role === 'user' ? 'flex-row-reverse' : '')}>
                <div className={cn(
                  'w-7 h-7 rounded-full flex items-center justify-center shrink-0',
                  msg.role === 'assistant' ? 'bg-[#3B82F6]' : 'bg-[#27272A]'
                )}>
                  {msg.role === 'assistant' ? <Bot className="w-4 h-4 text-white" /> : <User className="w-4 h-4 text-[#A1A1AA]" />}
                </div>
                <div className={cn(
                  'max-w-[75%] rounded-xl px-4 py-3',
                  msg.role === 'user' ? 'bg-[#1E3A5F] text-[#FAFAFA]' : 'bg-[#18181B] text-[#D4D4D8]'
                )}>
                  <p className="text-sm whitespace-pre-wrap leading-relaxed">{msg.content}</p>
                  {msg.citations && msg.citations.length > 0 && (
                    <div className="mt-2 pt-2 border-t border-[#27272A] flex flex-wrap gap-1.5">
                      {msg.citations.map((c: any, idx: number) => (
                        <span
                          key={idx}
                          className="text-[11px] font-mono bg-[#09090B] text-[#A1A1AA] border border-[#27272A] rounded px-1.5 py-0.5"
                        >
                          {c.file_path}
                          {c.start_line ? `:${c.start_line}${c.end_line && c.end_line !== c.start_line ? `-${c.end_line}` : ''}` : ''}
                        </span>
                      ))}
                    </div>
                  )}
                  {streaming && i === messages.length - 1 && msg.role === 'assistant' && (
                    <span className="inline-block w-1.5 h-4 bg-[#3B82F6] ml-1 animate-pulse rounded-sm" />
                  )}
                </div>
              </div>
            ))}
            <div ref={bottomRef} />
          </div>
        )}
      </Card>

      <div className="flex gap-2">
        <textarea
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Ask about your code… (Enter to send, Shift+Enter for new line)"
          rows={2}
          className="flex-1 bg-[#18181B] border border-[#3F3F46] focus:border-[#3B82F6] rounded-lg px-3 py-2 text-sm text-[#FAFAFA] placeholder-[#52525B] outline-none resize-none"
        />
        {streaming ? (
          <Button variant="danger" onClick={() => { abortRef.current?.(); setStreaming(false) }}>
            <StopCircle className="w-4 h-4" />
          </Button>
        ) : (
          <Button onClick={sendMessage} disabled={!input.trim()}>
            <Send className="w-4 h-4" />
          </Button>
        )}
      </div>
    </div>
  )
}
