import os
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog


class CalibrationApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Calibration Curve Generator - Enhanced")

        tk.Button(root, text="Select Folder of CSV Files", command=self.load_folder).pack(pady=5)
        tk.Button(root, text="Load Concentration CSV (optional)", command=self.load_concentration_csv).pack(pady=5)

        tk.Label(root, text="Enter Product RT (min):").pack()
        self.entry_product_rt = tk.Entry(root)
        self.entry_product_rt.pack()

        tk.Label(root, text="Enter Internal Standard RT (min):").pack()
        self.entry_is_rt = tk.Entry(root)
        self.entry_is_rt.pack()

        tk.Label(root, text="Column Index for Detector of Interest (1-based):").pack()
        self.entry_column_index = tk.Entry(root)
        self.entry_column_index.pack()

        tk.Button(root, text="Run Calibration", command=self.process_files).pack(pady=10)

        self.file_paths = []
        self.concentration_data = {}
        self.rt_tolerance = 0.2  # minutes

    def load_folder(self):
        folder_path = filedialog.askdirectory()
        if not folder_path:
            return
        self.file_paths = [os.path.join(folder_path, f) for f in os.listdir(folder_path) if f.lower().endswith(".csv")]
        messagebox.showinfo("Files Loaded", f"Loaded {len(self.file_paths)} CSV files.")

    def load_concentration_csv(self):
        path = filedialog.askopenfilename(filetypes=[("CSV files", "*.csv")])
        if not path:
            return
        try:
            df = pd.read_csv(path)
            for _, row in df.iterrows():
                name = str(row["Sample Name"]).strip()
                conc = float(row["Concentration (mM)"])
                self.concentration_data[name] = conc
            messagebox.showinfo("Loaded", f"Loaded {len(self.concentration_data)} concentration values.")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to read concentration CSV: {e}")

    def find_peak_near_rt(self, rts, target_rt):
        diffs = (rts - target_rt).abs()
        min_diff = diffs.min()
        if min_diff <= self.rt_tolerance:
            return diffs.idxmin()
        return None

    def detect_encoding(self, file_path):
        with open(file_path, 'rb') as f:
            raw = f.read(4)
        if raw.startswith(b'\xff\xfe') or raw.startswith(b'\xfe\xff'):
            return 'utf-16'
        return 'utf-8'

    def process_files(self):
        try:
            product_rt = float(self.entry_product_rt.get())
            is_rt = float(self.entry_is_rt.get())
            column_index = int(self.entry_column_index.get()) - 1  # 0-based
        except ValueError:
            messagebox.showerror("Input Error", "Please enter valid numbers for RTs and column index.")
            return

        if not self.file_paths:
            messagebox.showerror("Error", "No CSV files loaded.")
            return

        records = []
        failed_files = []

        for file_path in self.file_paths:
            try:
                encoding = self.detect_encoding(file_path)
                df = pd.read_csv(file_path, encoding=encoding, header=None)
                rts = df[1]
                areas = df[column_index]

                product_idx = self.find_peak_near_rt(rts, product_rt)
                is_idx = self.find_peak_near_rt(rts, is_rt)

                if product_idx is None or is_idx is None:
                    raise ValueError("RT not found within tolerance.")

                product_area = areas.iloc[product_idx]
                is_area = areas.iloc[is_idx]

                sample_name = os.path.splitext(os.path.basename(file_path))[0].strip()
                conc = self.concentration_data.get(sample_name)

                if conc is None:
                    conc = simpledialog.askfloat("Concentration Input", f"Enter product concentration (mM) for sample '{sample_name}':")
                    if conc is None:
                        continue  # User cancelled input

                records.append({
                    "Sample Name": sample_name,
                    "Product Area": product_area,
                    "IS Area": is_area,
                    "Concentration (mM)": conc
                })

            except Exception as e:
                failed_files.append((os.path.basename(file_path), str(e)))

        if not records:
            messagebox.showinfo("No Data", "No valid records to plot.")
            return

        df_final = pd.DataFrame(records)
        df_final["Area Ratio"] = df_final["Product Area"] / df_final["IS Area"]

        x = df_final["Concentration (mM)"]
        y = df_final["Area Ratio"]

        slope, intercept = np.polyfit(x, y, 1)
        y_pred = slope * x + intercept
        r2 = 1 - np.sum((y - y_pred) ** 2) / np.sum((y - np.mean(y)) ** 2)

        plt.figure()
        plt.scatter(x, y, label="Data")
        plt.plot(x, y_pred, color="red", label=f"Fit: y = {slope:.4f}x + {intercept:.4f}\n$R^2$ = {r2:.4f}")
        plt.xlabel("Concentration (mM)")
        plt.ylabel("Area Ratio")
        plt.title("Calibration Curve")
        plt.legend()
        plt.grid(True)
        plt.tight_layout()
        plt.savefig("calibration_curve.png", dpi=300)
        plt.show()

        df_final.to_csv("calibration_data.csv", index=False)

        if failed_files:
            with open("failed_files.log", "w") as log_file:
                for fname, err in failed_files:
                    log_file.write(f"{fname}: {err}\n")

        messagebox.showinfo("Fit Result", f"Slope = {slope:.6f}\nIntercept = {intercept:.6f}\nR² = {r2:.4f}")


if __name__ == "__main__":
    root = tk.Tk()
    app = CalibrationApp(root)
    root.mainloop()
