.PHONY: help install dev up down logs test migrate

help:
	@echo "Available commands:"
	@echo "  make install       - Install dependencies"
	@echo "  make dev           - Start development environment"
	@echo "  make up            - Start production environment"
	@echo "  make down          - Stop all containers"
	@echo "  make logs          - View logs"
	@echo "  make test          - Run tests"
	@echo "  make migrate       - Run database migrations"
	@echo "  make backup        - Backup database"

install:
	cd backend && pip install -r requirements.txt
	cd telegram-bot && pip install -r requirements.txt
	cd admin-panel && npm install
	cd desktop-app && npm install

dev:
	docker-compose -f docker-compose.dev.yml up -d

up:
	docker-compose up -d

down:
	docker-compose down

logs:
	docker-compose logs -f

test:
	cd backend && pytest tests/

migrate:
	cd backend && alembic upgrade head

backup:
	./scripts/backup.sh

shell-backend:
	docker-compose exec backend bash

shell-db:
	docker-compose exec postgres psql -U ${DB_USER} -d ${DB_NAME}