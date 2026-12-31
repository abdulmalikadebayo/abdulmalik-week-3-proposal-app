FROM python:3.15-slim

ENV PYTHONUNBUFFERED=1

RUN mkdir /app
WORKDIR /app

# Add Pipfiles to image and install them
COPY . /app

# Install Pipenv and run
RUN pip install pipenv --no-cache-dir
RUN pipenv install --system --deploy --ignore-pipfile

# Collect the admin site's files. This key is only used for this step.
RUN SECRET_KEY=build-only python src/manage.py collectstatic --no-input

# Add Django entrypoint script to docker
COPY ./scripts/entrypoint.sh /entrypoint.sh
RUN chmod u+x /entrypoint.sh

ENTRYPOINT ["/entrypoint.sh"]
