import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Zap, Eye, EyeOff, UserPlus } from 'lucide-react'
import { Button, Input, Alert } from '@/components/ui'
import { useAuthStore } from '@/stores'
import { api } from '@/services/api'

export default function RegisterPage() {
  const navigate = useNavigate()
  const setAuth = useAuthStore((s) => s.setAuth)
  const [form, setForm] = useState({ email: '', username: '', full_name: '', password: '', confirm_password: '' })
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const [showPassword, setShowPassword] = useState(false)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    if (form.password !== form.confirm_password) { setError('Passwords do not match'); return }
    if (form.password.length < 8) { setError('Password must be at least 8 characters'); return }
    setLoading(true)
    try {
      const res = await api.post<{ access_token: string; refresh_token: string; user: any }>(
        '/auth/register', { email: form.email, username: form.username, full_name: form.full_name, password: form.password }
      )
      setAuth(res.user, res.access_token, res.refresh_token)
      navigate('/')
    } catch (err: any) {
      setError(err.message || 'Registration failed')
    } finally {
      setLoading(false)
    }
  }

  const update = (field: string) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setForm((f) => ({ ...f, [field]: e.target.value }))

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
          <h1 className="text-lg font-semibold text-[#FAFAFA] mb-1">Create account</h1>
          <p className="text-sm text-[#71717A] mb-6">Join DevPilot AI and start analysing code</p>
          {error && <Alert type="error" className="mb-4">{error}</Alert>}
          <form onSubmit={handleSubmit} className="flex flex-col gap-4">
            <Input label="Full name" placeholder="Jane Smith" value={form.full_name} onChange={update('full_name')} />
            <Input label="Username" placeholder="janesmith" value={form.username} onChange={update('username')} required />
            <Input label="Email" type="email" placeholder="you@example.com" value={form.email} onChange={update('email')} required />
            <div className="flex flex-col gap-1">
              <label className="text-xs font-medium text-[#A1A1AA]">Password</label>
              <div className="relative">
                <input
                  type={showPassword ? 'text' : 'password'}
                  placeholder="At least 8 characters"
                  value={form.password}
                  onChange={update('password')}
                  required
                  className="w-full bg-[#18181B] border border-[#3F3F46] focus:border-[#3B82F6] rounded-lg px-3 py-2 pr-10 text-sm text-[#FAFAFA] placeholder-[#52525B] outline-none"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((s) => !s)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-[#71717A] hover:text-[#A1A1AA]"
                >
                  {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>
            <Input
              label="Confirm password"
              type="password"
              placeholder="Repeat password"
              value={form.confirm_password}
              onChange={update('confirm_password')}
              required
            />
            <Button type="submit" loading={loading} className="w-full mt-2">
              <UserPlus className="w-4 h-4" /> Create Account
            </Button>
          </form>
        </div>
        <p className="text-center text-sm text-[#71717A] mt-4">
          Already have an account?{' '}
          <Link to="/login" className="text-[#3B82F6] hover:underline">Sign in</Link>
        </p>
      </div>
    </div>
  )
}
