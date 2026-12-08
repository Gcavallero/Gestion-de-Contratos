-- Contratos de venta con kilos pendientes de entregar, de UN esquema.
--
-- Es la consulta original (la que unía SYSADMIN y SYSADMIN_ELN con UNION ALL),
-- escrita para un solo esquema: la app la corre una vez por sociedad y cada
-- una queda por separado, sin mezclar contratos de Rivara con los de La
-- Tranquera Verde.
--
-- {esquema} lo reemplaza la app con un nombre de ORACLE_ESQUEMAS (nunca con
-- algo que venga de la pantalla). :desde es una bind variable (CONTRATOS_DESDE).
--
-- Agregado respecto de la original: la descripción de la especie (ESPECIES),
-- para mostrar "SOJA" y no solo el código.
--
-- Sale una fila por contrato y carta de porte. Un contrato sin descargas sale
-- una sola vez, con APC_NUMERO_CARTA_PORTE en NULL.
WITH DESCARGAS AS (
    SELECT APC_TIPO_CONTRATO,
           APC_NUMERO_CONTRATO,
           APC_NUMERO_CARTA_PORTE,
           SUM(NVL(APC_KILOS_NETOS, 0)) AS KILOS_NETOS
      FROM {esquema}.APLICACIONES_HIST
     GROUP BY APC_TIPO_CONTRATO,
              APC_NUMERO_CONTRATO,
              APC_NUMERO_CARTA_PORTE
),
CONSULTA AS (
    SELECT C.CNT_TIPO_CONTRATO,
           C.CNT_NUMERO,
           C.CNT_FECHA,
           C.CNT_KILOS_PROMEDIO,
           C.CNT_CONTRATO_CORREDOR,
           C.CNT_ESPECIE,
           ES.ESP_DESCRIPCION           AS ESPECIE_DESCRIPCION,
           C.CNT_COSECHA,
           C.CNT_COMPRADOR,
           EC.ENT_NOMBRE                AS COMPRADOR_NOMBRE,
           C.CNT_CORREDOR,
           ER.ENT_NOMBRE                AS CORREDOR_NOMBRE,
           C.CNT_FECHA_DESDE_ENTREGAS,
           C.CNT_FECHA_HASTA_ENTREGAS,
           C.CNT_PROCEDENCIA,
           PD.PDE_DESCRIPCION           AS PROCEDENCIA_DESCRIPCION,
           C.CNT_DESTINO,
           DT.PDE_DESCRIPCION           AS DESTINO_DESCRIPCION,
           C.CNT_MONEDA,
           D.APC_NUMERO_CARTA_PORTE,
           NVL(D.KILOS_NETOS, 0)        AS KILOS_NETOS_CPE,
           SUM(NVL(D.KILOS_NETOS, 0))
               OVER (PARTITION BY C.CNT_TIPO_CONTRATO, C.CNT_NUMERO) AS TOTAL_KILOS_NETOS
      FROM {esquema}.CONTRATOS C
      LEFT JOIN {esquema}.ENTIDADES EC
             ON EC.ENT_CODIGO = C.CNT_COMPRADOR
      LEFT JOIN {esquema}.ENTIDADES ER
             ON ER.ENT_CODIGO = C.CNT_CORREDOR
      LEFT JOIN {esquema}.PROCEDENCIAS_DESTINOS PD
             ON PD.PDE_CODIGO = C.CNT_PROCEDENCIA
      LEFT JOIN {esquema}.PROCEDENCIAS_DESTINOS DT
             ON DT.PDE_CODIGO = C.CNT_DESTINO
      LEFT JOIN {esquema}.ESPECIES ES
             ON ES.ESP_ESPECIE = C.CNT_ESPECIE
      LEFT JOIN DESCARGAS D
             ON D.APC_TIPO_CONTRATO   = C.CNT_TIPO_CONTRATO
            AND D.APC_NUMERO_CONTRATO = C.CNT_NUMERO
     WHERE C.CNT_TIPO_CONTRATO = 'V'
       AND C.CNT_FECHA >= :desde
)
SELECT *
  FROM CONSULTA
 WHERE CNT_KILOS_PROMEDIO > TOTAL_KILOS_NETOS
 ORDER BY CNT_NUMERO, APC_NUMERO_CARTA_PORTE
