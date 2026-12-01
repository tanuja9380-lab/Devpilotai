import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Zap, Mail, ArrowLeft } from 'lucide-react'
import { Button, Input, Alert } from '@/components/ui'
import { api } from '@/services/api'

export default function ForgotPasswordPage() {
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [status, setStatus] = useState<'idle' | 'sent' | 'error'>('idle')
  const [message, setMessage] = useState('')
  const [loading, setLoading] = useState(false)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setLoading(true)
    try {
      const res = await api.post<{ message: string; dev_reset_token?: string }>(
        '/auth/password-reset/request', { email }
      )
      setMessage(res.message)
      setStatus('sent')
    } catch (err: any) {
      setMessage(err.message || 'Failed to send reset email')
      setStatus('error')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-screen bg-[#09090B] flex flex-col items-center justify-center px-4">
      <div className="w-full max-w-sm">
        <div className="flex items-center gap-3 justify-center mb-8">
          <div className="w-9 h-9 rounded-lg bg-[#3B82F6] flex items-center justify-center">
            <Zap className="w-5 h-5 text-white" />
          </div>
          <span className="text-xl font-bold text-[#FAFAFA]">DevPilot AI</span>
        </div>
        <div className="bg-[#111114] border border-[#27272A] rounded-xl p-6">
          <h1 className="text-lg font-semibold text-[#FAFAFA] mb-1">Reset Password</h1>
          <p className="text-sm text-[#71717A] mb-6">Enter your email and we'll send reset instructions.</p>
          {status === 'sent' ? (
            <div className="flex flex-col gap-4">
              <Alert type="success">{message}</Alert>
              <Button variant="secondary" onClick={() => navigate('/login')} className="w-full">
                <ArrowLeft className="w-4 h-4" /> Back to Login
              </Button>
            </div>
          ) : (
            <form onSubmit={handleSubmit} className="flex flex-col gap-4">
              {status === 'error' && <Alert type="error">{message}</Alert>}
              <Input
                label="Email address"
                type="email"
                placeholder="you@example.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required autoFocus
              />
              <Button type="submit" loading={loading} className="w-full">
                <Mail className="w-4 h-4" /> Send Reset Link
              </Button>
            </form>
          )}
        </div>
        <p className="text-center text-sm text-[#71717A] mt-4">
          <Link to="/login" className="text-[#3B82F6] hover:underline">← Back to login</Link>
        </p>
      </div>
    </div>
  )
}
