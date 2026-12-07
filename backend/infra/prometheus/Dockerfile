# Local-dev prometheus image with config + alert rules baked in.
# Avoids a host bind mount so `docker compose up` works on Docker Desktop
# without adding the repo to File Sharing.
FROM prom/prometheus:v2.54.1
COPY prometheus.yml /etc/prometheus/prometheus.yml
COPY rules /etc/prometheus/rules
