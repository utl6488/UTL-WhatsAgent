# Local-dev grafana image with provisioning + dashboards baked in.
# Avoids host bind mounts so `docker compose up` works on Docker Desktop
# without adding the repo to File Sharing.
#
# Dashboards live at /etc/grafana/dashboards (not /var/lib/grafana/...)
# because grafana_data volume mounts over /var/lib/grafana and would shadow
# anything baked there. dashboards.yaml provisioning path matches.
FROM grafana/grafana:11.2.0
COPY provisioning /etc/grafana/provisioning
COPY dashboards /etc/grafana/dashboards
