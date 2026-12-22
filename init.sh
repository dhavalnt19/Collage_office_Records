#!/bin/bash
set -e
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname college --set=pw="$DB_PASSWORD" <<'SQL'
CREATE ROLE registrar LOGIN PASSWORD :'pw';
ALTER DATABASE college OWNER TO registrar;
GRANT ALL ON SCHEMA public TO registrar;
SQL
