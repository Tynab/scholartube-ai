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
| `NEXT_PUBLIC_DEMO_MODE` | off | `true` shows and prefills the demo accounts on the login screen. Keep it off in production. |

The backend must allow the frontend origin in `BACKEND_CORS_ORIGINS`.

## Scripts

| Command | What it does |
| --- | --- |
| `npm run dev` | Development server |
| `npm run build` | Production build |
| `npm start` | Serve the production build |
| `npm run lint` | ESLint (Next.js core web vitals + TypeScript rules) |
| `npm run typecheck` | TypeScript check without emitting files |
| `npm test` | Unit tests (Vitest) for the API client and helpers |

## Structure

```text
src/
  app/page.tsx          state, data loading and actions for the single-page app
  components/           AuthScreen, CatalogPanel, LearningPanel, AiPanel, LessonPlayer, ui
  hooks/                useDebouncedValue
  lib/api.ts            typed API client and error handling
  lib/course.ts         lesson selection helpers
  lib/artifacts.ts      study material rendering helpers
  lib/session.ts        token storage and the ?course=&lesson= address bar state
  types/api.ts          API response and payload types
```

The open course and lesson are kept in the address bar (`?course=…&lesson=…`), so a lesson can be linked or reloaded. Locked lessons (not enrolled, not a preview) show a lock and no video.

The session token is kept in `localStorage` under `scholartube_edu_token`. Logout revokes it on the server, and an expired or revoked token signs the user out.
