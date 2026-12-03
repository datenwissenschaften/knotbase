import { QueryClient } from '@tanstack/react-query';

/** One shared client for the whole app. Server state here (assistants, sources, messages,
 * appearance) is small and per-user, so short-ish stale times are fine — we favor
 * `invalidateQueries` after mutations over aggressive background refetching. */
export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 15_000,
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});
