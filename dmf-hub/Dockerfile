# Saldovera — imagem do servidor (modo servidor, atrás do Caddy). Os dados ficam no volume /dados, fora da imagem.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    SALDOVERA_MODO=servidor DMF_DATA_DIR=/dados/saldovera TZ=America/Bahia

WORKDIR /app
COPY requirements.txt .
RUN apt-get update && apt-get install -y --no-install-recommends tzdata && rm -rf /var/lib/apt/lists/* \
 && pip install -r requirements.txt

COPY . .
RUN useradd --system --uid 10001 --home /app saldovera \
 && mkdir -p /dados && chown saldovera /dados \
 && rm -rf integrated_tests deploy/*.md
USER saldovera

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD python -c "import urllib.request,os;h=os.environ.get('SALDOVERA_HOSTS','').split(',')[0];urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:8000/api/health',headers={'Host':h}),timeout=4)"
# um processo só: as sessões de login ficam na memória do processo
CMD ["python", "-m", "uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*", "--no-server-header", "--log-level", "warning"]
