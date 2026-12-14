ARG BUILD_FROM=ghcr.io/home-assistant/amd64-base:latest
FROM ${BUILD_FROM}

ENV LANG C.UTF-8
# Ausgaben sofort ins Add-on-Protokoll schreiben (sonst puffert Python und das Protokoll bleibt leer)
ENV PYTHONUNBUFFERED=1

# Installiere Python, pip, SSH und NGINX
RUN apk add --no-cache \
    python3 \
    py3-pip \
    openssh \
    nginx

# Installiere Python-Pakete in festen, mit dem Tankterminal geprüften Versionen.
# Das Terminal (HecStar, SSH-Server auf Basis OpenSSH 4.3) kann nur SHA-1-Schlüsselaustausch
# (diffie-hellman-group-exchange-sha1, group14-sha1, group1-sha1) und Host-Schlüssel ssh-rsa.
# paramiko 5.x kennt diese Verfahren nicht mehr; fehlgeschlagene Verbindungsversuche bringen
# den SSH-Dienst des Terminals zum Absturz (14.12.2026). Daher paramiko 4.0.0 fest.
RUN pip3 install --break-system-packages \
    flask==3.1.2 \
    paramiko==4.0.0 \
    cryptography==45.0.6 \
    paho-mqtt==2.1.0

# Bau abbrechen, falls die SSH-Bibliothek die Verfahren des Terminals nicht mehr anbietet
RUN python3 -c "import paramiko; k=paramiko.Transport._preferred_kex; h=paramiko.Transport._preferred_keys; assert 'diffie-hellman-group14-sha1' in k, k; assert 'ssh-rsa' in h, h; print('paramiko', paramiko.__version__, 'ok fuer Tankterminal')"

# Kopiere Dateien
COPY rootfs/ /
COPY src/ /app/
COPY www/ /app/www/
COPY /rootfs/etc/nginx/nginx.conf /etc/nginx/nginx.conf

# Setze Berechtigungen für die run-Datei
RUN chmod +x /etc/services.d/test/run

WORKDIR /app