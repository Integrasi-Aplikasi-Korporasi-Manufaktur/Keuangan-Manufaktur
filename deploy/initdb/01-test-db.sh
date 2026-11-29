#!/bin/sh
set -eu

# Database terpisah untuk pytest; dibuat sekali saat volume PostgreSQL pertama kali diinisialisasi.
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  -c "CREATE DATABASE \"${POSTGRES_DB}_test\" OWNER \"${POSTGRES_USER}\""
