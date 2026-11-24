#!/bin/bash
set -e
sudo service postgresql start || true
sleep 2
if ! sudo -u postgres psql -tAc "SELECT 1 FROM pg_roles WHERE rolname='ws'" | grep -q 1; then
  sudo -u postgres psql -c "CREATE USER ws WITH PASSWORD 'ws';"
fi
if ! sudo -u postgres psql -tAc "SELECT 1 FROM pg_database WHERE datname='weather'" | grep -q 1; then
  sudo -u postgres psql -c "CREATE DATABASE weather OWNER ws;"
fi
sudo -u postgres psql -c "ALTER USER ws WITH PASSWORD 'ws';"
sudo -u postgres psql -tAc "SELECT version();"