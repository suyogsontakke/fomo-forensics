import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter } from "react-router-dom";
import { ApiError } from "./api/client";
import { AuthProvider } from "./lib/auth";
import { App } from "./App";
import "./index.css";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 5_000,
      refetchOnWindowFocus: false,
      // Never retry client errors except 429 (rate limited) and offline, which back off.
      retry: (count, err) => err instanceof ApiError && (err.status === 429 || err.status === 0 || err.status >= 500) && count < 3,
      retryDelay: (count, err) => (err instanceof ApiError && err.retryAfter ? err.retryAfter * 1000 : Math.min(1000 * 2 ** count, 8000)),
    },
    mutations: { retry: false },
  },
});

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <AuthProvider>
          <App />
        </AuthProvider>
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
);
