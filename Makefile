.PHONY: help test test-app test-agent test-e2e up down restart status health clean

help:
	@echo "Dimitri — Self-Healing Server Operations"
	@echo "=========================================="
	@echo "make test          : Run complete unit & integration test suite"
	@echo "make test-e2e      : Run Phase 13 email & incident test harness"
	@echo "make up            : Start full Docker Compose stack in background"
	@echo "make down          : Stop all Dimitri containers"
	@echo "make restart       : Restart Dimitri stack"
	@echo "make status        : Run Dimitri system status reporter"
	@echo "make health        : Run automated health inspection probes"
	@echo "make clean         : Clean temporary artifacts, pycache, and logs"

test:
	.venv/bin/python3 -m unittest discover -s tests -p "test_*.py" -v
	.venv/bin/python3 -m unittest discover -s app/tests -p "test_*.py" -v
	.venv/bin/python3 -m unittest discover -s agent/tests -p "test_*.py" -v

test-e2e:
	.venv/bin/python3 agent/tests/run_live_phase13_email_validation.py

up:
	docker compose up -d --build

down:
	docker compose down

restart:
	docker compose restart

status:
	./scripts/status.py

health:
	./scripts/rpi_health_check.sh

clean:
	find . -type d -name "__pycache__" -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete
	rm -rf .pytest_cache
