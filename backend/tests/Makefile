.PHONY: test test-quick test-unit test-integration test-api test-coverage clean help

# Default target
help:
	@echo "Available targets:"
	@echo "  test          - Run all tests"
	@echo "  test-quick    - Run quick tests (skip slow ones)"
	@echo "  test-unit     - Run unit tests only"
	@echo "  test-integration - Run integration tests only"
	@echo "  test-api      - Run API tests only"
	@echo "  test-coverage - Run tests with coverage report"
	@echo "  clean         - Clean test artifacts"

# Run all tests
test:
	python -m pytest -v tests/

# Run quick tests (skip slow ones)
test-quick:
	python -m pytest -v -m "not slow" tests/

# Run unit tests only
test-unit:
	python -m pytest -v -m "unit" tests/

# Run integration tests only
test-integration:
	python -m pytest -v -m "integration" tests/

# Run API tests only
test-api:
	python -m pytest -v -m "api" tests/

# Run tests with coverage
test-coverage:
	python -m pytest --cov=src --cov-report=html --cov-report=term-missing tests/

# Clean test artifacts
clean:
	rm -rf .pytest_cache/
	rm -rf htmlcov/
	rm -rf .coverage
	find . -type d -name __pycache__ -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete
