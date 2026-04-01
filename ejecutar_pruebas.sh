#!/bin/bash

# --- XRAY API CREDENTIALS ---
XRAY_CLIENT_ID="F68E198A238541F49E90255EA7A86D53"
XRAY_CLIENT_SECRET="aa2fec2daac591e3dde06f07b47aa9e62982200090d5f516106e74bb84fae509"

# --- JIRA CONFIGURATION ---
PROJECT_KEY="AZCONT"
TEST_PLAN_KEY="AZCONT-591"

# --- POSTMAN CREDENTIALS ---
AZ_CONT_USER="suite-admin@digital-loop.com"
AZ_CONT_PASS="Dloop.123!"
AZ_SAAS_USER="m.patino@digital-loop.com"
AZ_SAAS_PASS="Nuevamulgatol.8"

# --- DIRECTORY & TIMESTAMP ---
BASE_DIR="./newman"
REPORTS_DIR="./reports"
mkdir -p "$REPORTS_DIR"
TIMESTAMP=$(date +'%Y%m%d_%H%M%S')

echo "----------------------------------------------------"
echo "🚀 NEWMAN EXECUTION: STARTING..."
echo "----------------------------------------------------"

# === BLOCK 1: ENVIRONMENT SAAS DEV ===
echo "🌐 TARGET: AZ Saas - Dev"

echo "  ▶ 1.1 Running: SaaS Features..."
newman run "$BASE_DIR/AZ Features SaaS.postman_collection.json" \
  -e "$BASE_DIR/AZ Saas - Dev.postman_environment.json" \
  --env-var "username=$AZ_SAAS_USER" --env-var "password=$AZ_SAAS_PASS" \
  -r cli,htmlextra,junit \
  --reporter-htmlextra-export "$REPORTS_DIR/FEATURES_SAAS_$TIMESTAMP.html" \
  --reporter-junit-export "$REPORTS_DIR/FEATURES_SAAS_XRAY_$TIMESTAMP.xml"

echo "  ▶ 1.2 Running: Login Flow (SaaS)..."
newman run "$BASE_DIR/Login Brief Seo - Flow.postman_collection.json" \
  -e "$BASE_DIR/AZ Saas - Dev.postman_environment.json" \
  --env-var "username=$AZ_SAAS_USER" --env-var "password=$AZ_SAAS_PASS" \
  -r cli,htmlextra,junit \
  --reporter-htmlextra-export "$REPORTS_DIR/LOGIN_SAAS_$TIMESTAMP.html" \
  --reporter-junit-export "$REPORTS_DIR/LOGIN_SAAS_XRAY_$TIMESTAMP.xml"

# === BLOCK 2: ENVIRONMENT AZ CONT DEV ===
echo "🌐 TARGET: AZ Cont - Dev"

echo "  ▶ 2.1 Running: Azcont Features..."
newman run "$BASE_DIR/AZ Features Azcont.postman_collection.json" \
  -e "$BASE_DIR/AZ Cont - Dev.postman_environment.json" \
  --env-var "username=$AZ_CONT_USER" --env-var "password=$AZ_CONT_PASS" \
  -r cli,htmlextra,junit \
  --reporter-htmlextra-export "$REPORTS_DIR/FEATURES_CONT_$TIMESTAMP.html" \
  --reporter-junit-export "$REPORTS_DIR/FEATURES_CONT_XRAY_$TIMESTAMP.xml"

echo "  ▶ 2.2 Running: Login Flow (Azcont)..."
newman run "$BASE_DIR/Login Brief Seo - Flow.postman_collection.json" \
  -e "$BASE_DIR/AZ Cont - Dev.postman_environment.json" \
  --env-var "username=$AZ_CONT_USER" --env-var "password=$AZ_CONT_PASS" \
  -r cli,htmlextra,junit \
  --reporter-htmlextra-export "$REPORTS_DIR/LOGIN_CONT_$TIMESTAMP.html" \
  --reporter-junit-export "$REPORTS_DIR/LOGIN_CONT_XRAY_$TIMESTAMP.xml"

# echo "----------------------------------------------------"
# echo "🔐 Authenticating with Xray Cloud API..."
# TOKEN=$(curl -s -X POST "https://xray.cloud.getxray.app/api/v2/authenticate" \
#   -H "Content-Type: application/json" \
#   -d '{"client_id":"'$XRAY_CLIENT_ID'","client_secret":"'$XRAY_CLIENT_SECRET'"}' | tr -d '"')

# if [ -z "$TOKEN" ] || [ "$TOKEN" == "null" ]; then
#     echo "❌ Authentication Failed!"
#     exit 1
# fi

# echo "📤 Uploading Results to Project: $PROJECT_KEY (Test Plan: $TEST_PLAN_KEY)..."

# for xml_file in "$REPORTS_DIR"/*_XRAY_"$TIMESTAMP".xml; do
#     if [ -f "$xml_file" ]; then
#         echo "  ⬆ Uploading: $xml_file"
        
#         # We explicitly concatenate both required keys in the URL
#         # This matches your manual Jira 'Space' selection
#         XRAY_URL="https://xray.cloud.getxray.app/api/v2/import/execution/junit?projectKey=${PROJECT_KEY}&testPlanKey=${TEST_PLAN_KEY}"
        
#         curl -H "Content-Type: text/xml" \
#              -X POST \
#              -H "Authorization: Bearer $TOKEN" \
#              --data-binary @"$xml_file" \
#              "$XRAY_URL"
        
#         echo -e "\n----------------------------------------------------"
#     fi
# done

# echo "✅ Workflow Finished. Check Jira AZCONT-591."
