# Job Tracker Frontend

Next.js App Router + TypeScript dashboard for Job Tracker API.

## Run
```bash
cp .env.example .env.local
npm install
npm run dev
```
Open http://localhost:3000

Env: `NEXT_PUBLIC_API_URL` (default https://job-tracker-api-n9h5.onrender.com)

Features: login/register (JWT in localStorage), stats, pipeline,
companies/jobs CRUD, search/filter, mark applied, status update.
