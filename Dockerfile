FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY lamp_qa /app/lamp_qa
RUN useradd --create-home --uid 10001 lampqa \
    && chown -R lampqa:lampqa /app

USER 10001:10001
EXPOSE 8765
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8765/health', timeout=2)"]
CMD ["python", "-m", "lamp_qa.server", "--host", "0.0.0.0", "--port", "8765"]
