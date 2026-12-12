.PHONY: run run-backend run-frontend dev deploy mcp test-agentjs test-platform

run: run-backend

run-backend:
	@cd backend && DEVELOPMENT_MODE=True python manage.py runserver 0.0.0.0:8000

run-frontend:
	@cd frontend && npm run dev

dev:
	@$(MAKE) -j2 run-backend run-frontend

deploy:
	@docker compose --env-file .env.production up --build -d

mcp:
	@node mcp/server.mjs

test-agentjs:
	@cd agentjs && npm test

test-platform:
	@cd backend && SQLITE_PATH=db.test.sqlite3 python manage.py test research_platform
