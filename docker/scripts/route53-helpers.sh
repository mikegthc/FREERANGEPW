#!/bin/bash

create_route53_record() {
    local service_name=$1
    local alb_hosted_zone_id=$2
    local alb_dns_name=$3
    
    echo "Checking if DNS record exists for ${service_name}.${BASE_DOMAIN}"
    
    # Check if record already exists
    RECORD_EXISTS=$(aws route53 list-resource-record-sets \
        --hosted-zone-id ${HOSTED_ZONE_ID} \
        --query "ResourceRecordSets[?Name=='${service_name}.${BASE_DOMAIN}.' && Type=='A']" \
        --output text || echo "false")

    if [ -z "$RECORD_EXISTS" ]; then
        echo "Creating Route53 record for ${service_name}"
        create_alias_record "$service_name" "$alb_hosted_zone_id" "$alb_dns_name"
    else
        echo "Route53 record for ${service_name} already exists"
        update_alias_record "$service_name" "$alb_hosted_zone_id" "$alb_dns_name"
    fi
}

wait_for_change_completion() {
    local max_attempts=30
    local attempt=1
    local change_id=$1
    
    if [ -z "$change_id" ]; then
        echo "No change ID provided, skipping wait"
        return 0
    fi
    
    echo "Waiting for Route53 change to complete..."
    
    while [ $attempt -le $max_attempts ]; do
        change_status=$(aws route53 get-change --id "$change_id" --query 'ChangeInfo.Status' --output text)
        
        if [ "$change_status" = "INSYNC" ]; then
            echo "Route53 change completed successfully"
            return 0
        elif [ "$change_status" = "PENDING" ]; then
            echo "Change still pending... (attempt $attempt of $max_attempts)"
            sleep 10
            ((attempt++))
        else
            echo "Unexpected status: $change_status"
            return 1
        fi
    done
    
    echo "Timeout waiting for Route53 change to complete"
    return 1
}

create_alias_record() {
    local service_name=$1
    local alb_hosted_zone_id=$2
    local alb_dns_name=$3
    
    echo "Creating new alias record for ${service_name}.${BASE_DOMAIN}"
    
    change_id=$(aws route53 change-resource-record-sets \
        --hosted-zone-id ${HOSTED_ZONE_ID} \
        --change-batch "$(generate_change_batch "UPSERT" "$service_name" "$alb_hosted_zone_id" "$alb_dns_name")" \
        --query 'ChangeInfo.Id' --output text)
        
    wait_for_change_completion "$change_id"
}

update_alias_record() {
    local service_name=$1
    local alb_hosted_zone_id=$2
    local alb_dns_name=$3
    
    echo "Updating existing alias record for ${service_name}.${BASE_DOMAIN}"
    
    change_id=$(aws route53 change-resource-record-sets \
        --hosted-zone-id ${HOSTED_ZONE_ID} \
        --change-batch "$(generate_change_batch "UPSERT" "$service_name" "$alb_hosted_zone_id" "$alb_dns_name")" \
        --query 'ChangeInfo.Id' --output text)

    wait_for_change_completion "$change_id"
}


generate_change_batch() {
    local action=$1
    local service_name=$2
    local alb_hosted_zone_id=$3
    local alb_dns_name=$4
    
    cat <<EOF
{
    "Changes": [{
        "Action": "${action}",
        "ResourceRecordSet": {
            "Name": "${service_name}.${BASE_DOMAIN}",
            "Type": "A",
            "AliasTarget": {
                "HostedZoneId": "${alb_hosted_zone_id}",
                "DNSName": "${alb_dns_name}",
                "EvaluateTargetHealth": true
            }
        }
    }]
}
EOF
}

validate_dns_record() {
    local service_name=$1
    local expected_value=$2
    local record_type=${3:-"A"}
    local max_attempts=30
    local attempt=1
    
    echo "Validating DNS record for ${service_name}.${BASE_DOMAIN}"
    
    while [ $attempt -le $max_attempts ]; do
        local resolved_value=$(dig +short "${service_name}.${BASE_DOMAIN}" "${record_type}")
        
        if [ "$resolved_value" = "$expected_value" ]; then
            echo "DNS record validated successfully"
            return 0
        else
            echo "DNS record not yet propagated... (attempt $attempt of $max_attempts)"
            sleep 10
            ((attempt++))
        fi
    done
    
    echo "Failed to validate DNS record"
    return 1
}

cleanup_old_records() {
    local service_prefix=$1
    
    echo "Cleaning up old DNS records for ${service_prefix}"
    
    # List all records matching the prefix
    local records=$(aws route53 list-resource-record-sets \
        --hosted-zone-id ${HOSTED_ZONE_ID} \
        --query "ResourceRecordSets[?starts_with(Name, '${service_prefix}')]" \
        --output json)
    
    # Process each record
    echo "$records" | jq -c '.[]' | while read -r record; do
        local record_name=$(echo "$record" | jq -r '.Name')
        local record_type=$(echo "$record" | jq -r '.Type')
        
        # Skip if record is still in use
        if is_record_in_use "$record_name"; then
            echo "Record ${record_name} is still in use, skipping"
            continue
        fi
        
        echo "Deleting unused record: ${record_name}"
        aws route53 change-resource-record-sets \
            --hosted-zone-id ${HOSTED_ZONE_ID} \
            --change-batch "{
                \"Changes\": [{
                    \"Action\": \"DELETE\",
                    \"ResourceRecordSet\": ${record}
                }]
            }"
    done
}

is_record_in_use() {
    local record_name=$1
    
    # Add your logic here to determine if a record is still in use
    # For example, check if it corresponds to an active ECS service
    # Return 0 if in use, 1 if not in use
    
    # Example implementation:
    local service_name=$(echo "$record_name" | sed -e 's/\..*$//')
    aws ecs describe-services \
        --cluster ${ECS_CLUSTER} \
        --services "$service_name" \
        --query 'services[?status==`ACTIVE`]' \
        --output text > /dev/null
    
    return $?
}

check_dns_propagation() {
    local service_name=$1
    local max_attempts=30
    local attempt=1
    
    echo "Checking DNS propagation for ${service_name}.${BASE_DOMAIN}"
    
    while [ $attempt -le $max_attempts ]; do
        if nslookup "${service_name}.${BASE_DOMAIN}" >/dev/null 2>&1; then
            echo "DNS record propagated successfully"
            return 0
        else
            echo "Waiting for DNS propagation... (attempt $attempt of $max_attempts)"
            sleep 10
            ((attempt++))
        fi
    done
    
    echo "DNS propagation check failed"
    return 1
}

backup_dns_records() {
    local backup_file="route53_backup_$(date +%Y%m%d_%H%M%S).json"
    
    echo "Backing up Route53 records to ${backup_file}"
    
    aws route53 list-resource-record-sets \
        --hosted-zone-id ${HOSTED_ZONE_ID} \
        --output json > "$backup_file"
        
    echo "Backup completed"
}

restore_dns_records() {
    local backup_file=$1
    
    if [ ! -f "$backup_file" ]; then
        echo "Backup file not found: ${backup_file}"
        return 1
    fi
    
    echo "Restoring Route53 records from ${backup_file}"
    
    # Process each record in the backup
    jq -c '.ResourceRecordSets[]' "$backup_file" | while read -r record; do
        aws route53 change-resource-record-sets \
            --hosted-zone-id ${HOSTED_ZONE_ID} \
            --change-batch "{
                \"Changes\": [{
                    \"Action\": \"UPSERT\",
                    \"ResourceRecordSet\": ${record}
                }]
            }"
    done
    
    echo "Restore completed"
}

verify_hosted_zone() {
    echo "Verifying hosted zone ${HOSTED_ZONE_ID}"
    
    aws route53 get-hosted-zone \
        --id ${HOSTED_ZONE_ID} > /dev/null 2>&1
        
    if [ $? -eq 0 ]; then
        echo "Hosted zone verified successfully"
        return 0
    else
        echo "Failed to verify hosted zone"
        return 1
    fi
}

# Error handling function
handle_error() {
    local exit_code=$1
    local error_message=$2
    
    if [ $exit_code -ne 0 ]; then
        echo "Error: ${error_message}"
        exit $exit_code
    fi
}

# Initialize Route53 operations
init_route53() {
    echo "Initializing Route53 operations..."
    
    # Verify required environment variables
    local required_vars=(
        "HOSTED_ZONE_ID"
        "BASE_DOMAIN"
        "AWS_REGION"
    )
    
    for var in "${required_vars[@]}"; do
        if [ -z "${!var}" ]; then
            echo "Error: Required environment variable $var is not set"
            exit 1
        fi
    done
    
    # Verify hosted zone
    verify_hosted_zone
    handle_error $? "Failed to verify hosted zone"
    
    echo "Route53 initialization completed successfully"
}
