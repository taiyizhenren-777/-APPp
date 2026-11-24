# V6.1 - Web application module (UI + official contract API in one image)
FROM python:3.11-slim

WORKDIR /app

# Official contract microservice (Python stdlib only, zero pip)
COPY 04_Project_Source/ /app/04_Project_Source/

# Single-file business web app served at "/" by the same module
COPY 01_Standalone_App/ /app/01_Standalone_App/

ENV PYTHONUNBUFFERED=1

EXPOSE 8080

HEALTHCHECK --interval=10s --timeout=3s --retries=3 \
  CMD python3 -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8080/health')" || exit 1

CMD ["python3", "/app/04_Project_Source/backend/radar_server.py", "--host", "0.0.0.0", "--port", "8080"]