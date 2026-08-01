# Metodología y límites del *screening*

## Flujo

1. Se leen las curvas LAS, se identifican alias y se estandariza la profundidad
   en metros (`DEPTH_M`).
2. Se convierten DT/DTS a µs/ft y RHOB a g/cm³ cuando sus unidades son
   reconocibles. Si se infieren por magnitud, el reporte lo advierte.
3. Se enmascaran valores fuera de los rangos QC de configuración. No se modifica
   el LAS original.
4. Vsh usa los percentiles configurados de GR. La clasificación GR usa umbrales
   configurables y solo es una etiqueta ilustrativa.
5. Vp se deriva de DT; Vs usa DTS cuando existe o la relación configurable de
   Castagna cuando no existe. Se calculan E dinámico y ν dinámico.
6. UCS es el rango y promedio de correlaciones configurables. No representa una
   medición de resistencia estática ni una incertidumbre probabilística.
7. El bloque de esfuerzo solo se ejecuta si `depth.coordinate: TVD` y
   `stress.assume_vertical_well: true`. Integra Sv desde el datum declarado y
   calcula un Shmin simplificado de deformación uniaxial.

## Qué no representa

`FRACTURE_PROXY_MPA` es un indicador didáctico derivado de Shmin y la resistencia
a tracción configurada. No es presión de iniciación de fractura, LOT/XLOT,
presión máxima admisible ni una envolvente de estabilidad. El proyecto no modela
trayectoria/inclinación, anisotropía, esfuerzos tectónicos, temperatura, presión
de lodo, propiedades estáticas, rotura de pozo, calibración con pruebas de
presión ni incertidumbre espacial.

Antes de aplicar el flujo a un caso real, un profesional competente debe revisar
datum (KB/GL/MSL), TVD, QC de herramienta, lavado de pozo, caliper, densidad,
trayectoria, núcleos, ensayos de laboratorio, RFT/MDT, LOT/XLOT/mini-frac,
presiones y el contexto estructural y estratigráfico.
