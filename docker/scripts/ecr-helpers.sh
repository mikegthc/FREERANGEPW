#!/bin/bash

aws_ecr_login() {
    echo "Logging in to AWS ECR..."
    aws ecr get-login-password --region $AWS_REGION | \
    docker login --username AWS --password-stdin $AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/az-ai-marketing-suite/feature
}

build_backend_image() {
    echo "Building backend image..."
    docker build -t $AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/az-ai-marketing-suite/feature:$BACKEND_SERVICE-$IMAGE_TAG ./backend
}

build_frontend_image() {
    echo "Building frontend image..."
    docker build -t $AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/az-ai-marketing-suite/feature:$FRONTEND_SERVICE-$IMAGE_TAG ./frontend
}

push_backend_image() {
    echo "Pushing backend image..."
    docker push $AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/az-ai-marketing-suite/feature:$BACKEND_SERVICE-$IMAGE_TAG
}

push_frontend_image() {
    echo "Pushing frontend image..."
    docker push $AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/az-ai-marketing-suite/feature:$FRONTEND_SERVICE-$IMAGE_TAG
}

validate_environment_variables() {
    required_vars=("AWS_REGION" "AWS_ACCOUNT_ID" "BACKEND_SERVICE" "FRONTEND_SERVICE" "IMAGE_TAG")
    
    for var in "${required_vars[@]}"; do
        if [ -z "${!var}" ]; then
            echo "Error: Required environment variable $var is not set"
            exit 1
        fi
    done
}
