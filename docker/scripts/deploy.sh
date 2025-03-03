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

docker compose down
docker system prune -f        # Cleaning up without removing necessary images
docker compose up --build -d  # Deploy using docker-compose

# Checking containers
docker ps

CONTAINER_NAME="backend"

if [ "$(docker ps -q -f name=${CONTAINER_NAME})" ]; then
    echo "Container ${CONTAINER_NAME} is running."
else
    echo "Container ${CONTAINER_NAME} is NOT running!"
    exit 1
fi

# Function to execute a script inside the container and validate success
execute_script() {
  local script_name=$1
  echo "Executing script: $script_name"
  
  if docker exec -i "$CONTAINER_NAME" python -m "src.scripts.${script_name}"; then
    echo "Success: $script_name executed successfully."
  else
    echo "Error: Failed to execute $script_name."
    exit 1
  fi
}

# Execute scripts with validation
execute_script "create_first_superuser"
execute_script "init_section_templates"

echo "Deployment complete"


