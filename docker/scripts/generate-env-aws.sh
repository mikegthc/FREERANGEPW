#!/bin/bash

# Fetch secrets from AWS Secrets Manager
secrets=$(aws secretsmanager get-secret-value --secret-id "${APP_ENV}/backend" --query 'SecretString' --output text)

# Create .env file
echo "# Environment variables generated from AWS Secrets Manager" > backend/.env

# Parse JSON and create environment variables
echo $secrets | jq -r 'to_entries | .[] | "\(.key)=\(.value)"' >> backend/.env