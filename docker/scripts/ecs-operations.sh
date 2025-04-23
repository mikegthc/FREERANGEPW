#!/bin/bash

create_target_groups() {
    source infra-env
    source ./docker/scripts/ecs-helpers.sh
    #source ecs-helpers.sh
    create_frontend_target_group
    create_backend_target_group
}

create_listener_rules() {
    source infra-env
    source ./docker/scripts/ecs-helpers.sh
    #source ecs-helpers.sh
    create_frontend_listener_rule
    create_backend_listener_rule
}

update_task_definitions() {
    source infra-env
    source ./docker/scripts/ecs-helpers.sh
    #source ecs-helpers.sh
    update_backend_task_definition
    update_frontend_task_definition
}

update_services() {
    source infra-env
    source ./docker/scripts/ecs-helpers.sh
    #source ecs-helpers.sh
    update_backend_service
    update_frontend_service
}