import os

import lasio
import numpy as np
import pandas as pd


class WellLogV2:
    def __init__(self, filepath, config=None):
        self.filepath = filepath
        self.config = config or {}
        self.las = None
        self.df = None
        self.well_name = os.path.splitext(os.path.basename(filepath))[0]
        self.curve_map = {}
        self.curve_units = {}
        self.conversions = []
        self.warnings = []
        self.depth_unit = None
        self.depth_unit_label = None
        self.vsh_params = None
        self._units_converted = False
        self._qc_applied = False

        self.curve_aliases = {
            "GR": ["GR", "CGR", "SGR", "GAM"],
            "DT": ["DT", "DTC", "DTCO", "AC"],
            "DTS": ["DTS", "DTSM", "DTSS", "DT_S", "DTSH"],
            "RHOB": ["RHOB", "RHOZ", "DEN", "DENS"],
            "NPHI": ["NPHI", "TNPH", "CNL", "PHIN"],
            "CALI": ["CALI", "CAL", "HCAL", "DCAL"],
        }

    def load_data(self):
        try:
            self.las = lasio.read(self.filepath)
            self.df = self.las.df()
            self.df.reset_index(inplace=True)
            self._standardize_depth()
            self._detect_and_standardize_curves()
            print(f"Successfully loaded {self.well_name}")
        except (OSError, TypeError, ValueError) as exc:
            print(f"Error loading {self.filepath}: {exc}")
            self.df = None

    def _standardize_depth(self):
        if self.df is None:
            return

        depth_col = None
        for col in self.df.columns:
            if str(col).upper() in ("DEPTH", "DEPT"):
                depth_col = col
                break

        if depth_col is None:
            self.warnings.append("No depth column found.")
            return

        if depth_col != "DEPTH":
            self.df.rename(columns={depth_col: "DEPTH"}, inplace=True)

        unit = ""
        if self.las is not None:
            unit = str(self.las.index_unit or "").strip().upper()

        self.depth_unit = unit if unit else "M"

        if unit in ("M", "METERS", "METRES", "METER", "METRE"):
            depth_m = self.df["DEPTH"].astype(float)
            self.depth_unit_label = "m"
        elif unit in ("FT", "FEET", "FOOT"):
            depth_m = self.df["DEPTH"].astype(float) * 0.3048
            self.depth_unit_label = "ft"
        else:
            depth_m = self.df["DEPTH"].astype(float)
            self.depth_unit_label = "m"
            if unit:
                self.warnings.append(f"Unknown depth unit '{unit}', assuming meters.")
            else:
                self.warnings.append("Missing depth unit, assuming meters.")

        self.df["DEPTH_M"] = depth_m

    def _detect_and_standardize_curves(self):
        if self.df is None:
            return

        cols = list(self.df.columns)
        cols_upper = {str(c).upper(): c for c in cols}

        for std, aliases in self.curve_aliases.items():
            found = None
            for alias in aliases:
                if alias.upper() in cols_upper:
                    found = cols_upper[alias.upper()]
                    break

            if found:
                if std in self.df.columns and std != found:
                    self.warnings.append(f"Curve {std} already exists; keeping existing.")
                elif found != std:
                    self.df.rename(columns={found: std}, inplace=True)

                self.curve_map[std] = found
                unit = self._get_curve_unit(found)
                if unit:
                    self.curve_units[std] = unit

    def _get_curve_unit(self, curve_name):
        if self.las is None:
            return None
        for curve in self.las.curves:
            if curve.mnemonic and curve.mnemonic.strip().upper() == str(curve_name).upper():
                return curve.unit
        return None

    def preprocess(self):
        if self.df is None:
            return
        nulls = [-999.25, -999.0, -999.75, -9999, -99999, 999.25, 9999]
        if self.las is not None:
            try:
                nulls.append(float(self.las.well["NULL"].value))
            except (KeyError, TypeError, ValueError):
                pass
        self.df.replace(nulls, np.nan, inplace=True)
        if "DEPTH" in self.df.columns:
            self.df = self.df[self.df["DEPTH"].notna()].copy()
            if not self.df["DEPTH_M"].is_monotonic_increasing:
                self.warnings.append(
                    "Depth is not monotonically increasing; stress screening is disabled."
                )

    def _apply_qc_ranges(self):
        """Mask implausible values without changing the original LAS file."""
        if self.df is None or self._qc_applied:
            return
        ranges = self.config.get("data_qc", {})
        curve_ranges = {
            "GR": ranges.get("gr_api_range"),
            "DT": ranges.get("dt_us_per_ft_range"),
            "DTS": ranges.get("dts_us_per_ft_range"),
            "RHOB": ranges.get("rhob_g_per_cc_range"),
        }
        for curve, limits in curve_ranges.items():
            if (
                curve not in self.df.columns
                or not isinstance(limits, (list, tuple))
                or len(limits) != 2
            ):
                continue
            low, high = map(float, limits)
            values = self.df[curve].astype(float)
            invalid = values.notna() & ~values.between(low, high)
            if invalid.any():
                self.df.loc[invalid, curve] = np.nan
                self.warnings.append(
                    f"{curve}: {int(invalid.sum())} value(s) outside configured QC range masked."
                )
        self._qc_applied = True

    def smooth_curve(self, curve, window):
        if self.df is None:
            return
        if curve in self.df.columns:
            self.df[f"{curve}_Smooth"] = self.df[curve].rolling(window=window, center=True).mean()
            self.df[f"{curve}_Smooth"] = self.df[f"{curve}_Smooth"].fillna(self.df[curve])

    def normalize_curve(self, curve):
        if self.df is None:
            return
        if curve in self.df.columns:
            min_val = self.df[curve].min()
            max_val = self.df[curve].max()
            if max_val - min_val != 0:
                self.df[f"{curve}_Norm"] = (self.df[curve] - min_val) / (max_val - min_val)
            else:
                self.df[f"{curve}_Norm"] = 0.0

    def classify_lithology(self, curve_name, lithology_rules):
        if self.df is None:
            return

        target_col = (
            f"{curve_name}_Smooth" if f"{curve_name}_Smooth" in self.df.columns else curve_name
        )
        if target_col not in self.df.columns:
            target_col = curve_name
        if target_col not in self.df.columns:
            self.warnings.append(f"Curve '{curve_name}' not found for lithology.")
            return

        gr = self.df[target_col]
        lith = np.full(len(gr), "Unknown", dtype=object)
        lith_code = np.full(len(gr), -1, dtype=int)

        if not lithology_rules:
            self.warnings.append("No lithology rules provided.")
            return

        for code, (name, params) in enumerate(lithology_rules.items()):
            if isinstance(params, dict):
                min_val = params.get("min", -np.inf)
                max_val = params.get("max", np.inf)
            elif isinstance(params, (list, tuple)) and len(params) == 2:
                min_val, max_val = params
            else:
                continue

            mask = (gr >= min_val) & (gr < max_val)
            lith[mask] = name
            lith_code[mask] = code

        self.df["Lithology"] = lith
        self.df["Lithology_code"] = lith_code

    def apply_unit_conversions(self):
        if self.df is None or self._units_converted:
            return
        if "DT" in self.df.columns:
            self._convert_dt("DT")
        if "DTS" in self.df.columns:
            self._convert_dt("DTS")
        if "RHOB" in self.df.columns:
            self._convert_rhob("RHOB")
        self._units_converted = True

    def _normalize_unit(self, unit):
        if unit is None:
            return ""
        u = str(unit).strip().lower()
        u = u.replace(" ", "")
        u = u.replace("µ", "u").replace("μ", "u")
        u = u.replace("seconds", "s").replace("second", "s").replace("sec", "s")
        u = (
            u.replace("meters", "m")
            .replace("meter", "m")
            .replace("metres", "m")
            .replace("metre", "m")
        )
        u = u.replace("feet", "ft").replace("foot", "ft")
        u = u.replace("^", "").replace("**", "")
        return u

    def _convert_dt(self, col):
        unit_raw = self.curve_units.get(col, "")
        unit = self._normalize_unit(unit_raw)
        series = self.df[col].astype(float)
        factor = None
        note = ""

        if unit in ("us/ft", "usft", "us/ft."):
            factor = 1.0
        elif unit in ("us/m", "usm"):
            factor = 1.0 / 3.28084
            note = "us/m to us/ft"
        elif unit in ("ms/ft", "msft"):
            factor = 1000.0
            note = "ms/ft to us/ft"
        elif unit in ("s/ft", "sft"):
            factor = 1.0e6
            note = "s/ft to us/ft"
        elif unit in ("ms/m", "msm"):
            factor = 1000.0 / 3.28084
            note = "ms/m to us/ft"
        elif unit in ("s/m", "sm"):
            factor = 1.0e6 / 3.28084
            note = "s/m to us/ft"
        else:
            med = float(np.nanmedian(series)) if series.notna().any() else np.nan
            if np.isnan(med):
                return
            if med < 1.0:
                factor = 1.0e6
                note = "assumed s/ft"
            elif med < 20.0:
                factor = 1000.0
                note = "assumed ms/ft"
            elif med > 250.0:
                factor = 1.0 / 3.28084
                note = "assumed us/m"
            else:
                factor = 1.0
                note = "assumed us/ft"
            self.warnings.append(
                f"{col} has no recognized unit; {note} inferred from data magnitude."
            )

        if factor != 1.0:
            self.df[col] = series * factor
            from_unit = unit_raw if unit_raw else "unknown"
            self.conversions.append(f"{col}: {from_unit} -> us/ft ({note})")
        else:
            if unit_raw:
                self.conversions.append(f"{col}: {unit_raw} -> us/ft (no conversion)")
            else:
                self.conversions.append(f"{col}: unknown -> us/ft ({note})")

    def _convert_rhob(self, col):
        unit_raw = self.curve_units.get(col, "")
        unit = self._normalize_unit(unit_raw)
        series = self.df[col].astype(float)
        factor = None
        note = ""

        if unit in ("g/cm3", "g/c3", "g/cc", "gcc", "gcm3"):
            factor = 1.0
        elif unit in ("kg/m3", "kg/m^3", "kgm3"):
            factor = 0.001
            note = "kg/m3 to g/cc"
        elif unit in ("lb/ft3", "lb/ft^3", "lbft3"):
            factor = 0.0160185
            note = "lb/ft3 to g/cc"
        else:
            med = float(np.nanmedian(series)) if series.notna().any() else np.nan
            if np.isnan(med):
                return
            if 50.0 < med < 200.0:
                factor = 0.0160185
                note = "assumed lb/ft3"
            elif med > 10.0:
                factor = 0.001
                note = "assumed kg/m3"
            else:
                factor = 1.0
                note = "assumed g/cc"
            self.warnings.append(
                f"{col} has no recognized unit; {note} inferred from data magnitude."
            )

        if factor != 1.0:
            self.df[col] = series * factor
            from_unit = unit_raw if unit_raw else "unknown"
            self.conversions.append(f"{col}: {from_unit} -> g/cc ({note})")
        else:
            if unit_raw:
                self.conversions.append(f"{col}: {unit_raw} -> g/cc (no conversion)")
            else:
                self.conversions.append(f"{col}: unknown -> g/cc ({note})")

    def compute_vsh(self, gr_min_pct=5, gr_max_pct=95):
        if self.df is None:
            return
        if "GR" not in self.df.columns:
            return

        gr = self.df["GR"].astype(float)
        if not gr.notna().any():
            return

        gr_min = float(np.nanpercentile(gr, gr_min_pct))
        gr_max = float(np.nanpercentile(gr, gr_max_pct))

        if gr_max - gr_min <= 0:
            return

        vsh = (gr - gr_min) / (gr_max - gr_min)
        self.df["VSH"] = vsh.clip(0.0, 1.0)
        self.vsh_params = (gr_min, gr_max)

    def _estimate_vs_from_vp(self, vp_m_s):
        relation = self.config.get("elastic", {}).get("vp_vs_relation", {})
        method = relation.get("method", "castagna_mudrock")

        if method == "constant_ratio":
            ratio = float(relation.get("ratio", 0.5))
            vs = vp_m_s * ratio
        else:
            a = float(relation.get("a", 0.8621))
            b = float(relation.get("b", -1.172))
            vp_km_s = vp_m_s / 1000.0
            vs_km_s = a * vp_km_s + b
            vs = vs_km_s * 1000.0

        vs = np.where(vs > 0, vs, np.nan)
        return vs

    def compute_elastic_properties(self):
        if self.df is None:
            return
        if "DT" not in self.df.columns or "RHOB" not in self.df.columns:
            self.warnings.append("DT or RHOB missing; elastic properties not computed.")
            return

        dt = self.df["DT"].astype(float)
        rhob = self.df["RHOB"].astype(float)
        vp = 1.0e6 / (dt * 3.28084)
        vp = np.where(dt > 0, vp, np.nan)
        self.df["VP_M_S"] = vp

        if "DTS" in self.df.columns:
            dts = self.df["DTS"].astype(float)
            vs = 1.0e6 / (dts * 3.28084)
            vs = np.where(dts > 0, vs, np.nan)
            self.df["VS_M_S"] = vs
        else:
            vs = self._estimate_vs_from_vp(vp)
            self.df["VS_M_S"] = vs
            self.warnings.append("No DTS curve; Vs estimated from Vp-Vs relation.")

        rho = rhob * 1000.0
        vp2 = vp * vp
        vs2 = vs * vs
        denom = 2.0 * (vp2 - vs2)
        nu = (vp2 - 2.0 * vs2) / denom
        nu = np.where((denom != 0) & (nu >= 0) & (nu <= 0.5), nu, np.nan)

        shear = rho * vs2
        e = 2.0 * shear * (1.0 + nu)

        self.df["NU_DYN"] = nu
        self.df["E_DYN_GPA"] = e / 1.0e9

    def compute_ucs(self):
        if self.df is None:
            return

        ucs_series = []
        cfg = self.config.get("ucs", {})

        if "E_DYN_GPA" in self.df.columns:
            params = cfg.get("from_e_dyn", {})
            a = float(params.get("a", 2.5))
            b = float(params.get("b", 5.0))
            ucs_e = a * self.df["E_DYN_GPA"] + b
            self.df["UCS_E"] = ucs_e
            ucs_series.append(ucs_e)

        if "RHOB" in self.df.columns:
            params = cfg.get("from_rhob", {})
            a = float(params.get("a", 90.0))
            b = float(params.get("b", -160.0))
            ucs_rhob = a * self.df["RHOB"] + b
            self.df["UCS_RHOB"] = ucs_rhob
            ucs_series.append(ucs_rhob)

        if "VSH" in self.df.columns:
            params = cfg.get("from_vsh", {})
            sand = float(params.get("sand_mpa", 80.0))
            shale = float(params.get("shale_mpa", 35.0))
            vsh = self.df["VSH"]
            ucs_vsh = sand * (1.0 - vsh) + shale * vsh
            self.df["UCS_VSH"] = ucs_vsh
            ucs_series.append(ucs_vsh)

        if not ucs_series:
            self.warnings.append("No UCS correlations could be computed.")
            return

        stack = np.vstack([s.to_numpy() for s in ucs_series])
        ucs_min = np.nanmin(stack, axis=0)
        ucs_max = np.nanmax(stack, axis=0)
        ucs_mean = np.nanmean(stack, axis=0)

        self.df["UCS_min"] = ucs_min
        self.df["UCS_max"] = ucs_max
        self.df["UCS_mean"] = ucs_mean
        self.df["UCS_uncertainty"] = (ucs_max - ucs_min) / np.where(ucs_mean == 0, np.nan, ucs_mean)

        thresholds = cfg.get("thresholds_mpa", {})
        weak_th = float(thresholds.get("weak", 25.0))
        mod_th = float(thresholds.get("moderate", 75.0))

        strength_class = np.full(len(ucs_mean), "Unknown", dtype=object)
        strength_class[ucs_mean < weak_th] = "Debil"
        strength_class[(ucs_mean >= weak_th) & (ucs_mean < mod_th)] = "Moderada"
        strength_class[ucs_mean >= mod_th] = "Competente"

        self.df["UCS_class"] = strength_class

    def _compute_pore_pressure(self, depth_m):
        cfg = self.config.get("pore_pressure", {})
        mode = cfg.get("mode", "hydrostatic")
        gradient = float(cfg.get("gradient_mpa_per_m", 0.00981))
        ref_depth = float(cfg.get("reference_depth_m", 0.0))
        ref_pressure = float(cfg.get("reference_pressure_mpa", 0.0))

        if mode == "profile":
            profile = cfg.get("profile", [])
            depths = [
                float(p.get("depth_m", 0.0))
                for p in profile
                if "depth_m" in p and "pressure_mpa" in p
            ]
            pressures = [
                float(p.get("pressure_mpa", 0.0))
                for p in profile
                if "depth_m" in p and "pressure_mpa" in p
            ]
            if len(depths) >= 2:
                order = np.argsort(depths)
                return np.interp(depth_m, np.asarray(depths)[order], np.asarray(pressures)[order])

        return ref_pressure + gradient * (depth_m - ref_depth)

    def compute_stresses(self):
        if self.df is None or "DEPTH_M" not in self.df.columns:
            return

        cfg = self.config.get("stress", {})
        depth_cfg = self.config.get("depth", {})
        if not cfg.get("enabled", False):
            self.warnings.append("Stress screening disabled by configuration.")
            return
        if depth_cfg.get("coordinate", "").upper() != "TVD" or not cfg.get(
            "assume_vertical_well", False
        ):
            self.warnings.append(
                "Stress screening skipped: TVD and an explicit vertical-well assumption are required."
            )
            return
        if not self.df["DEPTH_M"].is_monotonic_increasing:
            self.warnings.append("Stress screening skipped: depth is not monotonically increasing.")
            return

        depth_m = self.df["DEPTH_M"].astype(float)
        datum_m = float(depth_cfg.get("reference_m", 0.0))
        depth_below_datum = depth_m - datum_m
        self.df["DEPTH_REF_M"] = depth_below_datum.where(depth_below_datum >= 0)
        valid_depth = self.df["DEPTH_REF_M"].notna()
        if not valid_depth.any():
            self.warnings.append(
                "Stress screening skipped: no samples lie below the configured depth datum."
            )
            return

        if "RHOB" in self.df.columns:
            rho = (self.df["RHOB"].astype(float) * 1000.0).copy()
            rho = rho.interpolate(limit_direction="both")
            z = self.df["DEPTH_REF_M"]
            dz = z.diff()
            dz.iloc[0] = z.iloc[0]
            dz = dz.where(valid_depth, 0.0).clip(lower=0.0).fillna(0.0)
            rho_avg = (rho + rho.shift(1)) / 2.0
            rho_avg.iloc[0] = rho.iloc[0]
            sv_pa = (rho_avg * 9.80665 * dz).cumsum()
            sv_ref = float(cfg.get("vertical_stress_reference_mpa", 0.0))
            self.df["SV_MPA"] = (sv_ref + sv_pa / 1.0e6).where(valid_depth)
        else:
            self.df["SV_MPA"] = np.nan
            self.warnings.append("RHOB missing; Sv not computed.")

        pp = self._compute_pore_pressure(self.df["DEPTH_REF_M"].fillna(0.0))
        self.df["PP_MPA"] = pd.Series(pp, index=self.df.index).where(valid_depth)

        nu_default = float(self.config.get("stress", {}).get("nu_default", 0.25))
        nu = (
            self.df["NU_DYN"]
            if "NU_DYN" in self.df.columns
            else pd.Series(nu_default, index=self.df.index)
        )
        nu = nu.fillna(nu_default)

        alpha = float(cfg.get("biot_alpha", 1.0))
        sv = self.df["SV_MPA"].astype(float)

        shmin = (nu / (1.0 - nu)) * (sv - alpha * pp) + alpha * pp
        self.df["SHMIN_MPA"] = shmin

        tensile = float(cfg.get("tensile_strength_mpa", 0.0))
        fracture_proxy = shmin + tensile
        self.df["FRACTURE_PROXY_MPA"] = fracture_proxy

        with np.errstate(divide="ignore", invalid="ignore"):
            frac_grad = np.where(depth_below_datum > 0, fracture_proxy / depth_below_datum, np.nan)
        self.df["FRACTURE_PROXY_GRAD_MPA_PER_M"] = frac_grad

        margin = float(cfg.get("close_to_fracture_proxy_margin_mpa", 3.0))
        self.df["CLOSE_TO_FRACTURE_PROXY"] = (fracture_proxy - self.df["PP_MPA"]) <= margin
        self.warnings.append(
            "Stress and fracture-proxy outputs are educational screening estimates, not a wellbore-stability model."
        )

    def compute_geomechanics(self):
        self.apply_unit_conversions()
        self._apply_qc_ranges()

        vsh_cfg = self.config.get("ucs", {}).get("vsh", {})
        gr_min_pct = float(vsh_cfg.get("gr_min_pct", 5))
        gr_max_pct = float(vsh_cfg.get("gr_max_pct", 95))
        self.compute_vsh(gr_min_pct=gr_min_pct, gr_max_pct=gr_max_pct)

        self.compute_elastic_properties()
        self.compute_ucs()
        self.compute_stresses()

    def run_screening(self):
        """Run the explicitly non-operational educational screening workflow."""
        gr_curve = self.config.get("gr_curve", "GR")
        self.apply_unit_conversions()
        self._apply_qc_ranges()
        if self.config.get("smooth_curve", False):
            self.smooth_curve(gr_curve, int(self.config.get("smoothing_window", 5)))
        self.classify_lithology(gr_curve, self.config.get("lithology_rules"))
        self.compute_geomechanics()
        self.segment_mechanical_units()

    def _relative_change_mask(self, col, threshold):
        if self.df is None:
            return pd.Series(dtype=bool)
        if col not in self.df.columns:
            return pd.Series(False, index=self.df.index)
        samples = max(1, int(self.config.get("segmentation", {}).get("smoothing_samples", 1)))
        series = (
            self.df[col].astype(float).rolling(window=samples, center=True, min_periods=1).median()
        )
        prev = series.shift(1).replace(0, np.nan)
        rel = (series - prev).abs() / prev.abs()
        rel = rel.fillna(0)
        return rel > threshold

    def segment_mechanical_units(self):
        if self.df is None or self.df.empty:
            return

        n = len(self.df)
        boundary = np.zeros(n, dtype=bool)
        boundary[0] = True

        if "Lithology_code" in self.df.columns:
            boundary |= self.df["Lithology_code"].diff().fillna(0).ne(0).to_numpy()

        seg_cfg = self.config.get("segmentation", {})
        e_thr = float(seg_cfg.get("e_dyn_rel_change", 0.35))
        ucs_thr = float(seg_cfg.get("ucs_rel_change", 0.35))
        stress_thr = float(seg_cfg.get("stress_rel_change", 0.35))

        boundary |= self._relative_change_mask("E_DYN_GPA", e_thr).to_numpy()
        boundary |= self._relative_change_mask("UCS_mean", ucs_thr).to_numpy()
        boundary |= self._relative_change_mask("SHMIN_MPA", stress_thr).to_numpy()

        boundary = self._remove_thin_boundaries(boundary)
        unit_id = boundary.cumsum()
        self.df["MechUnit_id"] = unit_id
        self.df["MechUnit"] = [f"MU-{uid:03d}" for uid in unit_id]

    def _remove_thin_boundaries(self, boundary):
        """Merge consecutive units thinner than the configured physical thickness."""
        if self.df is None or "DEPTH_M" not in self.df.columns:
            return boundary
        min_thickness = float(
            self.config.get("segmentation", {}).get("min_interval_thickness_m", 0.0)
        )
        if min_thickness <= 0:
            return boundary
        cleaned = boundary.copy()
        starts = np.flatnonzero(cleaned)
        depths = self.df["DEPTH_M"].to_numpy(dtype=float)
        for pos, start in enumerate(starts[1:], start=1):
            end = starts[pos + 1] - 1 if pos + 1 < len(starts) else len(cleaned) - 1
            if (
                np.isfinite(depths[start])
                and np.isfinite(depths[end])
                and depths[end] - depths[start] < min_thickness
            ):
                cleaned[start] = False
        cleaned[0] = True
        return cleaned

    def _series_stats(self, series):
        s = series.dropna()
        if s.empty:
            return None
        return float(s.min()), float(s.mean()), float(s.max())

    def _mask_to_intervals(self, depth, mask, min_thickness_m=0.0):
        intervals = []
        in_interval = False
        start = None
        prev = None
        for d, m in zip(depth, mask):
            if m and not in_interval:
                start = d
                in_interval = True
            if not m and in_interval:
                if prev - start >= min_thickness_m:
                    intervals.append((start, prev))
                in_interval = False
            prev = d
        if in_interval and start is not None and prev - start >= min_thickness_m:
            intervals.append((start, prev))
        return intervals

    def _format_intervals(self, intervals, unit_label):
        lines = []
        for start, end in intervals:
            if start is None or end is None:
                continue
            lines.append(f"- {start:.1f}-{end:.1f} {unit_label}")
        return lines

    def generate_report_text(self):
        if self.df is None or self.df.empty:
            return f"Report not generated for {self.well_name}: no data."

        depth = self.df["DEPTH"].astype(float) if "DEPTH" in self.df.columns else None
        depth_unit = self.depth_unit_label or "m"
        depth_min = float(depth.min()) if depth is not None else np.nan
        depth_max = float(depth.max()) if depth is not None else np.nan

        lines = []
        lines.append(f"EDUCATIONAL GEOMECHANICS SCREENING REPORT - {self.well_name}")
        lines.append(f"File: {os.path.basename(self.filepath)}")
        lines.append(
            "Status: illustrative prototype; not validated for drilling, fracturing, or CCS decisions."
        )
        if depth is not None:
            lines.append(f"Depth range: {depth_min:.1f}-{depth_max:.1f} {depth_unit}")
        lines.append("")

        def yn(col):
            return "Yes" if col in self.df.columns else "No"

        lines.append("1. Available data")
        lines.append(f"- GR: {yn('GR')}")
        lines.append(f"- DT: {yn('DT')}")
        lines.append(f"- DTS: {yn('DTS')}")
        lines.append(f"- RHOB: {yn('RHOB')}")
        lines.append(f"- NPHI: {yn('NPHI')}")
        lines.append(f"- CALI: {yn('CALI')}")
        lines.append("")

        lines.append("2. Unit conversions, QC, and assumptions")
        if self.conversions:
            lines.extend([f"- {c}" for c in self.conversions])
        else:
            lines.append("- None")

        pp_cfg = self.config.get("pore_pressure", {})
        pp_mode = pp_cfg.get("mode", "hydrostatic")
        pp_grad = float(pp_cfg.get("gradient_mpa_per_m", 0.00981))
        lines.append(f"- Pore pressure model: {pp_mode}, gradient {pp_grad:.5f} MPa/m")
        depth_cfg = self.config.get("depth", {})
        lines.append(
            f"- Stress depth basis: {depth_cfg.get('coordinate', 'unknown')} relative to {depth_cfg.get('reference_m', 0.0)} m datum"
        )
        lines.append(
            "- Lithology and UCS are illustrative log-based screening proxies; they are not laboratory-calibrated facies or strength measurements."
        )

        if self.vsh_params:
            lines.append(
                f"- Vsh from GR percentiles: GRmin={self.vsh_params[0]:.1f}, GRmax={self.vsh_params[1]:.1f}"
            )

        if self.warnings:
            lines.append("- Warnings:")
            for w in self.warnings:
                lines.append(f"- {w}")
        lines.append("")

        lines.append("3. Elastic properties")
        if "E_DYN_GPA" in self.df.columns:
            stats = self._series_stats(self.df["E_DYN_GPA"])
            if stats:
                lines.append(
                    f"- E_dyn (GPa) min/mean/max: {stats[0]:.2f} / {stats[1]:.2f} / {stats[2]:.2f}"
                )
        else:
            lines.append("- E_dyn not computed")

        if "NU_DYN" in self.df.columns:
            stats = self._series_stats(self.df["NU_DYN"])
            if stats:
                lines.append(
                    f"- nu_dyn min/mean/max: {stats[0]:.2f} / {stats[1]:.2f} / {stats[2]:.2f}"
                )
        else:
            lines.append("- nu_dyn not computed")
        lines.append("")

        lines.append("4. Rock strength screening proxy (UCS)")
        if "UCS_mean" in self.df.columns:
            stats = self._series_stats(self.df["UCS_mean"])
            if stats:
                lines.append(
                    f"- UCS mean (MPa) min/mean/max: {stats[0]:.1f} / {stats[1]:.1f} / {stats[2]:.1f}"
                )
            if "UCS_uncertainty" in self.df.columns:
                unc = self._series_stats(self.df["UCS_uncertainty"])
                if unc:
                    lines.append(
                        f"- UCS uncertainty (range/mean) min/mean/max: {unc[0]:.2f} / {unc[1]:.2f} / {unc[2]:.2f}"
                    )
        else:
            lines.append("- UCS not computed")
        lines.append("")

        lines.append("5. In-situ stress and pore-pressure screening")
        if "SV_MPA" in self.df.columns:
            stats = self._series_stats(self.df["SV_MPA"])
            if stats:
                lines.append(
                    f"- Sv (MPa) min/mean/max: {stats[0]:.1f} / {stats[1]:.1f} / {stats[2]:.1f}"
                )
        if "SHMIN_MPA" in self.df.columns:
            stats = self._series_stats(self.df["SHMIN_MPA"])
            if stats:
                lines.append(
                    f"- Shmin (MPa) min/mean/max: {stats[0]:.1f} / {stats[1]:.1f} / {stats[2]:.1f}"
                )
        if "PP_MPA" in self.df.columns:
            stats = self._series_stats(self.df["PP_MPA"])
            if stats:
                lines.append(
                    f"- Pp (MPa) min/mean/max: {stats[0]:.1f} / {stats[1]:.1f} / {stats[2]:.1f}"
                )
        lines.append("")

        lines.append("6. Weak intervals")
        if "UCS_class" in self.df.columns and depth is not None:
            weak_mask = self.df["UCS_class"] == "Debil"
            intervals = self._mask_to_intervals(depth, weak_mask)
            if intervals:
                lines.extend(self._format_intervals(intervals, depth_unit))
            else:
                lines.append("- None detected")
        else:
            lines.append("- Not evaluated")
        lines.append("")

        lines.append("7. High stress-gradient contrast intervals (screening)")
        if "SHMIN_MPA" in self.df.columns and depth is not None:
            threshold = float(
                self.config.get("stress", {}).get("stress_contrast_threshold_mpa_per_m", 0.01)
            )
            samples = max(1, int(self.config.get("segmentation", {}).get("smoothing_samples", 1)))
            shmin_smoothed = (
                self.df["SHMIN_MPA"].rolling(window=samples, center=True, min_periods=1).median()
            )
            grad = shmin_smoothed.diff() / self.df["DEPTH_M"].diff()
            contrast = grad.abs() > threshold
            intervals = self._mask_to_intervals(depth, contrast.fillna(False))
            if intervals:
                lines.extend(self._format_intervals(intervals, depth_unit))
            else:
                lines.append("- None detected")
        else:
            lines.append("- Not evaluated")
        lines.append("")

        lines.append("8. Fracture-pressure proxy proximity (screening)")
        if "CLOSE_TO_FRACTURE_PROXY" in self.df.columns and depth is not None:
            close_mask = self.df["CLOSE_TO_FRACTURE_PROXY"].fillna(False)
            intervals = self._mask_to_intervals(depth, close_mask)
            if intervals:
                lines.append("- Intervals close to the configured fracture-pressure proxy margin:")
                lines.extend(self._format_intervals(intervals, depth_unit))
                lines.append(
                    "- This is not a prediction of fracture initiation or wellbore stability."
                )
            else:
                lines.append("- No intervals close to the fracture-pressure proxy margin detected.")
        else:
            lines.append("- Fracture proximity not evaluated")
        lines.append("")

        lines.append("9. Scope and required validation")
        lines.append(
            "- Do not use these outputs for drilling, fracturing, injection, CCS containment, or safety decisions."
        )
        lines.append(
            "- Validate against depth datum, trajectory, caliper/QC, core tests, pressure tests, leak-off/mini-frac data, and local stress calibration."
        )
        lines.append(
            "- Cite and calibrate every empirical relationship for the formation under study."
        )

        return "\n".join(lines)

    def save_geomech_csv(self, output_dir):
        if self.df is None or self.df.empty:
            return

        os.makedirs(output_dir, exist_ok=True)
        output_path = os.path.join(output_dir, f"{self.well_name}_geomech.csv")

        preferred_cols = [
            "DEPTH",
            "DEPTH_M",
            "DEPTH_REF_M",
            "GR",
            "CALI",
            "RHOB",
            "DT",
            "DTS",
            "NPHI",
            "VSH",
            "VP_M_S",
            "VS_M_S",
            "E_DYN_GPA",
            "NU_DYN",
            "UCS_min",
            "UCS_max",
            "UCS_mean",
            "UCS_uncertainty",
            "UCS_class",
            "SV_MPA",
            "SHMIN_MPA",
            "PP_MPA",
            "FRACTURE_PROXY_MPA",
            "FRACTURE_PROXY_GRAD_MPA_PER_M",
            "CLOSE_TO_FRACTURE_PROXY",
            "Lithology",
            "Lithology_code",
            "MechUnit",
            "MechUnit_id",
        ]

        cols_to_save = [col for col in preferred_cols if col in self.df.columns]
        if not cols_to_save:
            return

        self.df[cols_to_save].to_csv(output_path, index=False)
        print(f"Saved geomechanics CSV: {output_path}")

    def get_data(self):
        return self.df
