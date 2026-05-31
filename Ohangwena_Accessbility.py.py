


import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import threading
import os
import sys

# ── dependency check ──────────────────────────────────────────────────────────
MISSING = []
try:
    import geopandas as gpd
except ImportError:
    MISSING.append("geopandas")
try:
    import matplotlib
    matplotlib.use("TkAgg")
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
    from matplotlib.patches import Patch
    from matplotlib.lines import Line2D
except ImportError:
    MISSING.append("matplotlib")
try:
    from shapely.geometry import Point
    from shapely.ops import nearest_points
except ImportError:
    MISSING.append("shapely")
try:
    import pandas as pd
except ImportError:
    MISSING.append("pandas")
try:
    import numpy as np
except ImportError:
    MISSING.append("numpy")

if MISSING:
    root = tk.Tk()
    root.withdraw()
    messagebox.showerror(
        "Missing Dependencies",
        f"Please install the following packages first:\n\n"
        f"  pip install {' '.join(MISSING)}\n\n"
        "Then relaunch the application."
    )
    sys.exit(1)


# ── colour palette ─────────────────────────────────────────────────────────────
BG          = "#0D1B2A"   # dark navy
PANEL       = "#1B2D40"   # sidebar
CARD        = "#162233"   # card bg
ACCENT      = "#00B4D8"   # cyan
ACCENT2     = "#48CAE4"
SUCCESS     = "#52B788"
WARNING     = "#F4A261"
DANGER      = "#E76F51"
TEXT        = "#E8F4F8"
SUBTEXT     = "#8BAFC2"
BORDER      = "#2C4A62"

ACCESS_COLORS = {
    "Good"     : SUCCESS,
    "Moderate" : WARNING,
    "Poor"     : DANGER,
}

# thresholds in kilometres
GOOD_KM     = 5
MODERATE_KM = 15


# ══════════════════════════════════════════════════════════════════════════════
class HealthAccessApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Health Accessibility & Coverage Gap Analysis — Ohangwena Region")
        self.geometry("1400x860")
        self.minsize(1100, 720)
        self.configure(bg=BG)

        # state
        self.layers   = {}          # name → GeoDataFrame
        self.analysis = None        # results GeoDataFrame
        self.status_var = tk.StringVar(value="Ready — load shapefiles to begin.")

        self._build_ui()
        self._apply_styles()

    # ── UI construction ────────────────────────────────────────────────────────
    def _build_ui(self):
        # title bar
        hdr = tk.Frame(self, bg=PANEL, height=54)
        hdr.pack(fill="x", side="top")
        hdr.pack_propagate(False)
        tk.Label(hdr, text="⚕  Health Accessibility & Coverage Gap Analysis",
                 font=("Georgia", 15, "bold"), bg=PANEL, fg=ACCENT).pack(side="left", padx=18, pady=10)
        tk.Label(hdr, text="Ohangwena Region  •  GIP711S",
                 font=("Courier", 10), bg=PANEL, fg=SUBTEXT).pack(side="right", padx=18)

        # main body
        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True)

        # ── left sidebar ──────────────────────────────────────────────────────
        sidebar = tk.Frame(body, bg=PANEL, width=300)
        sidebar.pack(side="left", fill="y", padx=(0, 1))
        sidebar.pack_propagate(False)

        self._section(sidebar, "📂  Load Data Layers")
        self._load_btn(sidebar, "Villages / Settlements",    "villages",   "🏘")
        self._load_btn(sidebar, "Health Facilities",         "facilities", "🏥")
        self._load_btn(sidebar, "Road Network (optional)",   "roads",      "🛣")
        self._load_btn(sidebar, "Administrative Boundary",   "boundary",   "🗺")

        ttk.Separator(sidebar, orient="horizontal").pack(fill="x", padx=14, pady=10)

        self._section(sidebar, "⚙  Analysis Settings")
        # thresholds
        thresh_frame = tk.Frame(sidebar, bg=PANEL)
        thresh_frame.pack(fill="x", padx=14, pady=4)

        self._thresh_row(thresh_frame, "Good access  (≤ km):", "good_km",     GOOD_KM)
        self._thresh_row(thresh_frame, "Moderate     (≤ km):", "moderate_km", MODERATE_KM)

        ttk.Separator(sidebar, orient="horizontal").pack(fill="x", padx=14, pady=10)

        run_btn = tk.Button(sidebar, text="▶  Run Analysis",
                            command=self._run_analysis,
                            font=("Helvetica", 11, "bold"),
                            bg=ACCENT, fg=BG, activebackground=ACCENT2,
                            relief="flat", cursor="hand2", pady=9)
        run_btn.pack(fill="x", padx=14, pady=4)

        exp_btn = tk.Button(sidebar, text="💾  Export Results",
                            command=self._export,
                            font=("Helvetica", 10),
                            bg=CARD, fg=TEXT, activebackground=BORDER,
                            relief="flat", cursor="hand2", pady=7)
        exp_btn.pack(fill="x", padx=14, pady=4)

        ttk.Separator(sidebar, orient="horizontal").pack(fill="x", padx=14, pady=10)
        self._section(sidebar, "📊  Summary")
        self.summary_frame = tk.Frame(sidebar, bg=PANEL)
        self.summary_frame.pack(fill="x", padx=14)
        self._reset_summary()

        # ── right canvas area ─────────────────────────────────────────────────
        right = tk.Frame(body, bg=BG)
        right.pack(side="left", fill="both", expand=True)

        # map figure
        self.fig, self.ax = plt.subplots(figsize=(10, 7))
        self.fig.patch.set_facecolor("#0D1B2A")
        self.ax.set_facecolor("#111E2C")
        self.ax.tick_params(colors=SUBTEXT, labelsize=8)
        for spine in self.ax.spines.values():
            spine.set_edgecolor(BORDER)
        self.ax.set_title("Map Canvas — load layers to visualise",
                          color=SUBTEXT, fontsize=10, pad=8)

        self.canvas_widget = FigureCanvasTkAgg(self.fig, master=right)
        self.canvas_widget.draw()
        self.canvas_widget.get_tk_widget().pack(fill="both", expand=True, padx=8, pady=8)

        toolbar_frame = tk.Frame(right, bg=BG)
        toolbar_frame.pack(fill="x", padx=8)
        toolbar = NavigationToolbar2Tk(self.canvas_widget, toolbar_frame)
        toolbar.config(bg=BG)
        toolbar.update()

        # status bar
        status_bar = tk.Frame(self, bg=CARD, height=26)
        status_bar.pack(fill="x", side="bottom")
        status_bar.pack_propagate(False)
        tk.Label(status_bar, textvariable=self.status_var,
                 font=("Courier", 9), bg=CARD, fg=SUBTEXT, anchor="w").pack(side="left", padx=10)

    def _section(self, parent, text):
        tk.Label(parent, text=text, font=("Helvetica", 10, "bold"),
                 bg=PANEL, fg=ACCENT).pack(anchor="w", padx=14, pady=(12, 4))

    def _load_btn(self, parent, label, key, icon):
        row = tk.Frame(parent, bg=PANEL)
        row.pack(fill="x", padx=14, pady=2)
        tk.Label(row, text=f"{icon}  {label}", font=("Helvetica", 9),
                 bg=PANEL, fg=TEXT, width=26, anchor="w").pack(side="left")
        self.__dict__[f"ind_{key}"] = tk.Label(row, text="●", font=("Helvetica", 12),
                                                bg=PANEL, fg=BORDER)
        self.__dict__[f"ind_{key}"].pack(side="right")
        btn = tk.Button(row, text="Load", font=("Helvetica", 8),
                        bg=CARD, fg=TEXT, activebackground=BORDER,
                        relief="flat", cursor="hand2", padx=6,
                        command=lambda k=key: self._load_shapefile(k))
        btn.pack(side="right", padx=4)

    def _thresh_row(self, parent, label, attr, default):
        row = tk.Frame(parent, bg=PANEL)
        row.pack(fill="x", pady=2)
        tk.Label(row, text=label, font=("Helvetica", 8), bg=PANEL, fg=SUBTEXT,
                 width=22, anchor="w").pack(side="left")
        var = tk.DoubleVar(value=default)
        setattr(self, attr, var)
        tk.Spinbox(row, from_=1, to=100, textvariable=var,
                   font=("Helvetica", 9), width=5, bg=CARD, fg=TEXT,
                   buttonbackground=CARD, relief="flat").pack(side="right")

    def _reset_summary(self):
        for w in self.summary_frame.winfo_children():
            w.destroy()
        for label, color in [("Good access", SUCCESS),
                              ("Moderate access", WARNING),
                              ("Poor access", DANGER),
                              ("Total villages", ACCENT)]:
            row = tk.Frame(self.summary_frame, bg=PANEL)
            row.pack(fill="x", pady=1)
            tk.Label(row, text=label, font=("Helvetica", 9),
                     bg=PANEL, fg=SUBTEXT, width=18, anchor="w").pack(side="left")
            lbl = tk.Label(row, text="—", font=("Helvetica", 9, "bold"),
                           bg=PANEL, fg=color)
            lbl.pack(side="right")
            safe_key = label.replace(" ", "_")
            self.__dict__[f"sum_{safe_key}"] = lbl

    def _apply_styles(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TSeparator", background=BORDER)

    # ── data loading ───────────────────────────────────────────────────────────
    def _load_shapefile(self, key):
        path = filedialog.askopenfilename(
            title=f"Select shapefile for: {key}",
            filetypes=[("Shapefile", "*.shp"), ("All files", "*.*")]
        )
        if not path:
            return
        try:
            gdf = gpd.read_file(path)
            # reproject to WGS84 for consistency
            if gdf.crs is None:
                messagebox.showwarning("No CRS",
                    f"The shapefile for '{key}' has no CRS defined.\n"
                    "It will be assumed WGS84 (EPSG:4326).")
                gdf = gdf.set_crs("EPSG:4326")
            else:
                gdf = gdf.to_crs("EPSG:4326")
            self.layers[key] = gdf
            self.__dict__[f"ind_{key}"].config(fg=SUCCESS)
            self._set_status(f"✔  Loaded '{key}': {len(gdf)} features  ←  {os.path.basename(path)}")
            self._draw_map()
        except Exception as e:
            messagebox.showerror("Load Error", f"Could not load shapefile:\n{e}")

    # ── map drawing ────────────────────────────────────────────────────────────
    def _draw_map(self, results_gdf=None):
        self.ax.clear()
        self.ax.set_facecolor("#111E2C")
        self.ax.tick_params(colors=SUBTEXT, labelsize=8)
        for spine in self.ax.spines.values():
            spine.set_edgecolor(BORDER)

        plotted_any = False
        legend_handles = []

        if "boundary" in self.layers:
            self.layers["boundary"].boundary.plot(
                ax=self.ax, color=BORDER, linewidth=1.2, linestyle="--")
            plotted_any = True

        if "roads" in self.layers:
            self.layers["roads"].plot(ax=self.ax, color="#2C4A62", linewidth=0.7, alpha=0.8)
            legend_handles.append(Line2D([0], [0], color="#2C4A62", linewidth=1.5, label="Roads"))
            plotted_any = True

        if results_gdf is not None:
            for cat, color in ACCESS_COLORS.items():
                sub = results_gdf[results_gdf["access_level"] == cat]
                if not sub.empty:
                    sub.plot(ax=self.ax, color=color, markersize=40,
                             marker="o", alpha=0.85, zorder=4)
                    legend_handles.append(Patch(facecolor=color, label=f"Villages — {cat} access"))
            plotted_any = True
        elif "villages" in self.layers:
            self.layers["villages"].plot(ax=self.ax, color=ACCENT2, markersize=30,
                                         marker="o", alpha=0.75, zorder=4)
            legend_handles.append(Patch(facecolor=ACCENT2, label="Villages"))
            plotted_any = True

        if "facilities" in self.layers:
            self.layers["facilities"].plot(ax=self.ax, color="#FF6B6B", markersize=80,
                                            marker="P", alpha=1.0, zorder=5)
            legend_handles.append(Line2D([0], [0], marker="P", color="w",
                                          markerfacecolor="#FF6B6B", markersize=10,
                                          label="Health Facilities"))
            plotted_any = True

        if legend_handles:
            legend = self.ax.legend(handles=legend_handles, loc="lower left",
                                     facecolor=PANEL, edgecolor=BORDER,
                                     labelcolor=TEXT, fontsize=8, framealpha=0.9)

        title = "Health Accessibility Map — Ohangwena Region" if plotted_any else \
                "Map Canvas — load layers to visualise"
        self.ax.set_title(title, color=TEXT, fontsize=10, pad=8)
        self.ax.set_xlabel("Longitude", color=SUBTEXT, fontsize=8)
        self.ax.set_ylabel("Latitude",  color=SUBTEXT, fontsize=8)
        self.fig.tight_layout()
        self.canvas_widget.draw()

    # ── analysis ───────────────────────────────────────────────────────────────
    def _run_analysis(self):
        if "villages" not in self.layers:
            messagebox.showwarning("Missing Data", "Please load the Villages shapefile first.")
            return
        if "facilities" not in self.layers:
            messagebox.showwarning("Missing Data", "Please load the Health Facilities shapefile first.")
            return

        self._set_status("  Running accessibility analysis…")
        self.update_idletasks()

        def _worker():
            try:
                result = self._compute_accessibility()
                self.analysis = result
                self.after(0, lambda: self._on_analysis_done(result))
            except Exception as e:
                self.after(0, lambda err=e: messagebox.showerror("Analysis Error", str(err)))
                self.after(0, lambda: self._set_status("❌  Analysis failed."))

        threading.Thread(target=_worker, daemon=True).start()

    def _compute_accessibility(self):
        villages    = self.layers["villages"].copy()
        facilities  = self.layers["facilities"].copy()

        # project to metric CRS for distance (UTM zone 33S covers Namibia)
        UTM = "EPSG:32733"
        v_proj = villages.to_crs(UTM)
        f_proj = facilities.to_crs(UTM)

        good_km     = self.good_km.get()
        moderate_km = self.moderate_km.get()

        distances_km = []
        nearest_names = []

        fac_geoms = f_proj.geometry.values

        # use the known facility name column
        name_col = "facility_n" if "facility_n" in facilities.columns else None

        for geom in v_proj.geometry:
            if geom is None or geom.is_empty:
                distances_km.append(np.nan)
                nearest_names.append("Unknown")
                continue
            dists = [geom.distance(fg) / 1000 for fg in fac_geoms]  # metres → km
            min_idx = int(np.argmin(dists))
            distances_km.append(round(dists[min_idx], 3))
            if name_col:
                nearest_names.append(str(facilities.iloc[min_idx][name_col]))
            else:
                nearest_names.append(f"Facility_{min_idx + 1}")

        villages["dist_km"]         = distances_km
        villages["nearest_facility"] = nearest_names

        def classify(d):
            if pd.isna(d):        return "Unknown"
            if d <= good_km:      return "Good"
            if d <= moderate_km:  return "Moderate"
            return "Poor"

        villages["access_level"] = villages["dist_km"].apply(classify)
        return villages

    def _on_analysis_done(self, result):
        counts = result["access_level"].value_counts()

        for cat, attr in [("Good", "sum_Good_access"),
                          ("Moderate", "sum_Moderate_access"),
                          ("Poor", "sum_Poor_access")]:
            val = counts.get(cat, 0)
            self.__dict__[attr].config(text=str(val))
        self.__dict__["sum_Total_villages"].config(text=str(len(result)))

        self._draw_map(results_gdf=result)
        self._set_status(
            f"✔  Analysis complete — "
            f"Good: {counts.get('Good',0)}  |  "
            f"Moderate: {counts.get('Moderate',0)}  |  "
            f"Poor: {counts.get('Poor',0)}"
        )

    # ── export ─────────────────────────────────────────────────────────────────
    def _export(self):
        if self.analysis is None:
            messagebox.showwarning("No Results", "Run the analysis first before exporting.")
            return

        out_dir = filedialog.askdirectory(title="Select output folder")
        if not out_dir:
            return

        try:
            # CSV report
            csv_path = os.path.join(out_dir, "accessibility_report.csv")
            export_df = self.analysis.drop(columns="geometry", errors="ignore")
            export_df.to_csv(csv_path, index=False)

            # Map PNG
            map_path = os.path.join(out_dir, "accessibility_map.png")
            self.fig.savefig(map_path, dpi=200, bbox_inches="tight",
                             facecolor=self.fig.get_facecolor())

            # Shapefile
            shp_path = os.path.join(out_dir, "accessibility_results.shp")
            self.analysis.to_file(shp_path)

            messagebox.showinfo("Export Complete",
                f"Files saved to:\n{out_dir}\n\n"
                "• accessibility_report.csv\n"
                "• accessibility_map.png\n"
                "• accessibility_results.shp")
            self._set_status(f"✔  Exported results to: {out_dir}")

        except Exception as e:
            messagebox.showerror("Export Error", str(e))

    # ── helpers ────────────────────────────────────────────────────────────────
    def _set_status(self, msg):
        self.status_var.set(msg)
        self.update_idletasks()


# ══════════════════════════════════════════════════════════════════════════════
if __name__ == "__main__":
    app = HealthAccessApp()
    app.mainloop()