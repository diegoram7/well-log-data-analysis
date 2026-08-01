import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib import gridspec
from matplotlib.backends.backend_pdf import PdfPages


class VisualizerV2:
    def __init__(self):
        pass

    def plot_geomech_log(self, well_log_obj, output_dir, lithology_rules=None):
        df = well_log_obj.get_data()
        if df is None or df.empty:
            return

        depth_col = "DEPTH"
        if depth_col not in df.columns:
            for col in df.columns:
                if str(col).upper() in ("DEPTH", "DEPT"):
                    depth_col = col
                    break

        if depth_col not in df.columns:
            print(f"Skipping plot for {well_log_obj.well_name}: No DEPTH column found.")
            return

        depth = df[depth_col].astype(float)
        depth_unit = well_log_obj.depth_unit_label or "m"

        plt.figure(figsize=(18, 40))
        gs = gridspec.GridSpec(1, 5, width_ratios=[1.2, 0.5, 1.1, 1.1, 1.3], wspace=0.2)

        # Track 1: QC (GR + CALI)
        ax1 = plt.subplot(gs[0])
        has_gr = "GR" in df.columns
        has_cali = "CALI" in df.columns

        if has_gr:
            ax1.plot(df["GR"], depth, color="black", lw=0.6, label="GR")
            ax1.set_xlim(0, 150)
        else:
            ax1.text(0.5, 0.5, "Missing GR", transform=ax1.transAxes, ha="center", va="center")

        if has_cali:
            ax1b = ax1.twiny()
            ax1b.plot(df["CALI"], depth, color="tab:blue", lw=0.6, label="CALI")
            ax1b.set_xlabel("Caliper")
            ax1b.xaxis.set_label_position("top")
            ax1b.xaxis.tick_top()

        ax1.set_ylim(depth.max(), depth.min())
        ax1.set_xlabel("Gamma Ray (API)")
        ax1.set_ylabel(f"Depth ({depth_unit})")
        ax1.set_title("QC", y=1.02)
        ax1.grid(True, linestyle="--", linewidth=0.5)

        # Track 2: Illustrative GR classification + mechanical screening units
        ax2 = plt.subplot(gs[1], sharey=ax1)
        if lithology_rules and "Lithology" in df.columns:
            for name, params in lithology_rules.items():
                color = params.get("color", "gray")
                mask = df["Lithology"] == name
                ax2.fill_betweenx(depth, 0, 1, where=mask, color=color, label=name)
        else:
            ax2.text(
                0.5, 0.5, "Missing lithology", transform=ax2.transAxes, ha="center", va="center"
            )

        if "MechUnit_id" in df.columns:
            changes = df["MechUnit_id"].diff().fillna(0).ne(0)
            for y in depth[changes]:
                ax2.axhline(y, color="k", lw=0.4, alpha=0.5)

        ax2.set_xlim(0, 1)
        ax2.set_xticks([])
        ax2.set_title("GR screening", y=1.02)
        handles, labels = ax2.get_legend_handles_labels()
        if handles:
            by_label = dict(zip(labels, handles))
            ax2.legend(by_label.values(), by_label.keys(), loc="upper right")
        plt.setp(ax2.get_yticklabels(), visible=False)

        # Track 3: Elastic properties
        ax3 = plt.subplot(gs[2], sharey=ax1)
        has_e = "E_DYN_GPA" in df.columns
        has_nu = "NU_DYN" in df.columns

        if has_e:
            ax3.plot(df["E_DYN_GPA"], depth, color="tab:green", lw=0.8, label="E_dyn")
            vals = df["E_DYN_GPA"].to_numpy()
            if np.isfinite(vals).any():
                e_max = np.nanpercentile(vals, 95)
                ax3.set_xlim(0, max(10, float(e_max) * 1.2))
        else:
            ax3.text(0.5, 0.5, "Missing E_dyn", transform=ax3.transAxes, ha="center", va="center")

        if has_nu:
            ax3b = ax3.twiny()
            ax3b.plot(df["NU_DYN"], depth, color="tab:purple", lw=0.8, label="nu_dyn")
            ax3b.set_xlabel("nu_dyn")
            ax3b.xaxis.set_label_position("top")
            ax3b.xaxis.tick_top()
            ax3b.set_xlim(0.0, 0.5)

        ax3.set_xlabel("E_dyn (GPa)")
        ax3.set_title("Elastic", y=1.02)
        ax3.grid(True, linestyle="--", linewidth=0.5)
        plt.setp(ax3.get_yticklabels(), visible=False)

        # Track 4: illustrative strength proxy (UCS)
        ax4 = plt.subplot(gs[3], sharey=ax1)
        if "UCS_min" in df.columns and "UCS_max" in df.columns:
            ax4.fill_betweenx(
                depth,
                df["UCS_min"],
                df["UCS_max"],
                color="lightcoral",
                alpha=0.4,
                label="UCS range",
            )
        if "UCS_mean" in df.columns:
            ax4.plot(df["UCS_mean"], depth, color="red", lw=0.8, label="UCS mean")
            vals = df["UCS_mean"].to_numpy()
            if np.isfinite(vals).any():
                ucs_max = np.nanpercentile(vals, 95)
                ax4.set_xlim(0, max(50, float(ucs_max) * 1.2))
        else:
            ax4.text(0.5, 0.5, "Missing UCS", transform=ax4.transAxes, ha="center", va="center")

        ax4.set_xlabel("UCS proxy (MPa)")
        ax4.set_title("Strength screening", y=1.02)
        ax4.grid(True, linestyle="--", linewidth=0.5)
        plt.setp(ax4.get_yticklabels(), visible=False)

        # Track 5: In-situ stress
        ax5 = plt.subplot(gs[4], sharey=ax1)
        if "SV_MPA" in df.columns:
            ax5.plot(df["SV_MPA"], depth, color="black", lw=0.8, label="Sv")
        if "SHMIN_MPA" in df.columns:
            ax5.plot(df["SHMIN_MPA"], depth, color="tab:orange", lw=0.8, label="Shmin")
        if "PP_MPA" in df.columns:
            ax5.plot(df["PP_MPA"], depth, color="tab:blue", lw=0.8, label="Pp")
        if "FRACTURE_PROXY_MPA" in df.columns:
            ax5.plot(
                df["FRACTURE_PROXY_MPA"], depth, color="tab:red", lw=0.6, label="fracture proxy"
            )

        if "CLOSE_TO_FRACTURE_PROXY" in df.columns:
            mask = df["CLOSE_TO_FRACTURE_PROXY"].fillna(False)
            if mask.any():
                ax5.fill_betweenx(
                    depth,
                    0,
                    1,
                    where=mask,
                    transform=ax5.get_yaxis_transform(),
                    color="red",
                    alpha=0.1,
                )

        ax5b = ax5.twiny()
        if "FRACTURE_PROXY_GRAD_MPA_PER_M" in df.columns:
            ax5b.plot(df["FRACTURE_PROXY_GRAD_MPA_PER_M"], depth, color="tab:red", lw=0.6)
            ax5b.set_xlabel("Fracture proxy grad (MPa/m)")
            ax5b.xaxis.set_label_position("top")
            ax5b.xaxis.tick_top()

        ax5.set_xlabel("Stress / Pressure (MPa)")
        ax5.set_title("Stress screening", y=1.02)
        ax5.grid(True, linestyle="--", linewidth=0.5)
        ax5.legend(loc="upper right")
        plt.setp(ax5.get_yticklabels(), visible=False)

        os.makedirs(output_dir, exist_ok=True)
        pdf_path = os.path.join(output_dir, f"{well_log_obj.well_name}_Geomech_Composite.pdf")
        plt.savefig(pdf_path, bbox_inches="tight")
        plt.close()
        print(f"Generated educational screening composite: {pdf_path}")

    def save_report(self, report_text, output_dir, well_name):
        os.makedirs(output_dir, exist_ok=True)
        txt_path = os.path.join(output_dir, f"{well_name}_Geomech_Report.txt")
        with open(txt_path, "w", encoding="utf-8") as file:
            file.write(report_text)

        pdf_path = os.path.join(output_dir, f"{well_name}_Geomech_Report.pdf")
        lines = report_text.splitlines()
        lines_per_page = 55

        with PdfPages(pdf_path) as pdf:
            for start in range(0, len(lines), lines_per_page):
                fig = plt.figure(figsize=(8.27, 11.69))
                text = "\n".join(lines[start : start + lines_per_page])
                fig.text(0.03, 0.97, text, ha="left", va="top", family="monospace", fontsize=9)
                plt.axis("off")
                pdf.savefig(fig, bbox_inches="tight")
                plt.close(fig)

        print(f"Generated report: {txt_path} and {pdf_path}")
