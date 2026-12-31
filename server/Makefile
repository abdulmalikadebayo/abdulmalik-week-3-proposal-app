export PIPENV_VERBOSITY=-1

.PHONY: setup
setup:
	make migrate
	make superuser
	make run

.PHONY: db
db:
	docker compose up -d --wait

.PHONY: run
run:
	pipenv run python src/manage.py runserver 0.0.0.0:8001

.PHONY: shell
shell:
	pipenv run python src/manage.py shell

# Local development only. Never run this against the live database.
.PHONY: superuser
superuser:
	DJANGO_SUPERUSER_PASSWORD=admin pipenv run python src/manage.py createsuperuser --no-input \
		--username admin@admin.com \
		--email admin@admin.com

.PHONY: demo
demo:
	pipenv run python src/manage.py seed_demo

.PHONY: migrate
migrate:
	pipenv run python src/manage.py makemigrations
	pipenv run python src/manage.py migrate

.PHONY: test
test:
	cd src && pipenv run python -W error::DeprecationWarning manage.py test

.PHONY: collectstatic
collectstatic:
	pipenv run python src/manage.py collectstatic --no-input

.PHONY: tidy
tidy:
	pipenv run autoflake --in-place --remove-all-unused-imports -r --exclude migrations ./src
	pipenv run isort --atomic ./src/
	pipenv run black ./src/ --exclude=migrations

.PHONY: clean
clean:
	rm -rf ./src/db.sqlite3
	rm -rf ./src/__pycache__
	rm -rf ./src/koya_proposals/__pycache__

.PHONY: run/gunicorn
run/gunicorn:
	PYTHONPATH=src pipenv run gunicorn koya_proposals.wsgi:application --bind 0.0.0.0:8000

.PHONY: docker/build
docker/build:
	docker build -f ./Dockerfile -t koya-proposals:latest .
