#!/bin/bash

# --- CREDENTIALS CONFIGURATION ---
USER="suite-admin@digital-loop.com"
PASS="Dloop.123!"

echo "----------------------------------------------------"
echo "🚀 Starting Newman Execution: AZ Saas"
echo "----------------------------------------------------"

# Newman Execution with all original options
# "$@" is VITAL: it allows the Pipeline to inject the baseUrl and report path
newman run "newman/AZ Saas Features.postman_collection.json" \
  -e "newman/AZ Saas - Dev.postman_environment.json" \
  --env-var "username=$USER" \
  --env-var "password=$PASS" \
  -r cli,htmlextra \
  --reporter-htmlextra-title "AZ Saas Test Report - $(date +'%d/%m/%Y')" \
  "$@"

echo "----------------------------------------------------"
echo "✅ Tests finished."
echo "----------------------------------------------------"