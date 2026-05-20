import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      refetchOnWindowFocus: false,
      retry: 1,
    },
  },
});

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <main className="min-h-screen flex items-center justify-center bg-gradient-to-b from-neutral-950 via-neutral-900 to-neutral-950">
        <h1 className="text-5xl font-bold tracking-tight bg-gradient-to-r from-sky-300 to-violet-400 bg-clip-text text-transparent">
          AAC
        </h1>
      </main>
    </QueryClientProvider>
  );
}
