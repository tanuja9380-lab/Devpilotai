import { Routes, Route, Navigate } from 'react-router-dom'
import { useAuthStore } from '@/stores'
import { AppLayout } from '@/components/layout/AppLayout'
import { ProtectedRoute } from '@/components/auth/ProtectedRoute'
import LoginPage from '@/pages/auth/LoginPage'
import RegisterPage from '@/pages/auth/RegisterPage'
import ForgotPasswordPage from '@/pages/auth/ForgotPasswordPage'
import GitHubCallbackPage from '@/pages/auth/GitHubCallbackPage'
import OverviewPage from '@/pages/OverviewPage'
import RepositoriesPage from '@/pages/RepositoriesPage'
import RepositoryDetailPage from '@/pages/RepositoryDetailPage'
import IntelligencePage from '@/pages/IntelligencePage'
import BugAnalysisPage from '@/pages/BugAnalysisPage'
import CodeReviewPage from '@/pages/CodeReviewPage'
import TestGenerationPage from '@/pages/TestGenerationPage'
import ArchitecturePage from '@/pages/ArchitecturePage'
import AssistantPage from '@/pages/AssistantPage'
import AgentMonitorPage from '@/pages/AgentMonitorPage'
import AnalyticsPage from '@/pages/AnalyticsPage'
import SettingsPage from '@/pages/SettingsPage'

export default function App() {
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated)

  return (
    <Routes>
      {/* Public auth routes */}
      <Route path="/login" element={isAuthenticated ? <Navigate to="/" replace /> : <LoginPage />} />
      <Route path="/register" element={isAuthenticated ? <Navigate to="/" replace /> : <RegisterPage />} />
      <Route path="/forgot-password" element={<ForgotPasswordPage />} />

      {/* Protected app routes */}
      <Route element={<ProtectedRoute />}>
        <Route path="/oauth/github/callback" element={<GitHubCallbackPage />} />
        <Route element={<AppLayout><OverviewPage /></AppLayout>} path="/" />
        <Route element={<AppLayout><RepositoriesPage /></AppLayout>} path="/repositories" />
        <Route element={<AppLayout><RepositoryDetailPage /></AppLayout>} path="/repositories/:id" />
        <Route element={<AppLayout><IntelligencePage /></AppLayout>} path="/intelligence" />
        <Route element={<AppLayout><BugAnalysisPage /></AppLayout>} path="/bugs" />
        <Route element={<AppLayout><CodeReviewPage /></AppLayout>} path="/reviews" />
        <Route element={<AppLayout><TestGenerationPage /></AppLayout>} path="/tests" />
        <Route element={<AppLayout><ArchitecturePage /></AppLayout>} path="/architecture" />
        <Route element={<AppLayout><AssistantPage /></AppLayout>} path="/assistant" />
        <Route element={<AppLayout><AgentMonitorPage /></AppLayout>} path="/agents" />
        <Route element={<AppLayout><AnalyticsPage /></AppLayout>} path="/analytics" />
        <Route element={<AppLayout><SettingsPage /></AppLayout>} path="/settings" />
      </Route>

      {/* Fallback */}
      <Route path="*" element={<Navigate to={isAuthenticated ? "/" : "/login"} replace />} />
    </Routes>
  )
}
