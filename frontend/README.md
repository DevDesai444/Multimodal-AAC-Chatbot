# frontend

React frontend for the multimodal AAC chatbot. Talks to the FastAPI
backend in `../backend/`.

## Stack

- **Vite + React + TypeScript (strict)**
- **Tailwind v3** + **shadcn/ui** (neutral base color, dark mode default)
- **TanStack Query** for server state
- **Zustand** for local UI state (only if it grows beyond useState)
- **axios** for HTTP, **openapi-typescript** for typed API contract,
  generated from the backend's `/openapi.json`
- **lucide-react** for icons, **clsx** + **tailwind-merge** via the
  shared `cn` helper

## Setup

```bash
cp .env.example .env             # VITE_API_BASE=http://localhost:8000
npm install
```

## Develop

```bash
npm run dev                      # vite dev server on :5173
```

## Regenerate API types

The backend must be running on the URL in `VITE_API_BASE` (or the
hard-coded `http://localhost:8000` fallback) when you run this:

```bash
npm run gen-api                  # → src/lib/types.ts
```

Re-run any time the FastAPI surface changes; commit the regenerated
`types.ts`.

## Build

```bash
npm run build                    # type-check, then vite build → dist/
npm run preview                  # serve the production build locally
```

## Layout

```
src/
  App.tsx                    # QueryClient + folder picker / chat switch
  main.tsx                   # createRoot + globals.css
  lib/
    api.ts                   # typed axios wrappers (listFolders, bindFolder, …)
    types.ts                 # generated from /openapi.json — do not edit
    utils.ts                 # cn() helper
  hooks/
    useFolders.ts            # useQuery(listFolders) + useMutation(bindFolder)
    use-toast.ts             # shadcn toast hook
  components/
    FolderPicker.tsx         # centered card; bind a folder, see recently bound
    ui/                      # shadcn-generated primitives
  styles/
    globals.css              # Tailwind directives + shadcn CSS variables
```
