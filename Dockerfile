# Mermer AI bulut sunucusu. HTTPS'i önündeki ters vekil (Caddy, nginx, bulut yük dengeleyicisi) sağlar.
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --only-binary=:all: -r requirements.txt
COPY mermer/ mermer/
COPY bulut/ bulut/
COPY atolye_ajani.py .
ENV MERMER_BULUT_VERI=/veri
VOLUME /veri
EXPOSE 8000
RUN useradd -r -u 1000 mermer && mkdir -p /veri && chown mermer /veri
USER mermer
CMD ["uvicorn", "bulut.sunucu:uygulama", "--factory", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
