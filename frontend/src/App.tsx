import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { AuthProvider, useAuth } from "./auth";
import Background from "./components/Background";
import Logo from "./components/Logo";
import AuthPage from "./pages/AuthPage";
import CombinePage from "./data/CombinePage";
import DashboardPage from "./data/DashboardPage";
import DatasetPage from "./data/DatasetPage";
import ProjectPage from "./data/ProjectPage";
import ProjectsPage from "./data/ProjectsPage";
import Landing from "./pages/Landing";
import VerifyPage from "./pages/VerifyPage";
import Home from "./pages/Home";
import Shell from "./Shell";

function Splash() {
  const { t } = useTranslation();
  return (
    <div className="splash" role="status">
      <Background />
      <Logo size={56} />
      <p>{t("auth.loading")}</p>
    </div>
  );
}

/** Réserve une page aux utilisateurs connectés ; sinon renvoie vers la connexion. */
function RequireAuth({ children }: { children: ReactNode }) {
  const { user, loading, signedOut } = useAuth();
  const location = useLocation();
  if (loading) return <Splash />;
  if (!user && signedOut) return <Navigate to="/" replace />;
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  return <>{children}</>;
}

/** Pages de connexion / inscription : inutiles quand on est déjà connecté. */
function GuestOnly({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  if (loading) return <Splash />;
  if (user) return <Navigate to="/app" replace />;
  return <>{children}</>;
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route
            path="/login"
            element={
              <GuestOnly>
                <AuthPage mode="login" />
              </GuestOnly>
            }
          />
          <Route
            path="/register"
            element={
              <GuestOnly>
                <AuthPage mode="register" />
              </GuestOnly>
            }
          />
          <Route
            path="/verify"
            element={
              <GuestOnly>
                <VerifyPage />
              </GuestOnly>
            }
          />
          <Route
            path="/"
            element={
              <GuestOnly>
                <Landing />
              </GuestOnly>
            }
          />
          <Route
            path="/app"
            element={
              <RequireAuth>
                <Shell />
              </RequireAuth>
            }
          >
            <Route index element={<Home />} />
            <Route path="projects" element={<ProjectsPage />} />
            <Route path="projects/:id" element={<ProjectPage />} />
            <Route path="dashboards/:id" element={<DashboardPage />} />
            <Route path="projects/:id/combine" element={<CombinePage />} />
            <Route path="datasets/:id" element={<DatasetPage />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  );
}
