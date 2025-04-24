#!/bin/bash

create_database() {
    echo "Checking if database ${POSTGRES_DB} exists..."
    DB_EXISTS=$(PGPASSWORD=$POSTGRES_PASSWORD psql -h $POSTGRES_SERVER -U $POSTGRES_USER -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='${POSTGRES_DB}'")

    if [ -z "$DB_EXISTS" ]; then
        echo "Creating database ${POSTGRES_DB}..."
        if ! PGPASSWORD=$POSTGRES_PASSWORD psql -h $POSTGRES_SERVER -U $POSTGRES_USER -d postgres -c "CREATE DATABASE ${POSTGRES_DB};" >/dev/null 2>&1; then
            echo "Error: Failed to create database ${POSTGRES_DB}"
            exit 1
        fi
        echo "Database ${POSTGRES_DB} created successfully"
    else
        echo "Database ${POSTGRES_DB} already exists, skipping creation"
    fi
}

verify_database_connection() {
    if ! PGPASSWORD=$POSTGRES_PASSWORD psql -h $POSTGRES_SERVER -U $POSTGRES_USER -d ${POSTGRES_DB} -c "\q" >/dev/null 2>&1; then
        echo "Error: Could not connect to newly created database ${POSTGRES_DB}"
        exit 1
    fi
}
