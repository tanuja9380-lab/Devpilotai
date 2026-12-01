import { Navigate, Outlet } from 'react-router-dom'
import { useAuthStore } from '@/stores'

export function ProtectedRoute() {
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated)
  return isAuthenticated ? <Outlet /> : <Navigate to="/login" replace />
}
