# Mismo molde que Rivara-Interfaz-InformarCPE: Python + FastAPI + Oracle
# Instant Client. No es ninguno de los moldes A/B del §3 del contrato porque
# la app lee el ERP en Oracle 11.2.
#
# bookworm explicito: en trixie la libreria libaio pasa a llamarse
# libaio.so.1t64 y el Instant Client, que busca libaio.so.1, no arranca.
FROM python:3.12-slim-bookworm

# Oracle Instant Client. Hace falta porque la base del ERP es 11.2 y el modo
# "thin" de python-oracledb (sin cliente) necesita 12.1 o posterior. El
# paquete "basiclite" alcanza: son solo consultas, sin soporte de idiomas.
ARG INSTANT_CLIENT=https://download.oracle.com/otn_software/linux/instantclient/1928000/instantclient-basiclite-linux.x64-19.28.0.0.0dbru.zip

# tzdata: las fechas son locales, no UTC.
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    TZ=America/Argentina/Buenos_Aires

WORKDIR /srv

# ldconfig y no lib_dir: en Linux el Instant Client se busca por la ruta de
# librerias del sistema, pasarselo a oracledb por parametro no alcanza.
RUN apt-get update \
 && apt-get install -y --no-install-recommends tzdata libaio1 curl unzip \
 && curl -sSLo /tmp/ic.zip "$INSTANT_CLIENT" \
 && unzip -q /tmp/ic.zip -d /opt \
 && rm /tmp/ic.zip \
 && echo /opt/instantclient_19_28 > /etc/ld.so.conf.d/oracle.conf \
 && ldconfig \
 && apt-get purge -y curl unzip \
 && apt-get autoremove -y \
 && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

# Corre sin privilegios y escribe solo en /data (= /storage/contratos).
# UID fijo: /storage/contratos del host tiene que ser suyo (contrato §7).
RUN useradd --create-home --uid 10001 rivara
USER rivara

# Puerto 80 dentro del contenedor (contrato §2). El compose levanta la
# restriccion de puertos privilegiados con el sysctl.
EXPOSE 80

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "80", "--proxy-headers"]
