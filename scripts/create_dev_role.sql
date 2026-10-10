-- Local development role. Superuser so Alembic can CREATE EXTENSION vector.
-- Do not reuse this role or password in production.
DO $$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'ufir') THEN
    CREATE ROLE ufir LOGIN PASSWORD 'ufir' SUPERUSER;
  ELSE
    ALTER ROLE ufir WITH LOGIN PASSWORD 'ufir' SUPERUSER;
  END IF;
END
$$;
