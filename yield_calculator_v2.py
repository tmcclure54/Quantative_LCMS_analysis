# Industrial-grade Batch Yield App using ttkbootstrap (falls back to Tkinter)
# Ready-to-run script: CSV preview, robust LCMS parsing, IS correction, profiles, and visualization

import os
import re
import json
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns

# UI imports (prefer ttkbootstrap for industrial styling)
try:
    import ttkbootstrap as tb
    from ttkbootstrap.constants import *
    from ttkbootstrap.dialogs import Messagebox
    TKLIB = 'ttkbootstrap'
except Exception:
    import tkinter as tb  # shim name
    from tkinter import ttk
    from tkinter import filedialog, messagebox
    TKLIB = 'tk'

# Fallbacks when ttkbootstrap isn't available
if TKLIB == 'tk':
    import tkinter as tk
    from tkinter import filedialog, messagebox
else:
    import tkinter as tk
    from tkinter import filedialog
    Messagebox = Messagebox


class BatchYieldApp:
    def __init__(self, root):
        self.root = root
        self.root.title("HTE LCMS Yield Estimator")
        try:
            self.root.iconbitmap(default='')
        except Exception:
            pass

        # State
        self.calibration_data = None
        self.file_paths = []
        self.selected_folder = None
        self.rt_tolerance = tk.DoubleVar(value=0.20)

        # Defaults
        self.product_rt = tk.StringVar(value="7.6")
        self.is_rt = tk.StringVar(value="0.6")
        self.area_col = tk.StringVar(value="3")  # 1-based; your 3-col files use col 3 for area
        self.theoretical_conc = tk.StringVar(value="50")
        self.conversion_mode = tk.BooleanVar(value=False)

        # IS settings
        self.is_choice = tk.StringVar(value="Caffeine (194.19 g/mol)")
        self.custom_mw = tk.StringVar(value="")

        self.cal_is_mg = tk.StringVar(value="3.2")
        self.cal_is_mL = tk.StringVar(value="10")
        self.samp_is_mg = tk.StringVar(value="3.3")
        self.samp_is_mL = tk.StringVar(value="10")

        self.cal_ali_uL = tk.StringVar(value="100")
        self.cal_vial_uL = tk.StringVar(value="500")
        self.samp_ali_uL = tk.StringVar(value="100")
        self.samp_vial_uL = tk.StringVar(value="500")

        # IS library
        self.is_mw_options = {
            "Caffeine (194.19 g/mol)": 194.19,
            "Acetaminophen (151.16 g/mol)": 151.16,
            "Carbamazepine (236.27 g/mol)": 236.27,
            "Propranolol (259.34 g/mol)": 259.34,
            "Theophylline (180.16 g/mol)": 180.16,
            "Warfarin (308.33 g/mol)": 308.33,
            "Antipyrine (188.23 g/mol)": 188.23,
            "Sulfamethazine (278.33 g/mol)": 278.33,
            "Acetophenone (120.15 g/mol)": 120.15,
            "Custom…": None,
        }

        # Layout
        self._build_layout()

        # Results state
        self.results_df = None
        self.failed_files = []

    # ---------------------- UI BUILDERS ----------------------
    def _build_layout(self):
        if TKLIB == 'ttkbootstrap':
            container = tb.Frame(self.root, padding=10)
        else:
            container = tk.Frame(self.root, padx=10, pady=10)
        container.pack(fill=tk.BOTH, expand=True)

        # Row 0: Header actions
        hdr = self._labelframe(container, text="Data Sources")
        hdr.grid(row=0, column=0, columnspan=5, sticky="nsew", pady=(0, 8))
        self._button(hdr, "Load Calibration CSV", self.load_calibration).grid(row=0, column=0, padx=4, pady=4)
        self._button(hdr, "Select Folder of LCMS Files", self.load_crude_folder).grid(row=0, column=1, padx=4, pady=4)
        self._button(hdr, "Preview a CSV", self.preview_dialog, style="secondary").grid(row=0, column=2, padx=4, pady=4)
        self._button(hdr, "Run Batch", self.run_batch, style="success").grid(row=0, column=3, padx=4, pady=4)
        self._button(hdr, "Load Profile", self.load_profile, style="secondary").grid(row=0, column=4, padx=4, pady=4)
        self._button(hdr, "Save Profile", self.save_profile, style="secondary").grid(row=0, column=5, padx=4, pady=4)

        # Row 1: Method & Detector
        p1 = self._labelframe(container, text="Method & Detector")
        p1.grid(row=1, column=0, sticky="nsew", padx=(0, 8), pady=(0, 8))
        self._labeled_entry(p1, "Product RT (min)", self.product_rt, 0)
        self._labeled_entry(p1, "Internal Std RT (min)", self.is_rt, 1)
        self._labeled_entry(p1, "Area Column (1-based)", self.area_col, 2)
        self._labeled_entry(p1, "RT Tolerance (min)", self.rt_tolerance, 3, is_var=True)
        self._labeled_entry(p1, "Theoretical Conc (mM)", self.theoretical_conc, 4)
        self._checkbox(p1, "Plot Conversion (100% - Yield)", self.conversion_mode, 5)

        # Row 1: IS panel
        p2 = self._labelframe(container, text="Internal Standard Settings")
        p2.grid(row=1, column=1, sticky="nsew", padx=(0, 8), pady=(0, 8))
        self._dropdown(p2, "IS Molar Mass", self.is_choice, list(self.is_mw_options.keys()), 0)
        self._labeled_entry(p2, "Custom IS MW (g/mol)", self.custom_mw, 1)

        self._section_label(p2, "Calibration IS Stock")
        self._two_cols(p2, "Mass (mg)", self.cal_is_mg, "Volume (mL)", self.cal_is_mL, row=3)
        self._section_label(p2, "Sample IS Stock")
        self._two_cols(p2, "Mass (mg)", self.samp_is_mg, "Volume (mL)", self.samp_is_mL, row=5)

        # Row 1: Vial panel
        p3 = self._labelframe(container, text="Vial Preparation")
        p3.grid(row=1, column=2, sticky="nsew", pady=(0, 8))
        self._section_label(p3, "Calibration Vial")
        self._two_cols(p3, "IS Aliquot (µL)", self.cal_ali_uL, "Total Vial (µL)", self.cal_vial_uL, row=1)
        self._section_label(p3, "Sample Vial")
        self._two_cols(p3, "IS Aliquot (µL)", self.samp_ali_uL, "Total Vial (µL)", self.samp_vial_uL, row=3)

        # Row 2: Results table and actions
        res = self._labelframe(container, text="Results")
        res.grid(row=2, column=0, columnspan=5, sticky="nsew")
        self.tree = self._treeview(res)
        self.tree.grid(row=0, column=0, columnspan=5, sticky="nsew", pady=(2, 6))

        self._button(res, "Save Results CSV", self.save_results).grid(row=1, column=0, padx=4, pady=4, sticky="w")
        self._button(res, "Visualize (Bar/Plate/Box)", self.save_visuals).grid(row=1, column=1, padx=4, pady=4, sticky="w")
        self._button(res, "Open Failed Log", self.open_failed_log).grid(row=1, column=2, padx=4, pady=4, sticky="w")

        # Configure grid weights
        for i in range(5):
            container.columnconfigure(i, weight=1)
        container.rowconfigure(2, weight=1)
        res.rowconfigure(0, weight=1)
        res.columnconfigure(0, weight=1)

        # Status bar
        sb_txt = tk.StringVar(value="Ready.")
        self.status_var = sb_txt
        if TKLIB == 'ttkbootstrap':
            sb = tb.Label(self.root, textvariable=sb_txt, anchor='w', bootstyle="secondary")
        else:
            sb = tk.Label(self.root, textvariable=sb_txt, anchor='w', bd=1, relief='sunken')
        sb.pack(fill=tk.X, side=tk.BOTTOM)

    # ---------------------- UI HELPERS ----------------------
    def _labelframe(self, parent, text):
        if TKLIB == 'ttkbootstrap':
            return tb.Labelframe(parent, text=text, padding=8)
        else:
            lf = tk.LabelFrame(parent, text=text)
            return lf

    def _button(self, parent, text, cmd, style=None):
        if TKLIB == 'ttkbootstrap':
            return tb.Button(parent, text=text, command=cmd, bootstyle=style or "primary")
        else:
            return tk.Button(parent, text=text, command=cmd)

    def _labeled_entry(self, parent, label, var, row, is_var=False):
        if TKLIB == 'ttkbootstrap':
            tb.Label(parent, text=label).grid(row=row, column=0, sticky="w", padx=2, pady=2)
            e = tb.Entry(parent, textvariable=var if is_var else None)
        else:
            tk.Label(parent, text=label).grid(row=row, column=0, sticky="w", padx=2, pady=2)
            e = tk.Entry(parent, textvariable=var if is_var else None)
            if not is_var:
                e.insert(0, var.get())
        e.grid(row=row, column=1, sticky="ew", padx=2, pady=2)
        parent.columnconfigure(1, weight=1)

    def _dropdown(self, parent, label, tkvar, options, row):
        if TKLIB == 'ttkbootstrap':
            tb.Label(parent, text=label).grid(row=row, column=0, sticky="w", padx=2, pady=2)
            om = tb.OptionMenu(parent, tkvar, options[0], *options)
        else:
            tk.Label(parent, text=label).grid(row=row, column=0, sticky="w", padx=2, pady=2)
            om = tk.OptionMenu(parent, tkvar, *options)
        om.grid(row=row, column=1, sticky="ew", padx=2, pady=2)

    def _two_cols(self, parent, l1, v1, l2, v2, row):
        if TKLIB == 'ttkbootstrap':
            tb.Label(parent, text=l1).grid(row=row, column=0, sticky="w", padx=2, pady=2)
            e1 = tb.Entry(parent, textvariable=v1); e1.grid(row=row, column=1, sticky="ew", padx=2, pady=2)
            tb.Label(parent, text=l2).grid(row=row+1, column=0, sticky="w", padx=2, pady=2)
            e2 = tb.Entry(parent, textvariable=v2); e2.grid(row=row+1, column=1, sticky="ew", padx=2, pady=2)
        else:
            tk.Label(parent, text=l1).grid(row=row, column=0, sticky="w", padx=2, pady=2)
            e1 = tk.Entry(parent, textvariable=v1); e1.grid(row=row, column=1, sticky="ew", padx=2, pady=2)
            tk.Label(parent, text=l2).grid(row=row+1, column=0, sticky="w", padx=2, pady=2)
            e2 = tk.Entry(parent, textvariable=v2); e2.grid(row=row+1, column=1, sticky="ew", padx=2, pady=2)
        parent.columnconfigure(1, weight=1)

    def _checkbox(self, parent, text, var, row):
        if TKLIB == 'ttkbootstrap':
            cb = tb.Checkbutton(parent, text=text, variable=var, bootstyle="round-toggle")
        else:
            cb = tk.Checkbutton(parent, text=text, variable=var)
        cb.grid(row=row, column=0, columnspan=2, sticky="w", padx=2, pady=4)

    def _section_label(self, parent, text):
        if TKLIB == 'ttkbootstrap':
            lbl = tb.Label(parent, text=text, bootstyle="inverse-secondary")
        else:
            lbl = tk.Label(parent, text=text)
        lbl.grid(row=(parent.grid_size()[1] or 0), column=0, columnspan=2, sticky="w", pady=(8, 2))

    def _treeview(self, parent):
        cols = [
            "Sample", "Product Area", "IS Area", "Area Ratio",
            "Concentration (mM)", "Yield (%)",
            "IS_in_vial_Cal (mM)", "IS_in_vial_Sample (mM)", "IS_ratio (Sample/Cal)"
        ]
        if TKLIB == 'ttkbootstrap':
            tv = tb.Treeview(parent, columns=cols, show='headings', height=12)
            vsb = tb.Scrollbar(parent, orient='vertical', command=tv.yview)
        else:
            tv = ttk.Treeview(parent, columns=cols, show='headings', height=12)
            vsb = ttk.Scrollbar(parent, orient='vertical', command=tv.yview)
        tv.configure(yscroll=vsb.set)
        for c in cols:
            tv.heading(c, text=c)
            tv.column(c, width=140, anchor='center')
        vsb.grid(row=0, column=4, sticky='ns')
        return tv

    # ---------------------- FILE I/O ----------------------
    def load_calibration(self):
        path = filedialog.askopenfilename(filetypes=[("CSV Files", "*.csv")])
        if not path:
            return
        try:
            df = pd.read_csv(path).dropna()
            # Validate required cols
            if not set(["Concentration (mM)", "Area Ratio"]).issubset(df.columns):
                self._alert("Calibration file must contain 'Concentration (mM)' and 'Area Ratio' columns.", 'warning')
                return
            self.calibration_data = df
            self._alert(f"Calibration loaded: {os.path.basename(path)}", 'info')
        except Exception as e:
            self._alert(f"Could not load calibration file:\n{e}", 'danger')

    def load_crude_folder(self):
        folder = filedialog.askdirectory()
        if not folder:
            return
        self.selected_folder = folder
        # Load all .csv files only
        self.file_paths = [os.path.join(folder, f) for f in os.listdir(folder) if f.lower().endswith(".csv")]
        self._alert(f"Loaded {len(self.file_paths)} crude LCMS files.", 'info')

    def detect_encoding(self, file_path):
        with open(file_path, 'rb') as f:
            raw = f.read(4)
        if raw.startswith(b'\xff\xfe') or raw.startswith(b'\xfe\xff'):
            return 'utf-16'
        return 'utf-8'

    def read_lcms_file(self, file_path):
        """
        Try explicit delimiters with detected encoding (your original approach),
        then fall back to sep=None, engine='python' (pandas sniff) if needed.
        Coerce columns to numeric where possible (non-numeric preserved).
        """
        encoding = self.detect_encoding(file_path)
        delimiters = [",", "\t", ";"]

        for delim in delimiters:
            try:
                df = pd.read_csv(file_path, header=None, encoding=encoding, delimiter=delim)
                if df.shape[1] >= 3 and pd.api.types.is_numeric_dtype(df[1]):
                    for c in df.columns:
                        # Try to coerce; if fails, leave as is
                        coerced = pd.to_numeric(df[c], errors="ignore")
                        df[c] = coerced
                    return df
            except Exception:
                continue

        # Fallback: let pandas sniff
        try:
            df = pd.read_csv(file_path, header=None, sep=None, engine="python", encoding=encoding)
            if df.shape[1] >= 3 and pd.api.types.is_numeric_dtype(df[1]):
                for c in df.columns:
                    df[c] = pd.to_numeric(df[c], errors="ignore")
                return df
        except Exception:
            pass

        raise ValueError("Failed to parse file with supported delimiters or encoding.")

    # ---------------------- PREVIEW DIALOG ----------------------
    def preview_dialog(self):
        """
        Let the user pick one CSV to preview parsing result (shape + first 10 rows).
        Defaults to the selected folder if available.
        """
        initdir = self.selected_folder if self.selected_folder and os.path.isdir(self.selected_folder) else None
        path = filedialog.askopenfilename(filetypes=[("CSV Files", "*.csv")], initialdir=initdir)
        if not path:
            return
        try:
            df = self.read_lcms_file(path)
            # Build preview text
            shape_txt = f"File: {os.path.basename(path)}\nShape: {df.shape[0]} rows × {df.shape[1]} cols\n\nHead (first 10 rows):\n"
            head_txt = df.head(10).to_string(index=False, header=False)
            txt = shape_txt + head_txt

            # Show in a scrollable Toplevel
            top = tk.Toplevel(self.root)
            top.title("CSV Preview")
            top.geometry("720x420")

            if TKLIB == 'ttkbootstrap':
                text = tk.Text(top, wrap='none')
                xscroll = tk.Scrollbar(top, orient='horizontal', command=text.xview)
                yscroll = tk.Scrollbar(top, orient='vertical', command=text.yview)
            else:
                text = tk.Text(top, wrap='none')
                xscroll = tk.Scrollbar(top, orient='horizontal', command=text.xview)
                yscroll = tk.Scrollbar(top, orient='vertical', command=text.yview)
            text.configure(xscrollcommand=xscroll.set, yscrollcommand=yscroll.set)
            text.insert('1.0', txt)
            text.config(state='disabled')

            text.grid(row=0, column=0, sticky="nsew")
            yscroll.grid(row=0, column=1, sticky='ns')
            xscroll.grid(row=1, column=0, sticky='ew')
            top.rowconfigure(0, weight=1)
            top.columnconfigure(0, weight=1)
        except Exception as e:
            self._alert(f"Preview failed: {e}", 'danger')

    # ---------------------- CALC HELPERS ----------------------
    def find_peak_near_rt(self, rts, target_rt, tol):
        diffs = (rts - target_rt).abs()
        min_diff = diffs.min()
        if pd.isna(min_diff):
            return None
        return int(diffs.idxmin()) if min_diff <= tol else None

    def parse_conditions_from_filename(self, filename):
        # Extract pairs like key_value from filename, e.g., "temp_25_cat_A"
        pairs = re.findall(r'(\w+)_(\w+)', filename)
        return dict(pairs)

    def compute_is_in_vial_mM(self, mg, mL, mw, aliquot_uL, vial_uL):
        # stock_mM = (mg/mw[g/mol]) / mL * 1000 (mM), then scaled by aliquot/total
        stock_mM = (mg / mw) / mL * 1000.0
        return stock_mM * (aliquot_uL / vial_uL)

    # ---------------------- MAIN RUN ----------------------
    def run_batch(self):
        # Inputs
        try:
            product_rt = float(self.product_rt.get())
            is_rt = float(self.is_rt.get())
            area_col = int(self.area_col.get()) - 1  # convert from 1-based to 0-based
            tol = float(self.rt_tolerance.get())
            theoretical_conc = float(self.theoretical_conc.get())
        except ValueError:
            self._alert("Please enter valid numbers for RTs, column index, tolerance, and theoretical conc.", 'warning')
            return

        # IS MW
        choice = self.is_choice.get()
        mw = self.is_mw_options.get(choice)
        if mw is None:
            try:
                mw = float(self.custom_mw.get())
            except ValueError:
                self._alert("Enter a valid custom IS molar mass.", 'warning')
                return

        # IS stocks and vial
        try:
            cal_mg = float(self.cal_is_mg.get()); cal_mL = float(self.cal_is_mL.get())
            samp_mg = float(self.samp_is_mg.get()); samp_mL = float(self.samp_is_mL.get())
            cal_ali = float(self.cal_ali_uL.get()); cal_vial = float(self.cal_vial_uL.get())
            samp_ali = float(self.samp_ali_uL.get()); samp_vial = float(self.samp_vial_uL.get())
        except ValueError:
            self._alert("Provide numeric IS masses/volumes and vial aliquot/total volumes.", 'warning')
            return
        if any(v <= 0 for v in [cal_mg, cal_mL, samp_mg, samp_mL, cal_ali, cal_vial, samp_ali, samp_vial]):
            self._alert("IS and vial volumes/masses must be > 0.", 'warning')
            return

        cal_is_in_vial = self.compute_is_in_vial_mM(cal_mg, cal_mL, mw, cal_ali, cal_vial)
        samp_is_in_vial = self.compute_is_in_vial_mM(samp_mg, samp_mL, mw, samp_ali, samp_vial)
        if cal_is_in_vial == 0:
            self._alert("Calibration IS in-vial concentration cannot be zero.", 'danger')
            return
        is_ratio = samp_is_in_vial / cal_is_in_vial

        if self.calibration_data is None or not self.file_paths:
            self._alert("Missing calibration or crude data.", 'warning')
            return

        # Fit calibration
        try:
            x_cal = self.calibration_data["Concentration (mM)"]
            y_cal = self.calibration_data["Area Ratio"]
        except KeyError:
            self._alert("Calibration file must contain 'Concentration (mM)' and 'Area Ratio' columns.", 'warning')
            return
        slope, intercept = np.polyfit(x_cal, y_cal, 1)
        y_pred = np.polyval([slope, intercept], x_cal)
        r2 = 1 - np.sum((y_cal - y_pred)**2) / np.sum((y_cal - np.mean(y_cal))**2)

        # Informational summary
        self._alert(
            f"IS MW: {mw:.4f} g/mol\n"
            f"Cal IS (in-vial): {cal_is_in_vial:.4f} mM\n"
            f"Sample IS (in-vial): {samp_is_in_vial:.4f} mM\n"
            f"IS correction = {is_ratio:.6f}\n"
            f"Calibration fit: slope={slope:.6f}, intercept={intercept:.6f}, R²={r2:.4f}",
            'info'
        )

        # Process files
        self._clear_tree()
        results = []
        self.failed_files = []

        for path in self.file_paths:
            try:
                df = self.read_lcms_file(path)

                # ---- Validate columns & auto-fallbacks ----
                rt_col = 1  # 0-based; col 2 is RT
                if rt_col not in df.columns:
                    raise ValueError("File does not have RT in column 2 (0-based col 1).")
                if not pd.api.types.is_numeric_dtype(df[rt_col]):
                    df[rt_col] = pd.to_numeric(df[rt_col], errors='coerce')
                if not pd.api.types.is_numeric_dtype(df[rt_col]) or df[rt_col].isna().all():
                    raise ValueError("RT column is not numeric in this file.")

                ncols = df.shape[1]
                if area_col >= ncols or area_col < 0:
                    # Auto-fallback: for 3-col files assume col 3 (0-based 2) is Area
                    if ncols >= 3 and 2 in df.columns and pd.api.types.is_numeric_dtype(df[2]):
                        area_col_eff = 2
                    else:
                        raise ValueError(
                            f"Requested area column {area_col+1} (1-based) not present; file has {ncols} column(s). "
                            f"Valid 1-based choices: 1..{ncols}"
                        )
                else:
                    area_col_eff = area_col

                if not pd.api.types.is_numeric_dtype(df[area_col_eff]):
                    df[area_col_eff] = pd.to_numeric(df[area_col_eff], errors='coerce')
                if not pd.api.types.is_numeric_dtype(df[area_col_eff]) or df[area_col_eff].isna().all():
                    raise ValueError(f"Chosen area column (1-based {area_col_eff+1}) is not numeric in this file.")

                # Series
                rts = df[rt_col]
                areas = df[area_col_eff]

                # Peak matching
                p_idx = self.find_peak_near_rt(rts, product_rt, tol)
                i_idx = self.find_peak_near_rt(rts, is_rt, tol)
                if p_idx is None or i_idx is None:
                    raise ValueError("Peak not found within tolerance")

                p_area = float(areas.iloc[p_idx])
                i_area = float(areas.iloc[i_idx])
                if i_area == 0:
                    raise ValueError("Internal standard area is zero at matched RT")

                ratio = p_area / i_area
                conc = (ratio - intercept) / slope
                conc *= is_ratio  # correct for IS mismatch
                yld = 100.0 * conc / theoretical_conc

                fname = os.path.splitext(os.path.basename(path))[0]
                conds = self.parse_conditions_from_filename(fname)
                row = {
                    **conds,
                    "Sample": fname,
                    "Product Area": p_area,
                    "IS Area": i_area,
                    "Area Ratio": ratio,
                    "Concentration (mM)": conc,
                    "Yield (%)": yld,
                    "IS_in_vial_Cal (mM)": cal_is_in_vial,
                    "IS_in_vial_Sample (mM)": samp_is_in_vial,
                    "IS_ratio (Sample/Cal)": is_ratio,
                }
                results.append(row)
                self._insert_tree_row(row)

            except Exception as e:
                self.failed_files.append((os.path.basename(path), str(e)))

        if not results:
            self._alert("No valid files processed.", 'warning')
            return

        self.results_df = pd.DataFrame(results)
        self.status_var.set(f"Processed {len(results)} files. {len(self.failed_files)} failures.")

    # ---------------------- RESULTS & EXPORT ----------------------
    def save_results(self):
        if self.results_df is None or self.results_df.empty:
            self._alert("No results to save.", 'warning')
            return
        path = filedialog.asksaveasfilename(defaultextension='.csv', filetypes=[("CSV", "*.csv")],
                                            title="Save Results CSV")
        if not path:
            return
        self.results_df.to_csv(path, index=False)
        self._alert(f"Saved results to {os.path.basename(path)}", 'success')

    def save_visuals(self):
        """Bar, 5x8 plate heatmap, boxplot; Yield or Conversion (100 - Yield)."""
        if self.results_df is None or self.results_df.empty:
            self._alert("No results to visualize.", 'warning')
            return

        df = self.results_df.copy()
        if 'Sample' not in df.columns:
            self._alert("Results missing 'Sample' column.", 'warning')
            return

        # Extract WELL number from Sample like WELL-<n>
        def extract_well_number(sample_str):
            m = re.search(r"WELL-(\d+)", str(sample_str))
            return int(m.group(1)) if m else np.nan

        df['Well'] = df['Sample'].apply(extract_well_number)
        df = df.dropna(subset=['Well'])
        if df.empty:
            self._alert("No WELL-<n> identifiers found in Sample names.", 'warning')
            return
        df['Well'] = df['Well'].astype(int)

        value_col = 'Yield (%)'
        label = 'Yield (%)'
        color = '#2c7fb8'
        if self.conversion_mode.get():
            if 'Yield (%)' not in df.columns:
                self._alert("Yield (%) column not found for conversion plot.", 'warning')
                return
            df['Conversion (%)'] = 100.0 - df['Yield (%)']
            value_col = 'Conversion (%)'
            label = 'Conversion (%)'
            color = '#f46d43'

        save_folder = filedialog.askdirectory(title="Select Folder to Save Plots")
        if not save_folder:
            return

        # Nature Chemistry-like styling
        sns.set_theme(context='paper', style='white')
        plt.rcParams.update({
            'font.family': 'sans-serif',
            'font.sans-serif': ['Arial'],
            'font.size': 8,
            'axes.linewidth': 0.5,
            'axes.edgecolor': 'black',
            'xtick.major.size': 3,
            'ytick.major.size': 3,
            'xtick.direction': 'out',
            'ytick.direction': 'out',
            'axes.spines.top': False,
            'axes.spines.right': False
        })

        plot_df = df.dropna(subset=[value_col])
        base_filename = value_col.replace(' ', '_').lower()

        # Bar Plot
        plt.figure(figsize=(5.5, 2.5))
        sns.barplot(data=plot_df, x="Well", y=value_col, color=color, edgecolor='black')
        plt.xlabel("Well", labelpad=6)
        plt.ylabel(label, labelpad=6)
        plt.xticks(rotation=90)
        sns.despine()
        plt.tight_layout()
        plt.savefig(os.path.join(save_folder, f"barplot_{base_filename}.png"), dpi=300)
        plt.close()

        # 5x8 Plate Heatmap (WELL-1..40 mapped row-wise into 5 rows x 8 cols)
        heatmap_data = np.full((5, 8), np.nan)
        for _, row in plot_df.iterrows():
            well = row['Well']
            if 1 <= well <= 40:
                col_idx = (well - 1) // 5   # 0..7
                row_idx = (well - 1) % 5    # 0..4
                heatmap_data[row_idx, col_idx] = row[value_col]

        plt.figure(figsize=(4.5, 2.5))
        sns.heatmap(
            heatmap_data, annot=True, fmt=".1f", cmap="mako",
            cbar_kws={'label': label},
            linewidths=0.3, linecolor='gray', square=True,
            annot_kws={'fontsize': 7}, vmin=0, vmax=100
        )
        plt.xlabel("")
        plt.ylabel("")
        plt.xticks(np.arange(8) + 0.5, [f"Col {i + 1}" for i in range(8)], rotation=0)
        plt.yticks(np.arange(5) + 0.5, [f"Row {i + 1}" for i in range(5)], rotation=0)
        sns.despine(left=True, bottom=True)
        plt.tight_layout()
        plt.savefig(os.path.join(save_folder, f"heatmap_{base_filename}.png"), dpi=300)
        plt.close()

        # Boxplot
        plt.figure(figsize=(2.5, 2.5))
        sns.boxplot(y=plot_df[value_col], width=0.5, color=color, fliersize=0)
        sns.stripplot(y=plot_df[value_col], color='black', size=2, jitter=0.15, alpha=0.6)
        plt.ylabel(label)
        plt.xticks([])
        sns.despine()
        plt.tight_layout()
        plt.savefig(os.path.join(save_folder, f"boxplot_{base_filename}.png"), dpi=300)
        plt.close()

        self._alert(
            f"Plots saved to: {save_folder}\n"
            f"Files: barplot_{base_filename}.png, heatmap_{base_filename}.png, boxplot_{base_filename}.png",
            'success'
        )

    def open_failed_log(self):
        if not self.failed_files:
            self._alert("No failed files logged.", 'info')
            return
        path = filedialog.asksaveasfilename(defaultextension='.log',
                                            filetypes=[("Log", "*.log"), ("Text", "*.txt")],
                                            title="Save Failed Files Log")
        if not path:
            return
        with open(path, 'w') as f:
            for name, err in self.failed_files:
                f.write(f"{name}: {err}\n")
        self._alert(f"Saved log to {os.path.basename(path)}", 'success')

    # ---------------------- PROFILES ----------------------
    def _profile_dict(self):
        return {
            "product_rt": self.product_rt.get(),
            "is_rt": self.is_rt.get(),
            "area_col": self.area_col.get(),
            "rt_tolerance": str(self.rt_tolerance.get()),
            "theoretical_conc": self.theoretical_conc.get(),
            "conversion_mode": self.conversion_mode.get(),
            "is_choice": self.is_choice.get(),
            "custom_mw": self.custom_mw.get(),
            "cal_is_mg": self.cal_is_mg.get(),
            "cal_is_mL": self.cal_is_mL.get(),
            "samp_is_mg": self.samp_is_mg.get(),
            "samp_is_mL": self.samp_is_mL.get(),
            "cal_ali_uL": self.cal_ali_uL.get(),
            "cal_vial_uL": self.cal_vial_uL.get(),
            "samp_ali_uL": self.samp_ali_uL.get(),
            "samp_vial_uL": self.samp_vial_uL.get(),
        }

    def save_profile(self):
        prof = self._profile_dict()
        path = filedialog.asksaveasfilename(defaultextension='.json',
                                            filetypes=[("JSON", "*.json")],
                                            title="Save Processing Profile")
        if not path:
            return
        try:
            with open(path, 'w') as f:
                json.dump(prof, f, indent=2)
            self._alert(f"Saved profile to {os.path.basename(path)}", 'success')
        except Exception as e:
            self._alert(f"Failed to save profile: {e}", 'danger')

    def load_profile(self):
        path = filedialog.askopenfilename(filetypes=[("JSON", "*.json")],
                                          title="Load Processing Profile")
        if not path:
            return
        try:
            with open(path, 'r') as f:
                prof = json.load(f)
            # restore
            self.product_rt.set(str(prof.get('product_rt', '')))
            self.is_rt.set(str(prof.get('is_rt', '')))
            self.area_col.set(str(prof.get('area_col', '')))
            self.rt_tolerance.set(float(prof.get('rt_tolerance', 0.05)))
            self.theoretical_conc.set(str(prof.get('theoretical_conc', '')))
            self.conversion_mode.set(bool(prof.get('conversion_mode', False)))
            self.is_choice.set(prof.get('is_choice', 'Caffeine (194.19 g/mol)'))
            self.custom_mw.set(str(prof.get('custom_mw', '')))
            self.cal_is_mg.set(str(prof.get('cal_is_mg', '')))
            self.cal_is_mL.set(str(prof.get('cal_is_mL', '')))
            self.samp_is_mg.set(str(prof.get('samp_is_mg', '')))
            self.samp_is_mL.set(str(prof.get('samp_is_mL', '')))
            self.cal_ali_uL.set(str(prof.get('cal_ali_uL', '')))
            self.cal_vial_uL.set(str(prof.get('cal_vial_uL', '')))
            self.samp_ali_uL.set(str(prof.get('samp_ali_uL', '')))
            self.samp_vial_uL.set(str(prof.get('samp_vial_uL', '')))
            self._alert(f"Loaded profile: {os.path.basename(path)}", 'success')
        except Exception as e:
            self._alert(f"Failed to load profile: {e}", 'danger')

    # ---------------------- TREE UTILS ----------------------
    def _clear_tree(self):
        for item in self.tree.get_children():
            self.tree.delete(item)

    def _insert_tree_row(self, row):
        cols = [
            "Sample", "Product Area", "IS Area", "Area Ratio",
            "Concentration (mM)", "Yield (%)",
            "IS_in_vial_Cal (mM)", "IS_in_vial_Sample (mM)", "IS_ratio (Sample/Cal)"
        ]
        values = [row.get(c, '') for c in cols]
        self.tree.insert('', 'end', values=values)

    # ---------------------- UTIL ----------------------
    def _alert(self, msg, level='info'):
        if TKLIB == 'ttkbootstrap':
            if level == 'danger':
                Messagebox.show_error(msg)
            elif level in ('warning', 'secondary'):
                Messagebox.show_warning(msg)
            elif level in ('success',):
                Messagebox.show_info(msg)
            else:
                Messagebox.show_info(msg)
        else:
            if level == 'danger':
                messagebox.showerror('Error', msg)
            elif level in ('warning', 'secondary'):
                messagebox.showwarning('Warning', msg)
            elif level in ('success',):
                messagebox.showinfo('Success', msg)
            else:
                messagebox.showinfo('Info', msg)


# ------------------------------------------------------------
# Bootstrap the app
# ------------------------------------------------------------
if __name__ == '__main__':
    if TKLIB == 'ttkbootstrap':
        app_win = tb.Window(themename='flatly')  # enterprise-looking theme
    else:
        app_win = tk.Tk()
    app = BatchYieldApp(app_win)
    app_win.geometry('1200x760')
    app_win.mainloop()
