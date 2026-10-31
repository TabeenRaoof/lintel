# Lintel front end

The React app for Lintel, the housing-application portal (demo). It talks to the FastAPI backend
in `src/lintel/app/` through its JSON API under `/api`.

Built with Vite, React, TypeScript and React Router. No UI component library, no web fonts and
nothing loaded from a CDN: every file is served by our own server.

## Commands

Run these from this `frontend/` folder.

```bash
npm install        # first time only
npm run dev        # dev server at http://localhost:5173 (forwards /api to the backend on :8000)
npm run build      # type-check, then build into dist/
npm run typecheck  # type-check only
npm run preview    # serve the built dist/ locally
```

For `npm run dev`, start the backend first, from the repo root:

```bash
uv run uvicorn lintel.app.main:create_app --factory --reload --port 8000
```

### Production / demo

`npm run build` writes `frontend/dist/`. When that folder exists, the FastAPI app serves it
itself (see `src/lintel/app/main.py`), with every non-API path falling back to `index.html`, so
the whole portal runs at http://localhost:8000 with no separate front-end server.

## Pages

| Path | Who | What |
| --- | --- | --- |
| `/` | Everyone | What Lintel is; start an application or sign in. |
| `/start` | Applicant | Choose an agency, enter a contact name and the household. |
| `/apply/:token` | Applicant | Private-link dashboard: upload each adult's Notices of Assessment. |
| `/caseworker/login` | Caseworker | Sign in. |
| `/caseworker` | Caseworker | The agency's queue, oldest application date first. |
| `/caseworker/applications/:id` | Caseworker | Review documents and checks, accept or reject with a note, change the application date, audit log. |

## Code layout

```
src/
  main.tsx          entry point
  App.tsx           the routes
  api.ts            typed API client (fetch, errors from `detail`, 401 -> sign-in page)
  types.ts          the JSON shapes the backend sends and receives
  format.ts         dates, years and labels in plain words
  styles.css        all styles, with colours and spacing in CSS variables
  components/       shared pieces (layout, alerts, spinner, copy link)
    applicant/      SlotCard: one document slot with its upload control
    caseworker/     document card, check details, override and date forms, audit table
  pages/            one file per page
```

## Things to know

- **The applicant never sees caseworker details.** The applicant API only returns plain-language
  messages; the UI shows those and the detected tax year, nothing else.
- **The client never sends an application date.** The server sets it (decision 29); only a
  caseworker can change it, with a note.
- **Timestamps** from the server are UTC. With SQLite they arrive without a timezone suffix, so
  `format.ts` treats a timestamp without one as UTC before showing it in local time.
- **Only synthetic documents** (the SPECIMEN-stamped files under `data/dev/files/`) should ever
  be uploaded to a dev or demo instance.
