import { useAuthStore } from '@/stores'

// API base — handled by Vite proxy in dev, nginx/FastAPI in prod, or explicit VITE_API_URL
const API_ORIGIN = (import.meta.env.VITE_API_URL || '').replace(/\/$/, '')
const BASE_URL = `${API_ORIGIN}/api/v1`

let refreshPromise: Promise<string | null> | null = null

function getAuthHeader(): Record<string, string> {
  const token = useAuthStore.getState().accessToken || localStorage.getItem('access_token')
  return token ? { Authorization: `Bearer ${token}` } : {}
}

async function refreshAccessToken(): Promise<string | null> {
  if (refreshPromise) return refreshPromise

  refreshPromise = (async () => {
    const { refreshToken, setAuth, clearAuth } = useAuthStore.getState()
    if (!refreshToken) {
      clearAuth()
      return null
    }
    try {
      const res = await fetch(`${BASE_URL}/auth/refresh`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: refreshToken }),
      })
      if (!res.ok) {
        clearAuth()
        return null
      }
      const data = await res.json()
      setAuth(data.user, data.access_token, data.refresh_token)
      return data.access_token as string
    } catch {
      clearAuth()
      return null
    } finally {
      refreshPromise = null
    }
  })()

  return refreshPromise
}

function shouldSkipRefresh(path: string): boolean {
  return (
    path.startsWith('/auth/login') ||
    path.startsWith('/auth/register') ||
    path.startsWith('/auth/refresh')
  )
}

async function fetchWithRefresh(url: string, path: string, init: RequestInit): Promise<Response> {
  let res = await fetch(url, init)
  if (res.status === 401 && !shouldSkipRefresh(path)) {
    const newToken = await refreshAccessToken()
    if (newToken) {
      const retryHeaders = new Headers(init.headers)
      retryHeaders.set('Authorization', `Bearer ${newToken}`)
      res = await fetch(url, { ...init, headers: retryHeaders })
    }
  }
  return res
}

async function request<T>(
  method: string,
  path: string,
  body?: unknown,
  options: RequestInit = {}
): Promise<T> {
  const url = `${BASE_URL}${path}`
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...getAuthHeader(),
    ...((options.headers as Record<string, string>) || {}),
  }

  const res = await fetchWithRefresh(url, path, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
    ...options,
  })

  if (!res.ok) {
    const errorData = await res.json().catch(() => ({ error: { message: res.statusText, code: 'network_error', details: [] } }))
    const err = new Error(errorData?.error?.message || errorData?.detail || res.statusText) as Error & { code?: string; status?: number; details?: unknown[] }
    err.code = errorData?.error?.code
    err.status = res.status
    err.details = errorData?.error?.details
    throw err
  }

  if (res.status === 204) return undefined as T
  return res.json()
}

export const api = {
  get: <T>(path: string, options?: RequestInit) => request<T>('GET', path, undefined, options),
  post: <T>(path: string, body?: unknown) => request<T>('POST', path, body),
  patch: <T>(path: string, body?: unknown) => request<T>('PATCH', path, body),
  delete: <T>(path: string) => request<T>('DELETE', path),
}

export async function streamChat(
  body: { repository_id?: string; conversation_id?: string; message: string; top_k?: number },
  onToken: (token: string) => void,
  onMeta: (meta: { conversation_id: string; citations: unknown[] }) => void,
  onDone: (info: { message_id: string }) => void,
  onError: (msg: string) => void
): Promise<{ abort: () => void }> {
  const controller = new AbortController()
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...getAuthHeader(),
  }

  try {
    const res = await fetchWithRefresh(`${BASE_URL}/intelligence/chat/stream`, '/intelligence/chat/stream', {
      method: 'POST',
      headers,
      body: JSON.stringify(body),
      signal: controller.signal,
    })

    if (!res.ok || !res.body) {
      const errorData = await res.json().catch(() => null)
      const msg = errorData?.error?.message || errorData?.detail || res.statusText
      onError(`Stream request failed: ${msg}`)
      return { abort: () => {} }
    }

    const reader = res.body.getReader()
    const decoder = new TextDecoder()

    ;(async () => {
      let finished = false
      const finishDone = (messageId = '') => {
        if (!finished) {
          finished = true
          onDone({ message_id: messageId })
        }
      }
      const finishError = (msg: string) => {
        if (!finished) {
          finished = true
          onError(msg)
        }
      }

      const processBlock = (block: string) => {
        const lines = block.replace(/\r/g, '').split('\n')
        let eventName = 'message'
        const dataLines: string[] = []

        for (const line of lines) {
          if (line.startsWith('event:')) {
            eventName = line.slice(6).trim()
          } else if (line.startsWith('data:')) {
            dataLines.push(line.slice(5).trimStart())
          }
        }

        const dataText = dataLines.join('\n').trim()
        if (!dataText) return

        try {
          const parsed = JSON.parse(dataText)
          if (eventName === 'token') {
            onToken(typeof parsed === 'string' ? parsed : (parsed.content ?? parsed.token ?? ''))
          } else if (eventName === 'metadata') {
            onMeta({
              conversation_id: parsed.conversation_id ?? '',
              citations: Array.isArray(parsed.citations) ? parsed.citations : [],
            })
          } else if (eventName === 'citations') {
            onMeta({ conversation_id: '', citations: Array.isArray(parsed) ? parsed : [] })
          } else if (eventName === 'done') {
            finishDone(parsed.message_id ?? '')
          } else if (eventName === 'error') {
            finishError(parsed.message ?? parsed.content ?? JSON.stringify(parsed))
          }
        } catch {
          // non-JSON data line, ignore
        }
      }

      try {
        let buffer = ''
        while (true) {
          const { done, value } = await reader.read()
          if (done) {
            if (buffer.trim()) processBlock(buffer)
            finishDone('')
            break
          }

          buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, '\n')
          const blocks = buffer.split('\n\n')
          buffer = blocks.pop() ?? ''

          for (const block of blocks) {
            if (block.trim()) processBlock(block)
          }
        }
      } catch (e: any) {
        if (e?.name !== 'AbortError') finishError(e?.message ?? 'Stream error')
      }
    })()
  } catch (e: any) {
    if (e?.name !== 'AbortError') onError(e?.message ?? 'Request failed')
  }

  return { abort: () => controller.abort() }
}
