import "./index.css";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import { EnrollPage } from "./pages/EnrollPage";
import { LoginPage } from "./pages/LoginPage";
import { OverviewPage } from "./pages/OverviewPage";
import { TwoFactorPage } from "./pages/TwoFactorPage";
import { useSession } from "./session";

function App() {
  const { data: session, isPending, error } = useSession();

  if (isPending) return null;
  if (error) return <p className="p-6">Kontor ist gerade nicht erreichbar.</p>;
  if (!session) return <LoginPage />;
  if (session.state === "pending_2fa") return <TwoFactorPage session={session} />;
  if (session.state === "enroll_2fa") return <EnrollPage session={session} />;

  return (
    <Routes>
      <Route path="/" element={<OverviewPage session={session} />} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={new QueryClient()}>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
);
