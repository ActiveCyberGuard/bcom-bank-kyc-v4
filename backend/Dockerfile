# syntax=docker/dockerfile:1
# ---- build stage: resolve wheels into an isolated venv --------------------
FROM python:3.15.2-slim AS build
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /build
RUN python -m venv /opt/venv
COPY requirements.txt .
RUN /opt/venv/bin/pip install -r requirements.txt
# OCR needs OpenCV, but the full wheel bundles GUI/video libraries (+115 MB, needs libGL). A server never opens
# a window, so swap in the headless build of the SAME version that requirements.txt pins.
RUN V="$(sed -n 's/^opencv-python==//p' requirements.txt)" \
 && /opt/venv/bin/pip uninstall -y opencv-python \
 && /opt/venv/bin/pip install --no-deps "opencv-python-headless==$V"

# ---- runtime stage: no compilers, non-root, minimal surface ---------------
FROM python:3.15.2-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PATH="/opt/venv/bin:$PATH"
WORKDIR /srv
COPY --from=build /opt/venv /opt/venv
COPY app ./app
COPY migrations ./migrations
COPY scripts ./scripts
COPY alembic.ini .
RUN useradd --system --uid 10001 --no-create-home appuser \
 && mkdir -p /data/uploads && chown appuser /data/uploads
USER 10001
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=4s --retries=5 \
  CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/health/ready',timeout=3)"
# Runs behind the Nginx gateway on a private network, so forwarded headers (real client IP
# for rate limiting and audit) are trusted from it. Never publish this port directly.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
