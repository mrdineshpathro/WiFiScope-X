FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/home/wifiscope
RUN apt-get update && apt-get install -y --no-install-recommends iproute2 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 --shell /usr/sbin/nologin wifiscope
WORKDIR /opt/wifiscope-x
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN python -m pip install --no-cache-dir . && mkdir -p /home/wifiscope/.local/state/wifiscope-x && chown -R wifiscope:wifiscope /home/wifiscope
USER wifiscope
EXPOSE 8765
# Remote bind is authenticated by the required WIFISCOPE_DASHBOARD_TOKEN.
CMD ["wifiscope", "dashboard", "--host", "0.0.0.0", "--port", "8765"]
