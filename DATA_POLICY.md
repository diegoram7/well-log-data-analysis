# Data policy

This repository contains no proprietary well-log data. Files in `data/` are
ignored by default so that local LAS deliveries cannot be committed by
accident. The sole exception is `data/example/synthetic_vertical_well.las`, a
small, fictional dataset created for automated tests and documentation.

Do not commit field, well, operator, coordinate, production, pressure, core,
or laboratory data unless you have written permission to distribute them under
the repository licence. Generated reports and CSV files belong in `outputs/`
and are ignored because they may derive from private inputs.

When using the software with external data, keep the data outside version
control and record its provenance, units, datum, quality-control decisions, and
the calibration used for every correlation.
