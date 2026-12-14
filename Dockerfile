FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/home/wifiscope \
    XDG_STATE_HOME=/home/wifiscope/.local/state
RUN apt-get update && apt-get install -y --no-install-recommends iproute2 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 --shell /usr/sbin/nologin wifiscope
WORKDIR /opt/wifiscope-x
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN python -m pip install --no-cache-dir . \
    && mkdir -p /home/wifiscope/.local/state/wifiscope-x \
    && chown -R wifiscope:wifiscope /home/wifiscope
USER wifiscope
EXPOSE 8080
# Compose uses the Linux host network namespace but the backend itself binds only to loopback.
CMD ["wifiscope", "serve", "--host", "127.0.0.1", "--port", "8080"]
