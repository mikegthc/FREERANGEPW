#!/bin/bash

aws_ecr_login() {
    echo "Logging in to AWS ECR..."
    aws ecr get-login-password --region $AWS_REGION | \
    docker login --username AWS --password-stdin $AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/az-ai-marketing-suite/feature
}

build_backend_image() {
    echo "Building backend image..."
    # Clean up any dangling images first
    docker image prune -f
    
    local backend_image_tag="$AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/az-ai-marketing-suite/feature:$BACKEND_SERVICE-$IMAGE_TAG"
    
    echo "Building backend with tag: $backend_image_tag"
    docker build --no-cache \
        --force-rm \
        --tag "$backend_image_tag" \
        ./backend
}

build_frontend_image() {
    echo "Building frontend image..."
    # Clean up any dangling images first
    docker image prune -f
    
    local frontend_image_tag="$AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/az-ai-marketing-suite/feature:$FRONTEND_SERVICE-$IMAGE_TAG"
    
    echo "Building frontend with tag: $frontend_image_tag"
    docker build --no-cache \
        --force-rm \
        --tag "$frontend_image_tag" \
        ./frontend
}

push_backend_image() {
    echo "Pushing backend image..."
    local backend_image_tag="$AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/az-ai-marketing-suite/feature:$BACKEND_SERVICE-$IMAGE_TAG"
    docker push "$backend_image_tag"
}

push_frontend_image() {
    echo "Pushing frontend image..."
    local frontend_image_tag="$AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/az-ai-marketing-suite/feature:$FRONTEND_SERVICE-$IMAGE_TAG"
    docker push "$frontend_image_tag"
}

cleanup_images() {
    echo "Cleaning up images..."
    docker image prune -f
    # Remove specific images after push
    docker rmi "$AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/az-ai-marketing-suite/feature:$BACKEND_SERVICE-$IMAGE_TAG" || true
    docker rmi "$AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/az-ai-marketing-suite/feature:$FRONTEND_SERVICE-$IMAGE_TAG" || true
}

validate_environment_variables() {
    required_vars=("AWS_REGION" "AWS_ACCOUNT_ID" "BACKEND_SERVICE" "FRONTEND_SERVICE" "IMAGE_TAG")
    
    for var in "${required_vars[@]}"; do
        eval value=\$$var
        if [ -z "$value" ]; then
            echo "Error: Required environment variable $var is not set"
            exit 1
        fi
    done
}
