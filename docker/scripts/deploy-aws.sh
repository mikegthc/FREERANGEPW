# AWS ECR Login
echo "Logging in to AWS ECR..."
aws configure set aws_access_key_id "$AWS_ACCESS_KEY_ID"
aws configure set aws_secret_access_key "$AWS_SECRET_ACCESS_KEY"
aws configure set default.region "$AWS_REGION"
aws ecr get-login-password --region "$AWS_REGION" | docker login --username AWS --password-stdin "$AWS_ECR_BACKEND_REPOSITORY"
aws ecr get-login-password --region "$AWS_REGION" | docker login --username AWS --password-stdin "$AWS_ECR_FRONTEND_REPOSITORY"

# Pull Docker Images
echo "Pulling Backend Docker image from ECR..."
docker pull "$AWS_ECR_BACKEND_REPOSITORY:$IMAGE_TAG"
echo "Pulling Frontend Docker image from ECR..."
docker pull "$AWS_ECR_BACKEND_REPOSITORY:$IMAGE_TAG"

cd docker
ls -al
cat .env

echo "FRONTEND_IMAGE=$AWS_ECR_FRONTEND_REPOSITORY:$IMAGE_TAG" >> ".env"
echo "BACKEND_IMAGE=$AWS_ECR_BACKEND_REPOSITORY:$IMAGE_TAG" >> ".env"

cat .env

docker compose down
docker system prune -f     # Cleaning up without removing necessary images
docker compose up -d       # Deploy using docker-compose

# Checking containers
docker ps
