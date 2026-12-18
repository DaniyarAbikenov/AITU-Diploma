# Only for deploy/restore-check.sh on your computer: a full PostgreSQL server (run without network)
# to restore an encrypted dump into. Never deployed: build it with --target restore-check.
FROM postgres:17-alpine@sha256:cc4e2396139bef278ab10859a6c70354cdf388d845381a01ca0aadce12f104c0 AS restore-check
RUN apk add --no-cache age

# The backup service image (the default target): only pg_dump/pg_restore and age, which encrypts the dumps.
# No server and no gosu, so nothing of the postgres image's Go binaries is shipped.
FROM alpine:3.25@sha256:69447917796609cfd4bc55d0e4989e311549510ca3c5ee4eb768e25dce5f78bc
# security fixes Alpine released after the pinned base image
RUN apk upgrade --no-cache && apk add --no-cache age postgresql17-client
