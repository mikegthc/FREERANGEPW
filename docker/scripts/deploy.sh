# AWS ECR Login
cd "$REMOTE_PATH"

cd docker

# Define the .env file path
ENV_FILE=".env"

# Check if the file exists
if [ -f "$ENV_FILE" ]; then
    echo ".env file exists ✅"
else
    echo ".env file is missing ❌"
    exit 1  # Exit with error status
fi

BACKEND_ENV_FILE="../backend/.env"
# Check if the file exists
if [ -f "$BACKEND_ENV_FILE" ]; then
    echo "backend/.env file exists ✅"
else
    echo "backend/.env file is missing ❌"
    exit 1  # Exit with error status
fi

FRONTEND_ENV_FILE="../frontend/.env"
# Check if the file exists
if [ -f "$FRONTEND_ENV_FILE" ]; then
    echo "frontend/.env file exists ✅"
else
    echo "frontend/.env file is missing ❌"
    exit 1  # Exit with error status
fi

ls -al
cat .env
cat ../backend/.env
cat ../frontend/.env

docker build -t backend:latest ../backend
docker build -t frontend:latest ../frontend

docker compose down
docker system prune -f        # Cleaning up without removing necessary images
docker compose up --scale worker="$WORKERS" -d

# Checking containers
docker ps