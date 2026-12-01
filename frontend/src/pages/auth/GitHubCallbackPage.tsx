import { useEffect, useRef, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { useQueryClient } from '@tanstack/react-query'
import { Github } from 'lucide-react'
import { Alert, Button, Card } from '@/components/ui'
import { api } from '@/services/api'

export default function GitHubCallbackPage() {
  const [searchParams] = useSearchParams()
  const navigate = useNavigate()
  const qc = useQueryClient()
  const exchangedRef = useRef(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (exchangedRef.current) return
    exchangedRef.current = true

    const oauthError = searchParams.get('error')
    if (oauthError) {
      setError(searchParams.get('error_description') || `GitHub authorization failed: ${oauthError}`)
      return
    }

    const code = searchParams.get('code')
    const state = searchParams.get('state')
    if (!code || !state) {
      setError('Missing GitHub authorization code or state parameter.')
      return
    }

    api
      .post('/github/oauth/callback', { code, state })
      .then(() => {
        qc.invalidateQueries({ queryKey: ['github-status'] })
        navigate('/settings', { replace: true })
      })
      .catch((err: any) => {
        setError(err?.message || 'Failed to complete GitHub connection.')
      })
  }, [navigate, qc, searchParams])

  return (
    <div className="min-h-screen bg-[#09090B] flex items-center justify-center px-4">
      <Card className="w-full max-w-md p-6">
        <div className="flex items-center gap-3 mb-4">
          <div className="w-9 h-9 rounded-lg bg-[#27272A] flex items-center justify-center">
            <Github className="w-5 h-5 text-[#FAFAFA]" />
          </div>
          <div>
            <h1 className="text-base font-semibold text-[#FAFAFA]">GitHub Connection</h1>
            <p className="text-xs text-[#71717A]">Completing OAuth authorization…</p>
          </div>
        </div>

        {error ? (
          <div className="flex flex-col gap-4">
            <Alert type="error">{error}</Alert>
            <Button onClick={() => navigate('/settings', { replace: true })} className="self-start">
              Back to Settings
            </Button>
          </div>
        ) : (
          <p className="text-sm text-[#A1A1AA]">Connecting your GitHub account, please wait…</p>
        )}
      </Card>
    </div>
  )
}
