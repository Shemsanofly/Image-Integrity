# Isolated execution of the backend test suite (and optionally the evaluation).
#
#   docker build -f docker/backend-tests.Dockerfile -t image-integrity-tests .
#   docker run --rm --network none image-integrity-tests
#
# Behind a TLS-intercepting proxy, pass its CA certificate as a build secret (it is used only while
# installing packages and is not stored in the image):
#   docker build --secret id=extra_ca,src=/path/to/ca.crt ...
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_NO_CACHE_DIR=1

# ExifTool is optional for the application; installing it lets the ExifTool tests run instead of skipping.
RUN --mount=type=secret,id=extra_ca,required=false \
    if [ -s /run/secrets/extra_ca ]; then \
      cp /run/secrets/extra_ca /usr/local/share/ca-certificates/extra_ca.crt && update-ca-certificates; \
    fi \
    && apt-get update \
    && apt-get install -y --no-install-recommends libimage-exiftool-perl \
    && rm -rf /var/lib/apt/lists/* /usr/local/share/ca-certificates/extra_ca.crt \
    && update-ca-certificates --fresh > /dev/null

WORKDIR /app/backend
COPY backend/requirements.txt backend/requirements-dev.txt ./
RUN --mount=type=secret,id=extra_ca,required=false \
    if [ -s /run/secrets/extra_ca ]; then export PIP_CERT=/run/secrets/extra_ca; fi \
    && pip install -r requirements-dev.txt

COPY backend/app ./app
COPY backend/tests ./tests
COPY backend/evaluation ./evaluation
COPY backend/pyproject.toml ./

# Run as an unprivileged user: read-only originals (0444) are then genuinely read-only to the tests.
RUN useradd --create-home tester && chown -R tester /app
USER tester

CMD ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider"]
