# Koya Proposals Backend

## Setup

Needs Python 3.15, pipenv (`brew install pipenv`) and Docker.

```bash
cp .env.template .env   # then set SECRET_KEY
pipenv install --dev
make db                 # start PostgreSQL
make setup              # migrate, create a local admin, run
```

## Everyday commands

- `make demo`: the sales and manager accounts, which sign in to the app
- `make run`: API on http://localhost:8001
- `make test`: all tests
- `make tidy`: format the code
