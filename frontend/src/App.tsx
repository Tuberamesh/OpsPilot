import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AuthProvider } from './auth/AuthProvider'
import { RequireRole, RequireUser } from './auth/RouteGuards'
import { AdminUsersPage } from './pages/AdminUsersPage'
import { AppLayout } from './components/AppLayout'
import { CreateIncidentPage } from './pages/CreateIncidentPage'
import { DashboardPage } from './pages/DashboardPage'
import { IncidentDetailPage } from './pages/IncidentDetailPage'
import { InvestigationDetailPage } from './pages/InvestigationDetailPage'
import { InvestigationListPage } from './pages/InvestigationListPage'
import { KnowledgeBasePage } from './pages/KnowledgeBasePage'
import { LoginPage } from './pages/LoginPage'
import { PlaceholderPage } from './pages/PlaceholderPage'
import { RegisterPage } from './pages/RegisterPage'
import './layout.css'

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route path="login" element={<LoginPage />} />
          <Route path="register" element={<RegisterPage />} />
          <Route
            element={
              <RequireUser>
                <AppLayout />
              </RequireUser>
            }
          >
            <Route index element={<DashboardPage />} />
            <Route path="investigations" element={<InvestigationListPage />} />
            <Route path="investigations/:investigationId" element={<InvestigationDetailPage />} />
            <Route
              path="incidents/new"
              element={
                <RequireRole roles={['admin', 'engineer']}>
                  <CreateIncidentPage />
                </RequireRole>
              }
            />
            <Route path="incidents/:incidentId" element={<IncidentDetailPage />} />
            <Route path="knowledge" element={<KnowledgeBasePage />} />
            <Route path="reports" element={<PlaceholderPage title="Reports" />} />
            <Route
              path="admin/users"
              element={
                <RequireRole roles={['admin']}>
                  <AdminUsersPage />
                </RequireRole>
              }
            />
            <Route path="settings" element={<PlaceholderPage title="Settings" />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  )
}
