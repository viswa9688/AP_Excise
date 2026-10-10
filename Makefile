# Local Homebrew PostgreSQL 17. Override PG_BIN if it lives somewhere else.
PG_BIN ?= $(shell if [ -d /opt/homebrew/opt/postgresql@17/bin ]; then echo /opt/homebrew/opt/postgresql@17/bin; elif [ -d /usr/local/opt/postgresql@17/bin ]; then echo /usr/local/opt/postgresql@17/bin; fi)
PYTHON ?= python3.11

.PHONY: db-create api-setup web-setup

db-create:
	@test -n "$(PG_BIN)" || (echo "PostgreSQL 17 not found. Install with: brew install postgresql@17 pgvector" && exit 1)
	"$(PG_BIN)/psql" -d postgres -v ON_ERROR_STOP=1 -f scripts/create_dev_role.sql
	"$(PG_BIN)/psql" -d postgres -tc "SELECT 1 FROM pg_database WHERE datname = 'ufir'" | grep -q 1 || "$(PG_BIN)/createdb" -O ufir ufir
	"$(PG_BIN)/psql" -d postgres -tc "SELECT 1 FROM pg_database WHERE datname = 'ufir_test'" | grep -q 1 || "$(PG_BIN)/createdb" -O ufir ufir_test
	@echo "Databases ufir and ufir_test are ready."

api-setup:
	cd api && $(PYTHON) -m venv .venv && .venv/bin/pip install -U pip && .venv/bin/pip install -e ".[dev]"

web-setup:
	cd web && npm install && cp -n .env.example .env.local
