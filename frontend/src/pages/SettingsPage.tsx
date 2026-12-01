import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, useEffect } from 'react'
import { User, Shield, Github, Cpu, Save, Eye, EyeOff } from 'lucide-react'
import { Card, Button, Input, Select, Badge, Alert, PageHeader, Tabs } from '@/components/ui'
import { api } from '@/services/api'
import { useAuthStore } from '@/stores'
import { cn } from '@/utils'

const SETTINGS_TABS = [
  { id: 'profile', label: 'Profile', icon: <User className="w-3.5 h-3.5" /> },
  { id: 'ai', label: 'AI Provider', icon: <Cpu className="w-3.5 h-3.5" /> },
  { id: 'github', label: 'GitHub', icon: <Github className="w-3.5 h-3.5" /> },
  { id: 'security', label: 'Security', icon: <Shield className="w-3.5 h-3.5" /> },
]

export default function SettingsPage() {
  const [tab, setTab] = useState('profile')
  const { user, updateUser } = useAuthStore()
  const qc = useQueryClient()

  const { data: settings } = useQuery({
    queryKey: ['user-settings'],
    queryFn: () => api.get<any>('/settings'),
  })

  const [profile, setProfile] = useState({ full_name: user?.full_name ?? '', username: user?.username ?? '' })
  const [profileSaved, setProfileSaved] = useState(false)
  const [profileError, setProfileError] = useState('')
  const saveProfile = async () => {
    setProfileError('')
    try {
      const res = await api.patch<any>('/auth/me', profile)
      updateUser(res)
      setProfileSaved(true)
      setTimeout(() => setProfileSaved(false), 2000)
    } catch (err: any) { setProfileError(err.message) }
  }

  const [passwords, setPasswords] = useState({ current: '', next: '', confirm: '' })
  const [showPw, setShowPw] = useState(false)
  const [pwStatus, setPwStatus] = useState<'idle' | 'ok' | 'error'>('idle')
  const [pwMsg, setPwMsg] = useState('')
  const changePassword = async () => {
    if (passwords.next !== passwords.confirm) { setPwMsg('Passwords do not match'); setPwStatus('error'); return }
    try {
      await api.post('/auth/change-password', { current_password: passwords.current, new_password: passwords.next })
      setPwStatus('ok'); setPwMsg('Password changed successfully')
      setPasswords({ current: '', next: '', confirm: '' })
    } catch (err: any) { setPwStatus('error'); setPwMsg(err.message) }
  }

  const [aiSettings, setAiSettings] = useState({
    preferred_ai_provider: settings?.preferred_ai_provider ?? 'gemini',
    preferred_model: settings?.preferred_model ?? '',
  })
  useEffect(() => {
    if (settings) {
      setAiSettings({
        preferred_ai_provider: settings.preferred_ai_provider ?? 'gemini',
        preferred_model: settings.preferred_model ?? '',
      })
    }
  }, [settings])

  const [aiSaved, setAiSaved] = useState(false)
  const saveAiSettings = async () => {
    try {
      await api.patch('/settings', aiSettings)
      qc.invalidateQueries({ queryKey: ['user-settings'] })
      setAiSaved(true); setTimeout(() => setAiSaved(false), 2000)
    } catch {}
  }

  const { data: ghStatus } = useQuery({
    queryKey: ['github-status'],
    queryFn: () => api.get<any>('/github/status'),
  })

  const connectGithub = async () => {
    try {
      const res = await api.get<{ authorize_url: string }>('/github/oauth/url')
      window.location.href = res.authorize_url
    } catch (err: any) { alert(err.message) }
  }

  const disconnectGithub = async () => {
    if (!confirm('Disconnect your GitHub account? Private repos will be inaccessible.')) return
    try {
      await api.delete('/github/disconnect')
      qc.invalidateQueries({ queryKey: ['github-status'] })
    } catch {}
  }

  return (
    <div className="p-6 max-w-2xl">
      <PageHeader title="Settings" description="Manage your account and integrations" />
      <Tabs tabs={SETTINGS_TABS} active={tab} onChange={setTab} />
      <div className="mt-6">

        {tab === 'profile' && (
          <Card className="p-5">
            <h2 className="text-sm font-semibold text-[#FAFAFA] mb-4">Profile Information</h2>
            {profileError && <Alert type="error" className="mb-3">{profileError}</Alert>}
            {profileSaved && <Alert type="success" className="mb-3">Profile saved!</Alert>}
            <div className="flex flex-col gap-4">
              <div className="flex items-center gap-4">
                <div className="w-14 h-14 rounded-full bg-[#3B82F6] flex items-center justify-center text-xl font-bold text-white">
                  {user?.full_name?.[0] ?? user?.username?.[0] ?? 'U'}
                </div>
                <div>
                  <p className="text-sm font-medium text-[#FAFAFA]">{user?.full_name || user?.username}</p>
                  <p className="text-xs text-[#71717A]">{user?.email}</p>
                  <Badge variant="default" className="mt-1">{user?.role}</Badge>
                </div>
              </div>
              <Input label="Full name" value={profile.full_name} onChange={(e) => setProfile((p) => ({ ...p, full_name: e.target.value }))} />
              <Input label="Username" value={profile.username} onChange={(e) => setProfile((p) => ({ ...p, username: e.target.value }))} />
              <Input label="Email" value={user?.email ?? ''} disabled helperText="Email cannot be changed after registration." />
              <Button onClick={saveProfile} className="self-start">
                <Save className="w-4 h-4" /> Save Profile
              </Button>
            </div>
          </Card>
        )}

        {tab === 'ai' && (
          <Card className="p-5">
            <h2 className="text-sm font-semibold text-[#FAFAFA] mb-4">AI Provider Settings</h2>
            {aiSaved && <Alert type="success" className="mb-3">Settings saved!</Alert>}
            <div className="flex flex-col gap-4">
              <div className="flex items-center gap-3 p-3 rounded-lg bg-[#18181B] border border-[#27272A]">
                <div className={cn('w-2 h-2 rounded-full', settings?.ai_configured ? 'bg-[#22C55E]' : 'bg-[#EF4444]')} />
                <span className="text-sm text-[#A1A1AA]">AI provider: <strong className="text-[#FAFAFA]">{settings?.ai_configured ? 'Configured' : 'Not configured'}</strong></span>
              </div>
              <Select
                label="Preferred AI Provider"
                options={[{ value: 'gemini', label: 'Google Gemini' }, { value: 'openai', label: 'OpenAI' }]}
                value={aiSettings.preferred_ai_provider}
                onChange={(v) => setAiSettings((s) => ({ ...s, preferred_ai_provider: v }))}
              />
              <Input
                label="Model override (optional)"
                placeholder="e.g. gemini-2.5-flash or gpt-4o-mini"
                value={aiSettings.preferred_model ?? ''}
                onChange={(e) => setAiSettings((s) => ({ ...s, preferred_model: e.target.value }))}
                helperText="Leave blank to use the system default model."
              />
              <Alert type="info">
                API keys are set via server environment variables (GEMINI_API_KEY / OPENAI_API_KEY) and are never exposed to the browser.
              </Alert>
              <Button onClick={saveAiSettings} className="self-start">
                <Save className="w-4 h-4" /> Save AI Settings
              </Button>
            </div>
          </Card>
        )}

        {tab === 'github' && (
          <Card className="p-5">
            <h2 className="text-sm font-semibold text-[#FAFAFA] mb-4">GitHub Integration</h2>
            <div className="flex flex-col gap-4">
              {ghStatus?.connected ? (
                <>
                  <div className="flex items-center gap-3 p-3 rounded-lg bg-[#18181B] border border-[#27272A]">
                    <div className="w-8 h-8 rounded-full overflow-hidden shrink-0">
                      <img src={ghStatus.avatar_url} alt="" className="w-full h-full object-cover" />
                    </div>
                    <div>
                      <p className="text-sm font-medium text-[#FAFAFA]">@{ghStatus.github_login || ghStatus.login}</p>
                      <p className="text-xs text-[#71717A]">Connected via GitHub OAuth</p>
                    </div>
                    <Badge variant="success" className="ml-auto">Connected</Badge>
                  </div>
                  <p className="text-xs text-[#71717A]">Scopes: {ghStatus.scopes || 'read:user, repo'}</p>
                  <Button variant="danger" size="sm" onClick={disconnectGithub} className="self-start">
                    Disconnect GitHub
                  </Button>
                </>
              ) : (
                <>
                  <Alert type="info">
                    Connect your GitHub account to access private repositories and publish code review comments.
                  </Alert>
                  {settings?.github_oauth_configured ? (
                    <Button onClick={connectGithub} className="self-start">
                      <Github className="w-4 h-4" /> Connect GitHub Account
                    </Button>
                  ) : (
                    <Alert type="warning">
                      GitHub OAuth is not configured on this server. Set GITHUB_CLIENT_ID and GITHUB_CLIENT_SECRET to enable it.
                    </Alert>
                  )}
                </>
              )}
            </div>
          </Card>
        )}

        {tab === 'security' && (
          <Card className="p-5">
            <h2 className="text-sm font-semibold text-[#FAFAFA] mb-4">Change Password</h2>
            {pwStatus !== 'idle' && (
              <Alert type={pwStatus === 'ok' ? 'success' : 'error'} className="mb-4">{pwMsg}</Alert>
            )}
            <div className="flex flex-col gap-4">
              <div className="flex flex-col gap-1">
                <label className="text-xs font-medium text-[#A1A1AA]">Current password</label>
                <div className="relative">
                  <input
                    type={showPw ? 'text' : 'password'}
                    value={passwords.current}
                    onChange={(e) => setPasswords((p) => ({ ...p, current: e.target.value }))}
                    className="w-full bg-[#18181B] border border-[#3F3F46] focus:border-[#3B82F6] rounded-lg px-3 py-2 pr-10 text-sm text-[#FAFAFA] outline-none"
                  />
                  <button type="button" onClick={() => setShowPw((s) => !s)} className="absolute right-3 top-1/2 -translate-y-1/2 text-[#71717A]">
                    {showPw ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                  </button>
                </div>
              </div>
              <Input label="New password" type="password" value={passwords.next} onChange={(e) => setPasswords((p) => ({ ...p, next: e.target.value }))} />
              <Input label="Confirm new password" type="password" value={passwords.confirm} onChange={(e) => setPasswords((p) => ({ ...p, confirm: e.target.value }))} />
              <Button onClick={changePassword} className="self-start">
                <Shield className="w-4 h-4" /> Change Password
              </Button>
            </div>
          </Card>
        )}
      </div>
    </div>
  )
}
