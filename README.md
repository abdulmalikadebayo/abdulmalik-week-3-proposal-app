# Koya Proposals

Turns discovery call notes into a client-ready proposal. Claude drafts it, a salesperson
edits it, a manager approves it, and the client receives exactly the approved version.

The project brief is in [PRD.md](PRD.md), with its reference templates in `assets/`.

## How it works

1. A salesperson fills in the form and can add supporting material (PDF, TXT, MD or notes).
2. Claude writes five sections. The timeline and pricing are copied from the form.
3. The salesperson edits or regenerates single sections. Missing details, conflicts and
   figures that are not in the form or materials block submission.
4. A manager gets an email, signs in, and approves or returns the proposal with comments.
5. The salesperson sends it. The client gets a private link and a PDF.
6. Every step and failure is kept in the proposal's history. The list exports to CSV.

## Run it locally

Needs Python 3.15, pipenv, Node 26 and Docker.

```bash
cd server
cp .env.template .env    # set SECRET_KEY, ANTHROPIC_API_KEY and the DEMO_* passwords
pipenv sync --dev
make db migrate demo     # database, fake email inbox, tables and two demo accounts
make run                 # API on http://localhost:8001
```

```bash
cd frontend
npm ci
npm run dev              # app on http://localhost:5173
```

Emails go to a fake inbox at http://localhost:8025 until `RESEND_API_KEY` is set.

## Test it

```bash
cd server && make test
cd frontend && npm test && npm run build
```

Tests never call Claude or send real email.

## Deploy it

The API runs on AWS ECS, the frontend on Vercel and the database on Supabase. Browsers only
talk to Vercel, which forwards `/api/` to ECS.

1. **Database:** create a Supabase project and turn off its Data API, because it can expose
   the tables publicly.
2. **API:** pushing to `main` builds the image and pushes it to Amazon ECR as
   `koya-proposals-main`. The GitHub repository needs the secrets `AWS_ACCESS_KEY` and
   `AWS_SECRET_KEY`. Run the image on ECS on port 80, with the health check on
   `/api/health/` and the settings below.
3. **Frontend:** put the ECS address in [frontend/vercel.json](frontend/vercel.json), then
   import the repository in Vercel with `frontend` as the root directory.

| Setting | Value |
| --- | --- |
| `SECRET_KEY` | A long random value |
| `ALLOWED_HOSTS` | The ECS host name |
| `CSRF_TRUSTED_ORIGINS` | The ECS `https://` address, for the admin site |
| `PUBLIC_URL` | The Vercel `https://` address, used in emailed links |
| `DB_*`, `DB_SSLMODE=require` | The Supabase database, using its session pooler |
| `ANTHROPIC_API_KEY` | The Claude key |
| `RESEND_API_KEY` | The Resend key |
| `DEFAULT_FROM_EMAIL` | The sender, on a domain verified in Resend |

Database changes run when the container starts. To create the demo accounts, run the image
once with `RUN_TASK=seed_demo` and the `DEMO_*` settings.
