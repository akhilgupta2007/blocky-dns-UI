FROM alpine:3.20

LABEL maintainer="BlockyDNS Hub"
LABEL description="DHCP Sidecar (dnsmasq) for BlockyDNS Hub on Proxmox LXC / Linux"

RUN apk add --no-cache dnsmasq python3

WORKDIR /app
COPY entrypoint.py /app/entrypoint.py

ENV PYTHONUNBUFFERED=1 \
    DATA_DIR=/app/data \
    APP_VERSION=v1.6.0

RUN mkdir -p /app/data/dhcp && chmod +x /app/entrypoint.py

ENTRYPOINT ["python3", "/app/entrypoint.py"]
