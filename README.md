# Gestión de Contratos de Granos

App de la intranet Rivara para seguir los **contratos de venta** de granos y lo que
falta entregar de cada uno. Los contratos salen del **ERP (Oracle)** y la planilla
agrega lo que el ERP no tiene: condición, empresa (en Condición 2), precio,
observaciones, cumplidos e historial.

Puerto **1013** del host (verificar antes del primer despliegue, ver abajo) ·
Python + FastAPI + Oracle Instant Client, como Informar CPE · SQLite en
`/storage/contratos` · sesión del portal.

## Una planilla por sociedad

Cada esquema del ERP es una planilla aparte. **Los contratos de Rivara
(`SYSADMIN`) y los de La Tranquera Verde (`SYSADMIN_ELN`) no se mezclan**: se
consultan por separado, se guardan por separado y se exportan por separado. Se
cambia de sociedad con el selector de arriba.

Las sociedades salen de `ORACLE_ESQUEMAS` en el `.env`. Para agregar una, se
suma `ESQUEMA:Nombre` y se reinicia.

## Actualizar desde el ERP

El botón **🔄 Actualizar desde el ERP** corre
[`app/consultas/contratos_pendientes.sql`](app/consultas/contratos_pendientes.sql)
contra el esquema de la sociedad elegida. La consulta trae los contratos de venta
(`CNT_TIPO_CONTRATO = 'V'`) con fecha desde `CONTRATOS_DESDE` que todavía tienen
kilos pendientes (`CNT_KILOS_PROMEDIO` > lo aplicado en `APLICACIONES_HIST`), con
una fila por carta de porte.

La app agrupa por contrato y muestra la misma pantalla de revisión que antes
tenía la importación de Excel:

| Del ERP | Campo de la planilla |
|---|---|
| `CNT_NUMERO` | Cto. interno |
| `CNT_FECHA` | Fecha |
| `ESPECIES.ESP_DESCRIPCION` (o `CNT_ESPECIE`) | Especie |
| `ENTIDADES.ENT_NOMBRE` del corredor | Corredor |
| `CNT_CONTRATO_CORREDOR` | CTO |
| `ENTIDADES.ENT_NOMBRE` del comprador | Destino |
| `PROCEDENCIAS_DESTINOS.PDE_DESCRIPCION` del destino | Loc. destino |
| `CNT_KILOS_PROMEDIO` | KG |
| suma de `APC_KILOS_NETOS` | Entregado |
| `CNT_FECHA_DESDE/HASTA_ENTREGAS` | Entrega |
| `CNT_COSECHA` | Cosecha |
| `APC_NUMERO_CARTA_PORTE` + kilos | Cartas de porte (en el detalle del contrato) |

- **Nuevos:** contratos que el ERP trae y la planilla no tiene.
- **Con cambios:** cambió algún dato del ERP, por ejemplo lo entregado. Lo que es
  solo de la planilla (condición, empresa, precio, observaciones) el ERP no lo pisa.
- **Activos que no figuran:** como la consulta solo trae los que tienen kilos
  pendientes, un contrato activo que deja de aparecer se entregó completo. Se
  proponen como cumplidos, ya tildados.

Nada se guarda hasta **Aplicar cambios**.

La importación de Excel sigue disponible. Sirve para cargar la planilla de gestión
actual la primera vez (trae CONDICION, EMPRESA y OBSERVACIONES).

### Cómo se conecta a Oracle

Igual que Informar CPE (`app/oracle.py`):

- `python-oracledb` en **modo thick**, porque la base es 11.2. El Instant Client
  19.28 va en la imagen (`Dockerfile`, Debian bookworm por `libaio1`).
- Una sola conexión (`ORACLE_DSN`, `ORACLE_USUARIO`, `ORACLE_PASSWORD`) lee
  todos los esquemas.
- El nombre del esquema se interpola en el SQL solo si está en
  `ORACLE_ESQUEMAS`; nunca viene de la pantalla. La fecha va por bind variable.

## Acceso

No tiene usuarios propios: usa la sesión del portal, igual que Movimiento de granos.

1. Valida la cookie `rivara_he` con el mismo `JWT_SECRET` que el portal.
2. Le pregunta al portal (`GET /api/auth/me`, con la misma cookie) si el usuario
   tiene la app `APP_ID` habilitada.
3. Si el portal no responde, no deja entrar (falla cerrada).

| Qué | Quién |
|---|---|
| Ver y exportar | Todos los que tienen la app asignada en el portal |
| Actualizar desde el ERP, importar, editar, restaurar | Administradores del portal y mails de `EDITORES` |

## Datos y respaldo

`/storage/contratos/contratos.db` (SQLite) guarda un documento por sociedad.
Hay **control de concurrencia**: si dos personas guardan a la vez, la segunda
recibe un aviso y se recargan los datos, en vez de pisar al otro.

Cada guardado deja la versión anterior en la tabla `versiones` (las últimas
`VERSIONES_GUARDADAS`). Desde **Configuración → Versiones anteriores** se
descarga cualquiera y se vuelve atrás con **Restaurar respaldo**.

Backup en caliente desde el host (SQLite en WAL: no copiar el `.db` con `cp`):

```bash
sudo sqlite3 /storage/contratos/contratos.db ".backup '/RUTA/BACKUP/contratos-$(date +%F).db'"
```

### Pasar los datos de la versión anterior

La versión anterior guardaba todo en el navegador. Para no perder condición,
empresa y observaciones:

1. En la versión vieja, **Configuración → Descargar respaldo** (`.json`).
2. En la app nueva, elegir la sociedad y **Configuración → Restaurar respaldo**.
3. Después, **Actualizar desde el ERP**.

## Despliegue

**1. Verificar que el puerto 1013 esté libre:**

```bash
docker ps --format 'table {{.Names}}\t{{.Ports}}' | grep 1013
```

Si sale algo, cambiar el puerto en `docker-compose.yml` antes de seguir.

**2. Clonar** (el script corta pidiendo el `.env` la primera vez):

```bash
/srv/deploy-app.sh contratos https://github.com/Gcavallero/Gestion-de-Contratos.git
```

**3. Permisos del directorio de datos** (el contenedor corre como UID 10001):

```bash
sudo mkdir -p /storage/contratos
sudo chown -R 10001:10001 /storage/contratos
```

**4. Configurar:**

```bash
cd /srv/contratos
sudo cp .env.example .env
sudo nano .env
sudo chmod 600 .env
```

- `JWT_SECRET`: el mismo valor que en `/srv/intranet/.env`.
- `ORACLE_*`: los mismos valores que en `/srv/informarcpe/.env`.
- `EDITORES`: los mails que pueden modificar.

**5. Levantar:**

```bash
/srv/deploy-app.sh contratos
```

**6. Verificar:**

```bash
docker compose -f /srv/contratos/docker-compose.yml ps
```

```bash
curl -s http://127.0.0.1:1013/salud
```

Tiene que decir `healthy` y `"problemas": []`. Un `503` lista lo que falta en el `.env`.

**7. Verificar que llega al portal:**

```bash
docker exec contratos python -c "import urllib.request; print(urllib.request.urlopen('http://host.docker.internal:1003/healthz', timeout=5).status)"
```

**8. Probar la conexión a Oracle y la consulta sin entrar a la web:**

```bash
docker exec contratos python -c "from app import oracle; print(oracle.probar()); print({e: len(oracle.contratos(e)) for e in ['SYSADMIN','SYSADMIN_ELN']})"
```

Tiene que imprimir la versión de Oracle y la cantidad de contratos pendientes de cada esquema.

**9. Darla de alta en el portal:** Administrar → agregar app.

| Campo | Valor |
|---|---|
| nombre | Gestión de contratos |
| id | `gestion-de-contratos` (tiene que coincidir con `APP_ID`) |
| puerto | 1013 |

Agregar la fila del puerto en el §1 del contrato de despliegue
(`Rivara-Infraestructura`).

Para actualizar: `/srv/deploy-app.sh contratos`.

### Estética del portal

La base visual es `app/static/rivara-ui.css`, copia sin tocar del archivo
compartido de `Rivara-Infraestructura` (`ui/rivara-ui.css`): no se edita acá. Lo
propio va en `app/static/app.css`, con la misma disposición que Informar CPE.

La tipografía Archivo va empaquetada, nunca desde Google Fonts. Si en el
servidor ya está la de Informar CPE, se copia (el archivo no va al repo):

```bash
mkdir -p /srv/contratos/app/static/fuentes
cp /srv/informarcpe/app/static/fuentes/archivo-variable.woff2 /srv/contratos/app/static/fuentes/
```

Y se reconstruye con `/srv/deploy-app.sh contratos`. Sin el archivo la app
funciona igual, con la tipografía del sistema.

## Desarrollo local

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
AUTH_DESACTIVADA=true DB_PATH=./data/contratos.db uvicorn app.main:app --reload --port 8000
```

Sin Oracle la planilla funciona igual (importar Excel, editar, exportar); solo
falla el botón del ERP.

## Estructura

```
app/
  main.py                  rutas: página, /api/sesion, /api/estado, /api/erp, /salud
  auth.py                  sesión del portal y permiso por app
  oracle.py                conexión a Oracle y armado de contratos
  consultas/contratos_pendientes.sql
  estado.py                SQLite con versiones
  config.py                todo lo que se lee del .env
  static/index.html        la planilla (front)
  static/rivara-ui.css     base visual compartida (no editar acá)
  static/app.css           disposición propia, como Informar CPE
  static/lib/xlsx.full.min.js   SheetJS (Apache 2.0)
```
