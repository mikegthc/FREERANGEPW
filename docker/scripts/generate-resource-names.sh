#!/bin/bash

branch="$1"
build_number="$2"

MAX_LEN=32
HASH_LEN=6
FRONTEND_TAG="-fe"
BACKEND_TAG="-be"

# Extract final part of branch name
name_part="${branch##*/}"

# Normalize names
normalized=$(echo "$name_part" | tr '[:upper:]' '[:lower:]' | sed 's/[^a-z0-9]/-/g')
normalized_db=$(echo "$name_part" | tr '[:upper:]' '[:lower:]' | sed 's/[^a-z0-9]/_/g')

# Generate stable hash from branch name
hash=$(echo -n "$branch" | sha1sum | cut -c1-$HASH_LEN)

suffix_fe="${FRONTEND_TAG}-${hash}"
prefix_len_fe=$((MAX_LEN - ${#suffix_fe}))
frontend_name="${normalized:0:$prefix_len_fe}${suffix_fe}"

suffix_be="${BACKEND_TAG}-${hash}"
prefix_len_be=$((MAX_LEN - ${#suffix_be}))
backend_name="${normalized:0:$prefix_len_be}${suffix_be}"

# Format: prefix_hash_build
db_suffix="_${hash}_${build_number}"
prefix_len_db=$((MAX_LEN - ${#db_suffix}))
if [ "$prefix_len_db" -le 0 ]; then
  database_name="${db_suffix:1:$MAX_LEN}"  # trim underscore
else
  db_prefix="${normalized_db:0:$prefix_len_db}"
  database_name="${db_prefix}${db_suffix}"
fi

echo "DATABASE_NAME=$database_name"
echo "FRONTEND_NAME=$frontend_name"
echo "BACKEND_NAME=$backend_name"

echo "DATABASE_NAME=$database_name" > resource-names
echo "FRONTEND_NAME=$frontend_name" >> resource-names
echo "BACKEND_NAME=$backend_name" >> resource-names