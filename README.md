# Gestión de Contratos de Granos

Planilla web para llevar los contratos de venta de granos de **Rivara SA** y **La Tranquera Verde**.
Es una sola página (`index.html`) que se abre en el navegador; no necesita instalación ni internet.

## Cómo usarla

1. Descargá la carpeta completa (con `index.html` y la carpeta `lib/`).
2. Abrí `index.html` con Chrome, Edge o Firefox.
3. Presioná **📥 Cargar Excel del sistema** y elegí el archivo.
   - **Paso 1:** se reconocen las columnas por su nombre. Revisá y corregí si hace falta. La próxima vez se recuerda.
   - **Paso 2:** muestra qué contratos son nuevos, cuáles cambiaron (por ejemplo, kg entregados), cuáles se pueden finalizar y cuáles activos no vinieron en el archivo. Destildá lo que no quieras y presioná **Aplicar cambios**.
4. **📤 Exportar Excel** genera una planilla con hojas de Resumen, Rivara Consignación, Tranquera Verde, Condición 2 y Finalizados.

## Reglas de clasificación (por número de contrato)

| Numeración  | Tipo                                   | Condición   |
|-------------|----------------------------------------|-------------|
| > 5000      | Rivara SA – Consignación               | Condición 1 |
| 2001 – 5000 | La Tranquera Verde                     | Condición 1 |
| 100 – 999   | Condición 2 (Rivara o Tranquera Verde) | Condición 2 |
| otros       | A revisar                              | —           |

En Condición 2 el negocio se asigna solo si la columna de cuenta o la de vendedor contiene “Rivara” o “Tranquera”. Si no, se asigna a mano desde el contrato.

## Finalización

Al importar se propone finalizar un contrato cuando:

- los kg entregados alcanzan a los contratados (con la tolerancia configurable), o
- el estado del sistema dice cumplido, finalizado, cerrado, liquidado o anulado.

Los contratos activos que no figuran en el archivo se listan aparte, sin tildar, para decidir a mano. Los finalizados no se borran: quedan en el filtro “Finalizados” y en su hoja del Excel exportado.

## Dónde quedan los datos

Los datos se guardan en el navegador (almacenamiento local) de la computadora donde se usa.
Usá **Configuración y respaldo → Descargar respaldo** con frecuencia. El archivo `.json` sirve para recuperar todo o para pasarlo a otra PC con **Restaurar respaldo**.

## Librerías

- [SheetJS](https://sheetjs.com) 0.18.5 (`lib/xlsx.full.min.js`, licencia Apache 2.0) para leer y escribir Excel.
