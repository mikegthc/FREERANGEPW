#!/bin/bash

create_backend_record() {
    source infra-env
    source ./docker/scripts/route53-helpers.sh
    create_route53_record "$BACKEND_SERVICE" "$ALB_BACK_HOSTED_ZONE_ID" "$SHARED_ALB_BACK_DNS_NAME"
}

create_frontend_record() {
    source infra-env
    source ./docker/scripts/route53-helpers.sh
    create_route53_record "$FRONTEND_SERVICE" "$ALB_FRONT_HOSTED_ZONE_ID" "$SHARED_ALB_FRONT_DNS_NAME"
}
