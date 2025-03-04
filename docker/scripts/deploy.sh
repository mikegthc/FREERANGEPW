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
docker compose up -d

# Checking containers
docker ps

CONTAINER_NAME="backend"
DB_CONTAINER="db"
DB_USER="postgres"
DB_NAME="ai_marketing_suite"
DB_TABLE="users"

if [ "$(docker ps -q -f name=${CONTAINER_NAME})" ]; then
    echo "Container ${CONTAINER_NAME} is running."
else
    echo "Container ${CONTAINER_NAME} is NOT running!"
    exit 1
fi

# Check if the PostgreSQL container is running
if [ "$(docker ps -q -f name=${DB_CONTAINER})" ]; then
    echo "PostgreSQL container ${DB_CONTAINER} is running."
else
    echo "PostgreSQL container ${DB_CONTAINER} is NOT running!"
    exit 1
fi

check_query() {
  TABLE_COUNT=$(docker exec -i "$DB_CONTAINER" psql -U "$DB_USER" -d "$DB_NAME" -t -c "SELECT COUNT(*) FROM $DB_TABLE;")
  if [ $? -eq 0 ]; then
    echo "Query successful: $TABLE_COUNT"
    return 0
  else
    echo "Error: Query failed, retrying..."
    return 1
  fi
}

# Loop until the query succeeds
until check_query; do
  sleep 5  # Wait for 5 seconds before trying again
done

# Check if the table is empty
TABLE_COUNT=$(docker exec -i "$DB_CONTAINER" psql -U "$DB_USER" -d "$DB_NAME" -t -c "SELECT COUNT(*) FROM $DB_TABLE;")

if [ "$TABLE_COUNT" -eq 0 ]; then
    echo "Table $DB_TABLE is empty. Running the script."

    # Function to execute a script inside the backend container
    execute_script() {
      local script_name=$1
      echo "Executing script: $script_name"

      if docker exec -i "$CONTAINER_NAME" python -m "src.scripts.${script_name}"; then
        echo "Success: $script_name executed successfully."
        return 0 # Indicate success
      else
        echo "Error: Failed to execute $script_name."
        return 1 # Indicate failure
      fi
    }

    # Execute script and track failures
    failed_scripts=()

    if ! execute_script "create_first_superuser"; then
        failed_scripts+=("create_first_superuser")
    fi

    # Handle failures
    if [ ${#failed_scripts[@]} -ne 0 ]; then
        echo "The following scripts failed: ${failed_scripts[*]}"
        exit 1
    fi
else
    echo "Table $DB_TABLE is not empty. Skipping script execution."
fi

echo "Deployment complete"
