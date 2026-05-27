# AgentStack -- developer convenience targets.
#
# Recipe lines MUST be tab-indented (real Makefile syntax). If you edit this
# file in an editor that converts tabs to spaces, make will fail with
# "missing separator".

.DEFAULT_GOAL := help
.PHONY: help install test lint fmt docker-up docker-pull-models docker-down clean

help: ## Show this help.
	@echo "AgentStack make targets:"
	@echo ""
	@echo "  install              Editable install with all extras."
	@echo "  test                 Run the test suite (pytest -q)."
	@echo "  lint                 Static checks (ruff + black --check)."
	@echo "  fmt                  Auto-fix lint and format (ruff --fix + black)."
	@echo "  docker-up            docker compose up -d."
	@echo "  docker-pull-models   Pull the default Ollama models into the container."
	@echo "  docker-down          docker compose down."
	@echo "  clean                Remove caches and build artefacts."
	@echo "  help                 Show this message."

install: ## Editable install with all extras.
	pip install -e .[all]

test: ## Run the test suite.
	pytest -q

lint: ## Static checks (ruff + black --check).
	ruff check .
	black --check .

fmt: ## Auto-fix lint and apply formatting.
	ruff check --fix .
	black .

docker-up: ## Bring up the docker compose stack in the background.
	docker compose up -d

docker-pull-models: ## Pull the default Ollama models into the running stack.
	docker compose exec ollama ollama pull llama3.1
	docker compose exec ollama ollama pull qwen2.5-coder:14b

docker-down: ## Stop and remove the docker compose stack.
	docker compose down

clean: ## Remove caches and build artefacts.
	rm -rf build/ dist/
	find . -type d -name '__pycache__' -prune -exec rm -rf {} +
	find . -type d -name '*.egg-info' -prune -exec rm -rf {} +
	find . -type d -name '.pytest_cache' -prune -exec rm -rf {} +
