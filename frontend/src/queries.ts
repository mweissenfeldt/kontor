import { useQuery } from "@tanstack/react-query";

import { api } from "./api";
import type {
  AreaItem,
  CheckRule,
  OptimizationOverview,
  PaymentForecast,
  MeterItem,
  ActivityItem,
  Contract,
  ContractType,
  DeadlineItem,
  Decision,
  DocumentItem,
  IntegrationStatus,
  HistoryItem,
  HouseholdObject,
  Person,
  Provider,
  SavedView,
} from "./types";

export const useContracts = () =>
  useQuery({ queryKey: ["contracts"], queryFn: () => api<Contract[]>("/contracts") });

export const useContract = (id: string | undefined) =>
  useQuery({
    queryKey: ["contracts", id],
    queryFn: () => api<Contract>(`/contracts/${id}`),
    enabled: !!id,
  });

export const useAreas = () =>
  useQuery({ queryKey: ["areas"], queryFn: () => api<AreaItem[]>("/areas"), staleTime: 5 * 60_000 });

/** Area key → display name from the master data; unknown keys show as they are. */
export function useAreaLabel() {
  const { data } = useAreas();
  const names = new Map((data ?? []).map((a) => [a.key, a.name]));
  return (key: string | null | undefined) => (key ? (names.get(key) ?? key) : "Ohne Bereich");
}

export const useCheckRules = () =>
  useQuery({ queryKey: ["check-rules"], queryFn: () => api<CheckRule[]>("/check-rules") });

export const useOptimizations = () =>
  useQuery({ queryKey: ["optimizations"], queryFn: () => api<OptimizationOverview>("/optimizations") });

export const usePayments = () =>
  useQuery({ queryKey: ["payments"], queryFn: () => api<PaymentForecast>("/payments") });

export const useMeters = () =>
  useQuery({ queryKey: ["meters"], queryFn: () => api<MeterItem[]>("/meters") });

export const useContractTypes = () =>
  useQuery({
    queryKey: ["contract-types"],
    queryFn: () => api<ContractType[]>("/contract-types"),
    staleTime: 5 * 60_000,
  });

export const usePersons = () =>
  useQuery({ queryKey: ["persons"], queryFn: () => api<Person[]>("/persons") });

export const useProviders = () =>
  useQuery({ queryKey: ["providers"], queryFn: () => api<Provider[]>("/providers") });

export const useObjects = () =>
  useQuery({ queryKey: ["objects"], queryFn: () => api<HouseholdObject[]>("/objects") });

export const useDeadlines = (status: "open" | "done" = "open") =>
  useQuery({
    queryKey: ["deadlines", status],
    queryFn: () => api<DeadlineItem[]>(`/deadlines?deadline_status=${status}`),
  });

export const useHistory = (contractId: string) =>
  useQuery({
    queryKey: ["history", contractId],
    queryFn: () => api<HistoryItem[]>(`/contracts/${contractId}/history`),
  });

export const useDecisions = (contractId: string) =>
  useQuery({
    queryKey: ["decisions", contractId],
    queryFn: () => api<Decision[]>(`/contracts/${contractId}/decisions`),
  });

export const useActivity = () =>
  useQuery({
    queryKey: ["activity"],
    queryFn: () => api<{ since: string; items: ActivityItem[] }>("/activity"),
  });

export const useViews = () =>
  useQuery({ queryKey: ["views"], queryFn: () => api<SavedView[]>("/views") });

export const useDocuments = (contractId: string) =>
  useQuery({
    queryKey: ["documents", contractId],
    queryFn: () => api<DocumentItem[]>(`/contracts/${contractId}/documents`),
    // While Paperless is still consuming an upload, look again every few seconds.
    refetchInterval: (query) => (query.state.data?.some((d) => d.pending) ? 5000 : false),
  });

export const useIntegrationStatus = () =>
  useQuery({
    queryKey: ["integration-status"],
    queryFn: () => api<IntegrationStatus>("/integrations/status"),
    staleTime: 60_000,
  });
