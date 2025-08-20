#!/bin/bash

create_frontend_target_group() {
    echo "Checking if frontend target group exists..."

    export VPC_ID=$VPC_ID

    FRONTEND_TG_EXISTS=$(aws elbv2 describe-target-groups \
        --names ${FRONTEND_SERVICE} 2>/dev/null || echo "false")
    
    if [ "$FRONTEND_TG_EXISTS" = "false" ]; then
        echo "Creating new frontend target group"
        export FRONTEND_TARGET_GROUP_ARN=$(aws elbv2 create-target-group \
            --name ${FRONTEND_SERVICE} \
            --protocol HTTP \
            --port 80 \
            --vpc-id ${VPC_ID} \
            --target-type ip \
            --health-check-path "/" \
            --query 'TargetGroups[0].TargetGroupArn' \
            --output text)
    else
        echo "Using existing frontend target group"
        export FRONTEND_TARGET_GROUP_ARN=$(aws elbv2 describe-target-groups \
            --names ${FRONTEND_SERVICE} \
            --query 'TargetGroups[0].TargetGroupArn' \
            --output text)
    fi
}

create_backend_target_group() {
    echo "Checking if backend target group exists..."

    export VPC_ID=$VPC_ID
    
    BACKEND_TG_EXISTS=$(aws elbv2 describe-target-groups \
        --names ${BACKEND_SERVICE} 2>/dev/null || echo "false")

    if [ "$BACKEND_TG_EXISTS" = "false" ]; then
        echo "Creating new backend target group"
        export BACKEND_TARGET_GROUP_ARN=$(aws elbv2 create-target-group \
            --name ${BACKEND_SERVICE} \
            --protocol HTTP \
            --port 80 \
            --vpc-id ${VPC_ID} \
            --target-type ip \
            --health-check-path "/api/v1/health" \
            --health-check-interval-seconds 30 \
            --health-check-timeout-seconds 10 \
            --healthy-threshold-count 2 \
            --unhealthy-threshold-count 5 \
            --query 'TargetGroups[0].TargetGroupArn' \
            --output text)
    else
        echo "Using existing backend target group"
        export BACKEND_TARGET_GROUP_ARN=$(aws elbv2 describe-target-groups \
            --names ${BACKEND_SERVICE} \
            --query 'TargetGroups[0].TargetGroupArn' \
            --output text)
    fi
}

create_frontend_listener_rule() {
    echo "Checking if frontend listener rule exists..."
    FRONTEND_RULE_EXISTS=$(aws elbv2 describe-rules \
        --listener-arn ${FRONTEND_ALB_HTTPS_LISTENER_ARN} \
        --query "Rules[?Actions[0].TargetGroupArn=='${FRONTEND_TARGET_GROUP_ARN}']" \
        --output text)

    if [ -z "$FRONTEND_RULE_EXISTS" ]; then
        echo "Creating new frontend listener rules"
        aws elbv2 create-rule \
            --listener-arn ${FRONTEND_ALB_HTTPS_LISTENER_ARN} \
            --priority ${BITBUCKET_BUILD_NUMBER} \
            --conditions "[{\"Field\":\"host-header\",\"Values\":[\"${FRONTEND_SERVICE}.${BASE_DOMAIN}\"]}]" \
            --actions "[{\"Type\":\"forward\",\"TargetGroupArn\":\"${FRONTEND_TARGET_GROUP_ARN}\"}]"
    else
        echo "Frontend listener rule already exists"
    fi
}

create_backend_listener_rule() {
    echo "Checking if backend listener rule exists..."
    BACKEND_RULE_EXISTS=$(aws elbv2 describe-rules \
        --listener-arn ${BACKEND_ALB_HTTPS_LISTENER_ARN} \
        --query "Rules[?Actions[0].TargetGroupArn=='${BACKEND_TARGET_GROUP_ARN}']" \
        --output text)

    if [ -z "$BACKEND_RULE_EXISTS" ]; then
        echo "Creating new backend listener rules"
        aws elbv2 create-rule \
            --listener-arn ${BACKEND_ALB_HTTPS_LISTENER_ARN} \
            --priority ${BITBUCKET_BUILD_NUMBER} \
            --conditions "[{\"Field\":\"host-header\",\"Values\":[\"${BACKEND_SERVICE}.${BASE_DOMAIN}\"]}]" \
            --actions "[{\"Type\":\"forward\",\"TargetGroupArn\":\"${BACKEND_TARGET_GROUP_ARN}\"}]"
    else
        echo "Backend listener rule already exists"
    fi
}

update_backend_task_definition() {
    echo "Updating backend task definition..."
    # Create a temporary file for the processed JSON
    TEMP_FILE=$(mktemp)

    export BACKEND_SERVICE=$BACKEND_SERVICE
    export AWS_REGION=$AWS_REGION
    export AWS_ACCOUNT_ID=$AWS_ACCOUNT_ID
    export ECS_TASK_ROLE=$ECS_TASK_ROLE
    export ECS_EXECUTION_ROLE=$ECS_EXECUTION_ROLE
    export BACKEND_SERVICE=$BACKEND_SERVICE
    export FRONTEND_SERVICE=$FRONTEND_SERVICE
    export IMAGE_TAG=$IMAGE_TAG    

    # Ensure environment variables are set
    if [ -z "$BACKEND_SERVICE" ]; then
        echo "Error: BACKEND_SERVICE environment variable is not set"
        exit 1
    fi
    
    # Read the JSON template and replace variables
    envsubst < ./docker/task-definitions/backend.json > "$TEMP_FILE"
    #envsubst < ../task-definitions/backend.json > "$TEMP_FILE"
    
    # Register the task definition using the processed JSON
    aws ecs register-task-definition \
        --cli-input-json "file://$TEMP_FILE"
    
    # Clean up
    rm "$TEMP_FILE"
}

update_frontend_task_definition() {
    echo "Updating frontend task definition..."
    # Create a temporary file for the processed JSON
    TEMP_FILE=$(mktemp)
    
    # Read the JSON template and replace variables
    envsubst < ./docker/task-definitions/frontend.json > "$TEMP_FILE"
    #envsubst < ../task-definitions/frontend.json > "$TEMP_FILE"
    
    # Register the task definition using the processed JSON
    aws ecs register-task-definition \
        --cli-input-json "file://$TEMP_FILE"
    
    # Clean up
    rm "$TEMP_FILE"
}

check_service_exists() {
    local service_name=$1
    local cluster_name=$2
    
    SERVICE_EXISTS="false"
    NEXT_TOKEN=""

    while true; do
        if [ -z "$NEXT_TOKEN" ]; then
            SERVICES=$(aws ecs list-services \
                --cluster ${cluster_name} \
                --output json)
        else
            SERVICES=$(aws ecs list-services \
                --cluster ${cluster_name} \
                --next-token "$NEXT_TOKEN" \
                --output json)
        fi

        if echo "$SERVICES" | jq -e --arg svc "${service_name}" '.serviceArns[] | select(contains($svc))' >/dev/null; then
            SERVICE_EXISTS="true"
            break
        fi

        NEXT_TOKEN=$(echo "$SERVICES" | jq -r '.nextToken // empty')
        if [ -z "$NEXT_TOKEN" ]; then
            break
        fi
    done

    echo $SERVICE_EXISTS
}

update_frontend_service(){
    export FRONTEND_SERVICE=$FRONTEND_SERVICE
    export ECS_CLUSTER=$ECS_CLUSTER

    # Update or create frontend service
    if [ "$(check_service_exists ${FRONTEND_SERVICE} ${ECS_CLUSTER})" = "true" ]; then
        echo "Updating existing frontend service..."
        update_existing_service ${FRONTEND_SERVICE}
    else
        echo "Creating new frontend service..."
        create_new_service ${FRONTEND_SERVICE} ${FRONTEND_TARGET_GROUP_ARN} ${ECS_CLUSTER}
    fi
}

update_backend_service(){
    export BACKEND_SERVICE=$BACKEND_SERVICE
    export ECS_CLUSTER=$ECS_CLUSTER

    # Update or create backend service
    if [ "$(check_service_exists ${BACKEND_SERVICE} ${ECS_CLUSTER})" = "true" ]; then
        echo "Updating existing backend service..."
        update_existing_service ${BACKEND_SERVICE}
    else
        echo "Creating new backend service..."
        create_new_service ${BACKEND_SERVICE} ${BACKEND_TARGET_GROUP_ARN} ${ECS_CLUSTER}
    fi
}

create_new_service() {
    local service_name=$1
    local target_group_arn=$2
    local cluster_name=$3

    export BACKEND_SERVICE=$BACKEND_SERVICE
    
    local container_port
    if [ "$service_name" = "$BACKEND_SERVICE" ]; then
        container_port=8000
    else
        container_port=3000
    fi

    echo "Debug information:"
    echo "SUBNET_IDS: $SUBNET_IDS"
    echo "SECURITY_GROUP_IDS: $SECURITY_GROUP_IDS"
    echo "BACKEND_SERVICE: $BACKEND_SERVICE"
    echo "Service name: $service_name"
    echo "Target group ARN: $target_group_arn"
    echo "Cluster name: $cluster_name"
    echo "Container port: $container_port"
    echo "Debug information end."
    
    # Format the subnets and security groups as proper JSON arrays
    local subnet_list=$(echo "$SUBNET_IDS" | sed 's/,/","/g')
    local sg_list=$(echo "$SECURITY_GROUP_IDS" | sed 's/,/","/g')
    
    local network_config="{\"awsvpcConfiguration\":{\"subnets\":[\"${subnet_list}\"],\"securityGroups\":[\"${sg_list}\"],\"assignPublicIp\":\"ENABLED\"}}"
    local load_balancer_config="[{\"targetGroupArn\":\"${target_group_arn}\",\"containerName\":\"${service_name}\",\"containerPort\":${container_port}}]"

    echo "Network config: $network_config"
    echo "Load balancer config: $load_balancer_config"

    aws ecs create-service \
        --cluster "$cluster_name" \
        --service-name "$service_name" \
        --task-definition "$service_name" \
        --desired-count 1 \
        --launch-type FARGATE \
        --network-configuration "$network_config" \
        --load-balancers "$load_balancer_config"
}

update_existing_service() {
    local service_name=$1
    
    aws ecs update-service \
        --cluster ${ECS_CLUSTER} \
        --service ${service_name} \
        --task-definition ${service_name} \
        --force-new-deployment
}
