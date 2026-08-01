# Well Logs: prototipo educativo de *screening* geomecánico

Proyecto Python para leer archivos LAS, aplicar control de calidad básico,
normalizar curvas, generar una clasificación ilustrativa basada en Gamma Ray y
producir perfiles de propiedades elásticas, UCS y esfuerzo simplificado.

## Problema y objetivo

Los registros de pozo suelen llegar como archivos LAS con nemónicos, unidades,
valores nulos y coberturas de curvas diferentes. Este proyecto muestra un flujo
reproducible para organizar esos datos, aplicar QC básico y producir una primera
visualización geocientífica. El objetivo es demostrar Python, manejo de well
logs, organización de datos geocientíficos y generación de resultados trazables;
no pretende sustituir una interpretación petrofísica o geomecánica profesional.

> **Alcance importante:** es un prototipo educativo. Sus salidas son estimaciones
> exploratorias y **no están validadas** para decisiones de perforación,
> estabilidad de pozo, fracturamiento, inyección, almacenamiento de CO₂ (CCS)
> ni seguridad operacional.

## Inicio rápido

Se requiere Python 3.11 y [uv](https://docs.astral.sh/uv/). El repositorio
incluye un LAS ficticio de un pozo vertical, diseñado exclusivamente para
demostración.

```powershell
uv sync --group dev
uv run python main_v2.py
uv run pytest
```

## Datos de ejemplo y reproducibilidad

El repositorio incluye únicamente [`data/example/synthetic_vertical_well.las`](data/example/synthetic_vertical_well.las), un dataset **completamente sintético y ficticio** de un pozo vertical. No contiene datos públicos de un campo real ni datos anonimizados: fue creado solo para ejecutar el ejemplo. Los LAS originales y cualquier resultado derivado privado permanecen fuera de Git mediante `.gitignore`; consulte [`DATA_POLICY.md`](DATA_POLICY.md).

Los CSV, PDF y reportes se crean en `outputs/`, una carpeta ignorada por Git.
Para indicar otro directorio de entrada o salida:

```powershell
uv run python main_v2.py --input-dir data/example --output-dir outputs
```

## Qué hace el prototipo

- Lee LAS y estandariza alias comunes de GR, DT, DTS, RHOB, NPHI y CALI.
- Convierte unidades conocidas a convenciones internas y deja constancia de las
  suposiciones de unidad.
- Enmascara valores fuera de los rangos QC configurados, sin alterar el LAS de
  origen.
- Calcula Vsh con percentiles de GR y una clasificación GR ilustrativa.
- Calcula propiedades elásticas dinámicas; si no hay DTS, estima Vs mediante una
  relación configurable.
- Produce proxies de UCS y, solo con TVD/datum y la hipótesis explícita de pozo
  vertical, un *screening* simplificado de Sv, Shmin, Pp y presión de fractura
  proxy.

La configuración y sus límites están en `config/config_v2.yaml`. Consulte
[`METHODOLOGY.md`](METHODOLOGY.md) y [`REFERENCES.md`](REFERENCES.md) antes de
modificar correlaciones o interpretar resultados.

## Control de calidad

- Sustitución de valores nulos LAS y convenciones comunes de nulos.
- Estandarización de profundidad y verificación de monotonía.
- Conversión documentada de DT/DTS y RHOB cuando la unidad es reconocible.
- Enmascaramiento de curvas fuera de los rangos QC configurados.
- Advertencias en el reporte cuando se infieren unidades o faltan curvas.
- Bloqueo del cálculo de esfuerzos si no se declara TVD y la hipótesis de pozo
  vertical.

## Estructura

```text
config/             Parámetros explícitos de QC y screening
data/example/       Único LAS público: ejemplo completamente sintético
src/                Lógica de procesamiento y visualización
tests/              Pruebas del caso sintético
outputs/             Resultados locales generados (ignorado)
```

## Resultados producidos

La ejecución genera en `outputs/` un CSV por pozo, un perfil compuesto PDF y un
reporte de texto/PDF con datos disponibles, conversiones, advertencias, proxies
elásticos/UCS y el screening de presión/esfuerzo. El siguiente perfil es una
imagen fiel del resultado producido con el dataset sintético incluido:

![Perfil compuesto del pozo sintético](docs/synthetic_well_screening.png)

## Datos y licencia

Los LAS reales y sus resultados derivados no se distribuyen. La política está
en [`DATA_POLICY.md`](DATA_POLICY.md). El código se publica bajo licencia MIT;
el ejemplo sintético puede usarse bajo la misma licencia.

## Limitaciones fundamentales

- GR no define facies ni litología de forma única; los cortes deben calibrarse
  por formación y herramienta.
- Las correlaciones UCS incluidas son deliberadamente ilustrativas, sin
  calibración de núcleo o laboratorio.
- La integración de Sv y la estimación de Shmin no sustituyen un modelo de
  geomecánica de yacimiento o de estabilidad de pozo.
- MD no equivale a TVD. El cálculo de esfuerzo se bloquea si la configuración
  no declara TVD y una hipótesis de pozo vertical.

## Tecnologías utilizadas

Python 3.11, `uv`, `lasio`, `pandas`, `numpy`, `matplotlib`, `PyYAML`, `pytest` y
`ruff`. La ejecución principal está en `main_v2.py`; la lógica está separada en
`src/well_log_v2.py` y `src/visualizer_v2.py`.

Las contribuciones deben seguir [`CONTRIBUTING.md`](CONTRIBUTING.md).
