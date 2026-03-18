.PHONY: help up down logs test health rebuild clean
.DEFAULT_GOAL := help

help: ## Show this help menu
	@echo "Obsidian RAG - Quick Commands\n"
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "make %-20s %s\n", $$1, $$2}'

up: ## Start all services (docker compose up -d)
	docker compose up -d

down: ## Stop all services (docker compose down)
	docker compose down

rebuild: ## Rebuild rag container (docker compose up -d --build rag)
	docker compose up -d --build rag

logs: ## Follow rag logs (docker logs -f rag)
	docker logs -f rag

health: ## Check health endpoint (curl /health)
	curl -s http://127.0.0.1:8787/health | jq .

diag: ## Check diagnostics (curl /diag)
	curl -s http://127.0.0.1:8787/diag | jq .

test: ## Run test suite (pytest rag/test_app.py -v)
	pytest rag/test_app.py -v

test-cov: ## Run tests with coverage report
	pytest rag/test_app.py --cov=rag/app --cov-report=html && open htmlcov/index.html

clean: ## Remove containers, volumes, and cache
	docker compose down -v
	find . -type d -name __pycache__ -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete

ask: ## Example: ask the RAG (usage: make ask QUESTION="Your question?")
	@curl -s -X POST http://127.0.0.1:8787/ask \
		-H 'Content-Type: application/json' \
		-d "{\"question\":\"$(QUESTION)\",\"top_k\":3}" | jq .

ps: ## Show container status (docker compose ps)
	docker compose ps

shell: ## Open shell in rag container (docker exec -it rag /bin/bash)
	docker exec -it rag /bin/bash
