import { useQuery } from "@tanstack/react-query";

import { api } from "./api";
import type { Contract, ContractType, HouseholdObject, Person, Provider } from "./types";

export const useContracts = () =>
  useQuery({ queryKey: ["contracts"], queryFn: () => api<Contract[]>("/contracts") });

export const useContract = (id: string | undefined) =>
  useQuery({
    queryKey: ["contracts", id],
    queryFn: () => api<Contract>(`/contracts/${id}`),
    enabled: !!id,
  });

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
