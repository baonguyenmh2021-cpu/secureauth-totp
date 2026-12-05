
import { Navigate, Route, Routes } from 'react-router-dom'

import ProtectedRoute from './routes/ProtectedRoute'
import LoginPage from './pages/Login/LoginPage'
import RegisterPage from './pages/Register/RegisterPage'
import VerifyOTPPage from './pages/VerifyOTP/VerifyOTPPage'
import DashboardPage from './pages/Dashboard/DashboardPage'
import SecuritySettingsPage from './pages/SecuritySettings/SecuritySettingsPage'
import TwoFactorSetupPage from './pages/TwoFactorSetup/TwoFactorSetupPage'
import LoginHistoryPage from './pages/LoginHistory/LoginHistoryPage'

import { useAuth } from './hooks/useAuth'

function App() {
  const { status } = useAuth()

  return (
    <Routes>
      <Route
        path="/"
        element={
          <Navigate
            to={status === 'authenticated' ? '/dashboard' : '/login'}
            replace
          />
        }
      />

      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route path="/verify-otp" element={<VerifyOTPPage />} />

      <Route element={<ProtectedRoute />}>
  <Route path="/security/login-history" element={<LoginHistoryPage />} />
  <Route path="/dashboard" element={<DashboardPage />} />
  <Route path="/security" element={<SecuritySettingsPage />} />
  <Route path="/security/setup" element={<TwoFactorSetupPage />} />
</Route>

      <Route
        path="*"
        element={
          <Navigate
            to="/"
            replace
          />
        }
      />
    </Routes>
  )
}

export default App
