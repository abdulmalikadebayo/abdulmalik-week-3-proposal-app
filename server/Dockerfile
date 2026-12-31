# Build from the repository root: docker build -f server/Dockerfile -t koya-proposals .

FROM node:26-slim AS frontend
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-fund --no-audit
COPY frontend/ ./
RUN npm run build

FROM python:3.15-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/app/src
WORKDIR /app

COPY server/Pipfile server/Pipfile.lock ./
RUN pip install --no-cache-dir pipenv \
    && pipenv install --system --deploy \
    && pip uninstall -y pipenv virtualenv

COPY server/src ./src
COPY server/scripts/entrypoint.sh /entrypoint.sh
COPY --from=frontend /frontend/dist ./frontend
ENV FRONTEND_DIST=/app/frontend

# The key here is only for this build step and is never used to run the app.
RUN SECRET_KEY=build-only python src/manage.py collectstatic --no-input \
    && chmod 755 /entrypoint.sh \
    && chmod -R a+rX /app \
    && useradd --system --no-create-home app
USER app

EXPOSE 8000
ENTRYPOINT ["/entrypoint.sh"]
