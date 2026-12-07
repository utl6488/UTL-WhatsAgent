# Local-dev otel-collector image with the config baked in.
# Avoids a host bind mount so `docker compose up` works on Docker Desktop
# without adding the repo to File Sharing.
FROM otel/opentelemetry-collector-contrib:0.109.0
COPY collector-config.yaml /etc/otelcol/config.yaml
