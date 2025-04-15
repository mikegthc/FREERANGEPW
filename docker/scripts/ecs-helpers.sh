#!/bin/bash

create_frontend_target_group() {
    echo "Checking if frontend target group exists..."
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
    
    # Read the JSON template and replace variables
    envsubst < docker/task-definitions/backend.json > "$TEMP_FILE"
    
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
    envsubst < docker/task-definitions/frontend.json > "$TEMP_FILE"
    
    # Register the task definition using the processed JSON
    aws ecs register-task-definition \
        --cli-input-json "file://$TEMP_FILE"
    
    # Clean up
    rm "$TEMP_FILE"
}

check_service_exists() {
    local service_name=$1
    local cluster_name=$2
    
    echo "Checking if service ${service_name} exists in cluster ${cluster_name}..."
    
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

update_services() {
    # Update or create backend service
    if [ "$(check_service_exists ${BACKEND_SERVICE} ${ECS_CLUSTER})" = "true" ]; then
        echo "Updating existing backend service..."
        update_existing_service ${BACKEND_SERVICE}
    else
        echo "Creating new backend service..."
        create_new_service ${BACKEND_SERVICE} ${BACKEND_TARGET_GROUP_ARN}
    fi

    # Update or create frontend service
    if [ "$(check_service_exists ${FRONTEND_SERVICE} ${ECS_CLUSTER})" = "true" ]; then
        echo "Updating existing frontend service..."
        update_existing_service ${FRONTEND_SERVICE}
    else
        echo "Creating new frontend service..."
        create_new_service ${FRONTEND_SERVICE} ${FRONTEND_TARGET_GROUP_ARN}
    fi
}

create_new_service() {
    local service_name=$1
    local target_group_arn=$2
    
    aws ecs create-service \
        --cluster ${ECS_CLUSTER} \
        --service-name ${service_name} \
        --task-definition ${service_name} \
        --desired-count 1 \
        --launch-type FARGATE \
        --network-configuration "awsvpcConfiguration={subnets=[${SUBNET_IDS}],securityGroups=[${SECURITY_GROUP_IDS}],assignPublicIp=ENABLED}" \
        --load-balancers "targetGroupArn=${target_group_arn},containerName=${service_name},containerPort=$([ ${service_name} == ${BACKEND_SERVICE} ] && echo 8000 || echo 3000)"
}

update_existing_service() {
    local service_name=$1
    
    aws ecs update-service \
        --cluster ${ECS_CLUSTER} \
        --service ${service_name} \
        --task-definition ${service_name} \
        --force-new-deployment
}
