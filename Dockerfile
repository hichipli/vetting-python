# VETTING as an OpenAI-compatible server.
#   docker run -p 8000:8000 -e VETTING_SERVER_API_KEY=... -e OPENAI_API_KEY=... \
#     -v ./vetting.yaml:/config/vetting.yaml:ro ghcr.io/hichipli/vetting-python
# See deploy/ for Docker Compose (with a local model) and HPC examples.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
COPY pyproject.toml setup.py README.md LICENSE MANIFEST.in ./
COPY vetting_python ./vetting_python
RUN pip install ".[server]" \
    && useradd --create-home --uid 10001 vetting \
    && mkdir -p /config /data && chown vetting /data

USER vetting
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=4)"

ENTRYPOINT ["vetting-cli"]
CMD ["serve", "--host", "0.0.0.0", "--port", "8000", "--config", "/config/vetting.yaml"]
