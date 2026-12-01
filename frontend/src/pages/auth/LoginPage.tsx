import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Zap, Eye, EyeOff } from 'lucide-react'
import { Button, Input, Alert } from '@/components/ui'
import { useAuthStore } from '@/stores'
import { api } from '@/services/api'

export default function LoginPage() {
  const navigate = useNavigate()
  const setAuth = useAuthStore((s) => s.setAuth)
  const [form, setForm] = useState({ email_or_username: '', password: '' })
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const [showPassword, setShowPassword] = useState(false)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      const res = await api.post<{ access_token: string; refresh_token: string; user: any }>('/auth/login', form)
      setAuth(res.user, res.access_token, res.refresh_token)
      navigate('/')
    } catch (err: any) {
      setError(err.message || 'Login failed')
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
          <div>
            <div className="text-xl font-bold text-[#FAFAFA]">DevPilot AI</div>
            <div className="text-xs text-[#71717A]">Understand Code. Detect Problems. Build Better Software.</div>
          </div>
        </div>

        <div className="bg-[#111114] border border-[#27272A] rounded-xl p-6">
          <h1 className="text-lg font-semibold text-[#FAFAFA] mb-1">Sign in</h1>
          <p className="text-sm text-[#71717A] mb-6">Enter your credentials to continue</p>

          {error && <Alert type="error" className="mb-4">{error}</Alert>}

          <form onSubmit={handleSubmit} className="flex flex-col gap-4">
            <Input
              label="Email or username"
              placeholder="you@example.com"
              value={form.email_or_username}
              onChange={(e) => setForm((f) => ({ ...f, email_or_username: e.target.value }))}
              required autoFocus autoComplete="username"
            />
            <div className="flex flex-col gap-1">
              <label className="text-xs font-medium text-[#A1A1AA]">Password</label>
              <div className="relative">
                <input
                  type={showPassword ? 'text' : 'password'}
                  className="w-full bg-[#18181B] border border-[#27272A] rounded-md text-[#FAFAFA] placeholder-[#52525B] text-sm px-3 py-2 pr-10 focus:outline-none focus:ring-1 focus:ring-[#3B82F6] focus:border-[#3B82F6]"
                  placeholder="••••••••"
                  value={form.password}
                  onChange={(e) => setForm((f) => ({ ...f, password: e.target.value }))}
                  required autoComplete="current-password"
                />
                <button type="button" onClick={() => setShowPassword(!showPassword)} className="absolute right-3 top-1/2 -translate-y-1/2 text-[#71717A] hover:text-[#FAFAFA]">
                  {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>
            <div className="flex justify-end">
              <Link to="/forgot-password" className="text-xs text-[#3B82F6] hover:text-[#60A5FA]">Forgot password?</Link>
            </div>
            <Button type="submit" loading={loading} className="w-full">Sign In</Button>
          </form>

          <p className="text-sm text-[#71717A] text-center mt-6">
            Don't have an account?{' '}
            <Link to="/register" className="text-[#3B82F6] hover:text-[#60A5FA]">Sign up</Link>
          </p>
        </div>
      </div>
    </div>
  )
}
