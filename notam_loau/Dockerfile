ARG BUILD_FROM=ghcr.io/home-assistant/amd64-base:latest
FROM ${BUILD_FROM}

ENV LANG=C.UTF-8
# Ausgaben sofort ins App-Protokoll schreiben
ENV PYTHONUNBUFFERED=1

# Python und pdftotext (poppler-utils); sonst keine Pakete, keine pip-Abhängigkeiten
RUN apk add --no-cache python3 poppler-utils

COPY rootfs/ /
COPY src/ /app/

# Bau abbrechen, wenn pdftotext oder der Parser nicht funktionieren
RUN chmod +x /etc/services.d/notam/run /etc/services.d/notam/finish \
    && pdftotext -v \
    && python3 -c "import sys; sys.path.insert(0, '/app'); import notam_parser, notam; print('NOTAM-Parser ok')"

WORKDIR /app
