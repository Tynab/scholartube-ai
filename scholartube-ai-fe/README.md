# scholartube-ai-fe

Next.js (App Router) + TypeScript frontend for ScholarTube Edu: course catalog, YouTube lesson player, progress tracking and the AI study panel.

## Requirements

- Node.js 20.9 or newer
- The backend in [`../scholartube-ai-be`](../scholartube-ai-be) running (default `http://localhost:8000/api`)

## Run

```bash
npm install
cp .env.example .env.local
npm run dev
```

Open http://localhost:3000.

## Configuration

| Variable | Default | Description |
| --- | --- | --- |
| `NEXT_PUBLIC_API_BASE_URL` | `http://localhost:8000/api` | Backend API base URL. It is embedded at build time. |

The backend must allow the frontend origin in `BACKEND_CORS_ORIGINS`.

## Scripts

| Command | What it does |
| --- | --- |
| `npm run dev` | Development server |
| `npm run build` | Production build |
| `npm start` | Serve the production build |
| `npm run lint` | ESLint (Next.js core web vitals + TypeScript rules) |
| `npm run typecheck` | TypeScript check without emitting files |

## Structure

```text
src/
  app/            layout, page and global styles
  components/     LessonPlayer (react-player, client only)
  lib/api.ts      typed API client and error handling
  types/api.ts    API response and payload types
```

The session token is kept in `localStorage` under `scholartube_edu_token`. An expired token signs the user out automatically.
