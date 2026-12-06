import { lazy, Suspense } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import { useAuth } from './hooks/useAuth'
import { LoadingSpinner } from './components/common/LoadingSpinner'
import ProtectedRoute from './routes/ProtectedRoute'
import LoginPage from './pages/Login/LoginPage'
import RegisterPage from './pages/Register/RegisterPage'
import VerifyOTPPage from './pages/VerifyOTP/VerifyOTPPage'
import DashboardPage from './pages/Dashboard/DashboardPage'
import SecuritySettingsPage from './pages/SecuritySettings/SecuritySettingsPage'
import TwoFactorSetupPage from './pages/TwoFactorSetup/TwoFactorSetupPage'
import LoginHistoryPage from './pages/LoginHistory/LoginHistoryPage'
import NotFoundPage from './pages/NotFound/NotFoundPage'

const SecurityLabPage = lazy(() => import('./pages/SecurityLab/SecurityLabPage'))

function RootRedirect() {
  const { status } = useAuth()

  if (status === 'loading') {
    return <LoadingSpinner label="Đang khôi phục phiên đăng nhập..." fullScreen />
  }

  return <Navigate to={status === 'authenticated' ? '/dashboard' : '/login'} replace />
}

function App() {
  return (
    <Routes>
      <Route path="/" element={<RootRedirect />} />
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route path="/verify-otp" element={<VerifyOTPPage />} />

      <Route element={<ProtectedRoute />}>
        <Route path="/dashboard" element={<DashboardPage />} />
        <Route path="/security" element={<SecuritySettingsPage />} />
        <Route path="/security/setup" element={<TwoFactorSetupPage />} />
        <Route path="/security/login-history" element={<LoginHistoryPage />} />
        <Route
          path="/security/lab"
          element={
            <Suspense fallback={<LoadingSpinner label="Đang tải trang Security Lab..." fullScreen />}>
              <SecurityLabPage />
            </Suspense>
          }
        />
      </Route>

      <Route path="*" element={<NotFoundPage />} />
    </Routes>
  )
}

export default App
