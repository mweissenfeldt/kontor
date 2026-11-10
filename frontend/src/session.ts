import { useQuery, useQueryClient } from "@tanstack/react-query";

import { api, ApiError, type Session } from "./api";

export const SESSION_KEY = ["session"];

export function useSession() {
  return useQuery<Session | null>({
    queryKey: SESSION_KEY,
    queryFn: async () => {
      try {
        return await api<Session>("/auth/me");
      } catch (err) {
        if (err instanceof ApiError && err.status === 401) return null;
        throw err;
      }
    },
    staleTime: 60_000,
    retry: false,
  });
}

export function useSetSession() {
  const client = useQueryClient();
  return (session: Session | null) => client.setQueryData(SESSION_KEY, session);
}
