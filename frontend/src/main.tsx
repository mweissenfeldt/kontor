import "./index.css";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import { Layout } from "./components/Layout";
import { ContractFormPage } from "./pages/ContractFormPage";
import { ContractsPage } from "./pages/ContractsPage";
import { BankPage } from "./pages/BankPage";
import { ConsumptionPage } from "./pages/ConsumptionPage";
import { CostsPage } from "./pages/CostsPage";
import { DeadlinesPage } from "./pages/DeadlinesPage";
import { EnrollPage } from "./pages/EnrollPage";
import { HelpPage } from "./pages/HelpPage";
import { IntakePage } from "./pages/IntakePage";
import { LoginPage } from "./pages/LoginPage";
import { OverviewPage } from "./pages/OverviewPage";
import { MasterDataPage } from "./pages/MasterDataPage";
import { TwoFactorPage } from "./pages/TwoFactorPage";
import { TaxPage } from "./pages/TaxPage";
import { WallosPage } from "./pages/WallosPage";
import { useSession } from "./session";

function App() {
  const { data: session, isPending, error } = useSession();

  if (isPending) return null;
  if (error) return <p className="p-6">Kontor ist gerade nicht erreichbar.</p>;
  if (!session) return <LoginPage />;
  if (session.state === "pending_2fa") return <TwoFactorPage session={session} />;
  if (session.state === "enroll_2fa") return <EnrollPage session={session} />;

  return (
    <Layout session={session}>
      <Routes>
        <Route path="/" element={<OverviewPage session={session} />} />
        <Route
          path="/vertraege"
          element={<ContractsPage canCreate={session.user.role !== "restricted"} />}
        />
        <Route path="/vertraege/neu" element={<ContractFormPage session={session} />} />
        <Route path="/vertraege/aus-dokument" element={<IntakePage session={session} />} />
        <Route path="/vertraege/:id" element={<ContractFormPage session={session} />} />
        <Route path="/termine" element={<DeadlinesPage />} />
        <Route path="/kosten" element={<CostsPage />} />
        <Route path="/verbrauch" element={<ConsumptionPage session={session} />} />
        <Route path="/stammdaten" element={<MasterDataPage session={session} />} />
        <Route path="/steuern" element={<TaxPage />} />
        <Route path="/kontoabgleich" element={<BankPage session={session} />} />
        <Route path="/wallos" element={<WallosPage />} />
        <Route path="/hilfe" element={<HelpPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Layout>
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
