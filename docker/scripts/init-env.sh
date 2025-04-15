#!/bin/bash

set -e

aws configure set aws_access_key_id "$AWS_ACCESS_KEY_ID"
aws configure set aws_secret_access_key "$AWS_SECRET_ACCESS_KEY"
aws configure set default.region "$AWS_REGION"

export SERVICE_PREFIX="${BITBUCKET_BRANCH//\//-}"
export BACKEND_SERVICE="backend-${SERVICE_PREFIX//_/-}"
export FRONTEND_SERVICE="frontend-${SERVICE_PREFIX//_/-}"
export IMAGE_TAG="${BITBUCKET_BUILD_NUMBER:-latest}"
export POSTGRES_DB="db_${BITBUCKET_BRANCH//\//_}_${BITBUCKET_BUILD_NUMBER}"
export POSTGRES_DB="${POSTGRES_DB//-/_}"