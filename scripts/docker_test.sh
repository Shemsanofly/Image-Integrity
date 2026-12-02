#!/usr/bin/env bash
# Build the test image and run the backend test suite in an isolated container with no network access.
# Extra arguments are passed to "docker build" (e.g. --secret id=extra_ca,src=ca.crt behind a TLS proxy).
set -euo pipefail
cd "$(dirname "$0")/.."
docker build -f docker/backend-tests.Dockerfile -t image-integrity-tests "$@" .
docker run --rm --network none --read-only --tmpfs /tmp:rw,size=512m image-integrity-tests
