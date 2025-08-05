#!/bin/bash

set -e  # Exit on error

# Function to install required packages
install_dependencies() {
    echo "Installing required packages..."
    yum install -y jq
}

# Function to configure AWS credentials
configure_aws() {
    echo "Configuring AWS credentials..."
    aws configure set aws_access_key_id "$AWS_ACCESS_KEY_ID"
    aws configure set aws_secret_access_key "$AWS_SECRET_ACCESS_KEY"
    aws configure set default.region "$AWS_REGION"
}

# Function to generate database name
#generate_db_name() {
#    local branch_name="${BITBUCKET_BRANCH//\//_}"
#    local db_name="db_${branch_name}_${BITBUCKET_BUILD_NUMBER}"
#    echo "${db_name//-/_}"
#}

# Function to generate database name
generate_db_name() {
    local branch="${BITBUCKET_BRANCH}"
    local build_number="${BITBUCKET_BUILD_NUMBER}"

    if [[ -z "$branch" || -z "$build_number" ]]; then
        echo "Usage: generate_database_name <branch> <build_number>" >&2
        return 1
    fi

    local MAX_LEN=32
    local HASH_LEN=6

    local name_part="${branch##*/}"
    local normalized_underscore
    normalized_underscore=$(echo "$name_part" | tr '[:upper:]' '[:lower:]' | sed 's/[^a-z0-9]/_/g')

    local hash
    hash=$(echo -n "$branch" | sha1sum | cut -c1-"$HASH_LEN")

    local db_suffix="_${hash}_${build_number}"

    local is_valid_short_name() {
        [[ "$1" =~ ^[a-z0-9_]+$ ]] && [[ ${#1} -le $MAX_LEN ]]
    }

    local database_name

    if is_valid_short_name "$normalized_underscore" && [[ $(( ${#normalized_underscore} + ${#db_suffix} )) -le $MAX_LEN ]]; then
        database_name="${normalized_underscore}${db_suffix}"
    else
        local prefix_len_db=$((MAX_LEN - ${#db_suffix}))
        if [[ $prefix_len_db -le 0 ]]; then
        database_name="${db_suffix:1:$MAX_LEN}"
        else
        local db_prefix="${normalized_underscore:0:$prefix_len_db}"
        database_name="${db_prefix}${db_suffix}"
        fi
    fi

    echo "$database_name"
}

# Function to fetch secrets from AWS Secrets Manager
fetch_secrets() {
    local secret_id="$1"
    
    local secrets
    if ! secrets=$(aws secretsmanager get-secret-value --secret-id "$secret_id" --query 'SecretString' --output text); then
        echo "Error fetching secrets from AWS Secrets Manager"
        return 1
    fi
    # echo "$secrets"
}

# Function to create database environment file
create_db_env_file() {
    local secrets="$1"
    local db_name="$2"
    local env_file="$3"

    echo "$secrets"

    echo "Creating database environment file..."
    
    # Extract values using jq
    local postgres_server
    local postgres_user
    local postgres_password

    echo "Extract values using jq"
    
    postgres_server=$(echo "$secrets" | jq -r '.POSTGRES_SERVER')
    postgres_user=$(echo "$secrets" | jq -r '.POSTGRES_USER')
    postgres_password=$(echo "$secrets" | jq -r '.POSTGRES_PASSWORD')

    echo "Extract values for postgres"

    # Validate required values
    if [[ -z "$postgres_server" || -z "$postgres_user" || -z "$postgres_password" ]]; then
        echo "Error: Missing required database credentials"
        return 1
    fi

    # Create environment file
    {
        echo "POSTGRES_SERVER=${postgres_server}"
        echo "POSTGRES_USER=${postgres_user}"
        echo "POSTGRES_PASSWORD=${postgres_password}"
        echo "POSTGRES_DB=${db_name}"
    } > "$env_file"

    echo "Database environment file created successfully"
}

main() {
    # Validate required environment variables
    if [[ -z "$APP_ENV" || -z "$AWS_ACCESS_KEY_ID" || -z "$AWS_SECRET_ACCESS_KEY" || -z "$AWS_REGION" ]]; then
        echo "Error: Missing required environment variables"
        exit 1
    fi

    # Install dependencies
    install_dependencies

    # Configure AWS credentials
    configure_aws

    # Generate database name
    DB_NAME=$(generate_db_name)

    echo "Generated POSTGRES_DB: $DB_NAME"

    # Fetch secrets from AWS Secrets Manager
    SECRETS=$(fetch_secrets "${APP_ENV}/backend")

    # Create database environment file
    create_db_env_file "$SECRETS" "$DB_NAME" "db-env"
}

# Execute main function
main
