# Well Logs: prototipo educativo de *screening* geomecánico

Proyecto Python para leer archivos LAS, aplicar control de calidad básico,
normalizar curvas, generar una clasificación ilustrativa basada en Gamma Ray y
producir perfiles de propiedades elásticas, UCS y esfuerzo simplificado.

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

Los CSV, PDF y reportes se crean en `outputs/`, una carpeta ignorada por Git.
Para indicar otro directorio de entrada o salida:

```powershell
uv run python main_v2.py --input-dir C:\ruta\a\mis_las --output-dir C:\ruta\a\mis_resultados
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

## Estructura

```text
config/             Parámetros explícitos de QC y screening
data/example/       Único LAS público: ejemplo completamente sintético
src/                Lógica de procesamiento y visualización
tests/              Pruebas del caso sintético
outputs/             Resultados locales generados (ignorado)
```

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

Las contribuciones deben seguir [`CONTRIBUTING.md`](CONTRIBUTING.md).
