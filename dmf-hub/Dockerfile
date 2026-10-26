# Saldovera — plataforma (portal + um processo por escritório). Os dados ficam no volume /dados, fora da imagem.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    SV_DADOS=/dados TZ=America/Bahia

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
  CMD python -c "import urllib.request,os;urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:8000/_sv/saude',headers={'Host':'app.'+os.environ.get('SV_DOMINIO','saldovera.com.br')}),timeout=4)"
# um processo de portal (as sessões ficam no banco central); cada escritório ganha o próprio processo sob demanda
CMD ["python", "-m", "uvicorn", "plataforma.app:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*", "--no-server-header", "--log-level", "warning"]
