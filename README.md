# Gestión de Contratos de Granos

Planilla web para llevar los contratos de venta de granos de **Rivara SA** y **La Tranquera Verde**.
Es una sola página (`index.html`) que se abre en el navegador; no necesita instalación ni internet.

## Cómo usarla

1. Descargá la carpeta completa (con `index.html` y la carpeta `lib/`).
2. Abrí `index.html` con Chrome, Edge o Firefox.
3. Presioná **📥 Cargar Excel** y elegí el archivo.
   - **Paso 1:** se reconocen las columnas por su nombre. Revisá y corregí si hace falta. La próxima vez se recuerda.
   - **Paso 2:** muestra qué contratos son nuevos, cuáles cambiaron (por ejemplo, lo entregado), cuáles se pueden marcar como cumplidos y cuáles activos no vinieron en el archivo. Destildá lo que no quieras y presioná **Aplicar cambios**.
4. **📤 Exportar Excel** genera la planilla en el mismo formato de siempre.

## Formato

Las columnas son las mismas de la planilla de gestión: FECHA, CTO INTERNO, CONDICION, EMPRESA, ESPECIE, CORREDOR, CTO, DESTINO, LOC DESTINO, KG, ENTREGADO, RESTO, CUMPLIDO, ENTREGA, COSECHA, PRECIO y OBSERVACIONES.
El Excel exportado respeta ese formato en la hoja **Contratos** (todos los contratos, con RESTO como fórmula). Además trae una hoja **Resumen** y una hoja por tipo con los contratos activos.
Ese mismo Excel se puede volver a importar.

## Clasificación

Los Excel del sistema no traen la condición: se asigna sola por la numeración del contrato interno y queda guardada. Si el archivo trae **CONDICION** y **EMPRESA** (como la planilla de gestión), se respetan esas columnas.

| Condición / Empresa     | Numeración    | Tipo                     |
|-------------------------|---------------|--------------------------|
| 1 · Rivara              | > 5000        | Rivara SA – Consignación |
| 1 · La Tranquera Verde  | 1811 – 5000   | La Tranquera Verde       |
| 2 · Rivara o Tranquera  | menor a 1000  | Condición 2              |

En Condición 2 la empresa no se deduce del número: queda "Sin asignar" hasta elegirla en el contrato. Los números del 1000 al 1810 quedan "A revisar". Si la numeración no coincide con la condición/empresa cargada, el contrato se marca con ⚠️.

Del Excel solo se lee la hoja **Contratos**; las hojas ocultas se ignoran.

## Cumplidos

Al importar se propone marcar un contrato como cumplido cuando:

- la columna CUMPLIDO dice "SI" (o el estado dice cumplido, finalizado, anulado, etc.), o
- lo entregado alcanza los KG contratados (con la tolerancia configurable).

Los contratos activos que no figuran en el archivo se listan aparte, sin tildar, para decidir a mano. Los cumplidos no se borran: se ven con el filtro "Cumplidos" y quedan en la hoja Contratos del Excel exportado con CUMPLIDO = SI.

## Dónde quedan los datos

Los datos se guardan en el navegador (almacenamiento local) de la computadora donde se usa.
Usá **Configuración y respaldo → Descargar respaldo** con frecuencia. El archivo `.json` sirve para recuperar todo o para pasarlo a otra PC con **Restaurar respaldo**.

## Librerías

- [SheetJS](https://sheetjs.com) 0.18.5 (`lib/xlsx.full.min.js`, licencia Apache 2.0) para leer y escribir Excel.
