#!/bin/bash
login_to_ecr() {
    source ./docker/scripts/ecr-helpers.sh
    aws_ecr_login
}

build_and_tag_images() {
    source ./docker/scripts/ecr-helpers.sh
    build_backend_image
    build_frontend_image
}

push_images() {
    source ./docker/scripts/ecr-helpers.sh
    push_backend_image
    push_frontend_image
}
