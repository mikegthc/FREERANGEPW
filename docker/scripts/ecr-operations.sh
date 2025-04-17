#!/bin/bash
login_to_ecr() {
    source infra-env
    source ./docker/scripts/ecr-helpers.sh
    #source ecr-helpers.sh
    validate_environment_variables
    aws_ecr_login
}

build_and_tag_images() {
    source infra-env
    source ./docker/scripts/ecr-helpers.sh
    #source ecr-helpers.sh
    validate_environment_variables
    build_backend_image
    build_frontend_image
}

push_images() {
    source infra-env
    source ./docker/scripts/ecr-helpers.sh
    #source ecr-helpers.sh
    validate_environment_variables
    push_backend_image
    push_frontend_image
    cleanup_images
}
