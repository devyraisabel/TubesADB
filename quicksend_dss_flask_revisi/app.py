from pathlib import Path
import math
import pandas as pd
import numpy as np
from flask import Flask, render_template, request

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DATASET_PATH = DATA_DIR / "Dataset3_Last_Mile_Delivery.csv"
SCENARIO_PATH = DATA_DIR / "QuickSend_Scenario_Results.csv"

app = Flask(__name__)

DEPOTS = pd.DataFrame({
    "Depot_ID": ["D1", "D2", "D3"],
    "Depot_Name": ["Hub Bandung Utara", "Hub Bandung Timur", "Hub Bandung Selatan"],
    "Latitude": [-6.886, -6.917, -6.959],
    "Longitude": [107.614, 107.691, 107.605]
})

PROBLEM_POINTS = [
    "Biaya distribusi meningkat karena jarak tempuh, waktu tempuh, konsumsi BBM, dan kemacetan saling memengaruhi biaya pengiriman.",
    "Keterlambatan pengiriman bertambah pada area dengan traffic index tinggi dan travel time besar.",
    "Utilisasi kendaraan belum optimal karena kapasitas kendaraan belum selalu seimbang dengan demand pengiriman.",
    "Kemacetan menyebabkan waktu pengiriman tidak konsisten sehingga SLA dan kepuasan pelanggan berisiko turun."
]

KPI_LIST = [
    {"name": "Total delivery cost", "focus": "Diturunkan", "reason": "Langsung memengaruhi efisiensi distribusi."},
    {"name": "Average cost/order", "focus": "Diturunkan", "reason": "Menunjukkan efisiensi biaya per transaksi."},
    {"name": "Average travel time", "focus": "Diturunkan", "reason": "Menentukan ketepatan waktu pengiriman."},
    {"name": "Vehicle utilization", "focus": "Dinaikkan", "reason": "Mencerminkan pemanfaatan kapasitas armada."},
    {"name": "Late risk rate", "focus": "Diturunkan", "reason": "Mewakili risiko keterlambatan dan penurunan layanan."}
]

POLICY_MATRIX = [
    {"condition": "Traffic index tinggi", "policy": "Jadwalkan pengiriman pada off-peak dan pilih rute alternatif.", "impact": "Travel time dan late risk turun."},
    {"condition": "Utilisasi kendaraan rendah", "policy": "Gabungkan order dalam cluster terdekat sebelum kendaraan berangkat.", "impact": "Cost/order turun dan kapasitas lebih optimal."},
    {"condition": "Demand tinggi pada area tertentu", "policy": "Prioritaskan depot terdekat dan alokasikan armada kapasitas lebih besar.", "impact": "Jarak dan biaya total lebih terkendali."},
    {"condition": "Priority level high", "policy": "Masukkan order prioritas ke rute awal atau kendaraan khusus SLA.", "impact": "Ketepatan waktu order prioritas meningkat."},
    {"condition": "Fuel consumption tinggi", "policy": "Kurangi jarak kosong dan gunakan urutan kunjungan berbasis CVRP.", "impact": "Konsumsi BBM dan emisi lebih rendah."}
]


def rupiah(value):
    try:
        return "Rp {:,.0f}".format(float(value)).replace(",", ".")
    except Exception:
        return str(value)


def pct(value):
    try:
        return "{:.1f}%".format(float(value))
    except Exception:
        return str(value)

app.jinja_env.filters["rupiah"] = rupiah
app.jinja_env.filters["pct"] = pct


def load_dataset():
    df = pd.read_csv(DATASET_PATH)
    numeric_cols = ["Demand", "Vehicle_Capacity", "Distance", "Travel_Time", "Traffic_Index", "Fuel_Consumption", "Delivery_Cost"]
    for col in numeric_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def load_scenarios():
    sc = pd.read_csv(SCENARIO_PATH)
    num_cols = [c for c in sc.columns if c != "Scenario" and c != "Policy"]
    for col in num_cols:
        sc[col] = pd.to_numeric(sc[col], errors="coerce")
    return sc


def haversine(lat1, lon1, lat2, lon2):
    r = 6371
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def assign_nearest_depot(row):
    distances = []
    for _, depot in DEPOTS.iterrows():
        distances.append((depot["Depot_ID"], depot["Depot_Name"], haversine(row["Latitude"], row["Longitude"], depot["Latitude"], depot["Longitude"])))
    return min(distances, key=lambda x: x[2])


def enrich_dataset(df):
    df = df.copy()
    bins = [-np.inf, 0.33, 0.66, np.inf]
    labels = ["Rendah", "Sedang", "Tinggi"]
    # Traffic_Index in the dataset may be 0-1 or larger; normalize for binning if needed.
    traffic = df["Traffic_Index"].copy()
    if traffic.max(skipna=True) and traffic.max(skipna=True) > 1:
        traffic = (traffic - traffic.min()) / (traffic.max() - traffic.min())
    df["Traffic_Level"] = pd.cut(traffic, bins=bins, labels=labels)
    df["Late_Risk"] = np.where(df["Travel_Time"] > df["Travel_Time"].quantile(0.72), 1, 0)
    df["Utilization_Per_Order"] = np.where(df["Vehicle_Capacity"] > 0, df["Demand"] / df["Vehicle_Capacity"] * 100, np.nan)

    nearest = df.apply(assign_nearest_depot, axis=1, result_type="expand")
    nearest.columns = ["Nearest_Depot_ID", "Nearest_Depot_Name", "Distance_to_Depot"]
    df = pd.concat([df, nearest], axis=1)
    return df


def build_context():
    raw = load_dataset()
    df = enrich_dataset(raw)
    scenarios = load_scenarios()
    best = scenarios.sort_values("Final Score", ascending=False).iloc[0].to_dict()
    baseline = scenarios[scenarios["Scenario"].str.contains("Baseline", case=False, na=False)]
    baseline_row = baseline.iloc[0].to_dict() if not baseline.empty else scenarios.iloc[-1].to_dict()

    total_orders = int(len(df))
    summary = {
        "total_orders": total_orders,
        "total_cost": df["Delivery_Cost"].sum(),
        "avg_cost": df["Delivery_Cost"].mean(),
        "avg_distance": df["Distance"].mean(),
        "avg_time": df["Travel_Time"].mean(),
        "avg_fuel": df["Fuel_Consumption"].mean(),
        "avg_utilization": df["Utilization_Per_Order"].mean(),
        "late_risk": df["Late_Risk"].mean() * 100,
        "traffic_high_count": int((df["Traffic_Level"].astype(str) == "Tinggi").sum()),
        "unique_vehicle": int(df["Vehicle_ID"].nunique()) if "Vehicle_ID" in df.columns else 0,
        "unique_driver": int(df["Driver_ID"].nunique()) if "Driver_ID" in df.columns else 0,
    }

    corr_cols = ["Demand", "Vehicle_Capacity", "Distance", "Travel_Time", "Traffic_Index", "Fuel_Consumption", "Delivery_Cost"]
    corr_df = df[corr_cols].corr(numeric_only=True)["Delivery_Cost"].drop("Delivery_Cost").dropna().abs().sort_values(ascending=False)
    factors = [{"feature": idx, "score": float(val), "width": round(float(val) * 100, 1)} for idx, val in corr_df.items()]

    depot_summary = df.groupby(["Nearest_Depot_ID", "Nearest_Depot_Name"], observed=False).agg(
        Orders=("Order_ID", "count"),
        Total_Demand=("Demand", "sum"),
        Avg_Distance=("Distance", "mean"),
        Avg_Time=("Travel_Time", "mean"),
        Total_Cost=("Delivery_Cost", "sum")
    ).reset_index().sort_values("Orders", ascending=False)

    traffic_summary = df.groupby("Traffic_Level", observed=False).agg(
        Orders=("Order_ID", "count"),
        Avg_Cost=("Delivery_Cost", "mean"),
        Avg_Time=("Travel_Time", "mean"),
        Late_Risk=("Late_Risk", "mean")
    ).reset_index()
    traffic_summary["Late_Risk"] = traffic_summary["Late_Risk"] * 100

    scenario_records = scenarios.to_dict("records")
    max_cost_saving = max([float(s.get("Cost Saving %", 0) or 0) for s in scenario_records] + [1])
    max_score = max([float(s.get("Final Score", 0) or 0) for s in scenario_records] + [1])
    for s in scenario_records:
        s["saving_width"] = min(100, max(0, float(s.get("Cost Saving %", 0) or 0) / max_cost_saving * 100))
        s["score_width"] = min(100, max(0, float(s.get("Final Score", 0) or 0) / max_score * 100))

    # Normalize coordinates into a simple SVG canvas for a map-like view.
    points = df[["Latitude", "Longitude", "Nearest_Depot_ID", "Priority_Level", "Traffic_Level"]].dropna().sample(min(120, len(df)), random_state=42)
    lat_min, lat_max = df["Latitude"].min(), df["Latitude"].max()
    lon_min, lon_max = df["Longitude"].min(), df["Longitude"].max()
    def norm_x(lon):
        return 5 + 90 * ((lon - lon_min) / (lon_max - lon_min)) if lon_max != lon_min else 50
    def norm_y(lat):
        return 95 - 90 * ((lat - lat_min) / (lat_max - lat_min)) if lat_max != lat_min else 50
    map_points = []
    for _, r in points.iterrows():
        map_points.append({
            "x": round(norm_x(r["Longitude"]), 2),
            "y": round(norm_y(r["Latitude"]), 2),
            "depot": r["Nearest_Depot_ID"],
            "priority": r["Priority_Level"],
            "traffic": str(r["Traffic_Level"])
        })
    depot_points = []
    for _, d in DEPOTS.iterrows():
        depot_points.append({
            "x": round(norm_x(d["Longitude"]), 2),
            "y": round(norm_y(d["Latitude"]), 2),
            "name": d["Depot_Name"],
            "id": d["Depot_ID"]
        })

    return {
        "summary": summary,
        "factors": factors,
        "scenarios": scenario_records,
        "best": best,
        "baseline": baseline_row,
        "depot_summary": depot_summary.to_dict("records"),
        "traffic_summary": traffic_summary.to_dict("records"),
        "map_points": map_points,
        "depot_points": depot_points,
        "problem_points": PROBLEM_POINTS,
        "kpi_list": KPI_LIST,
        "policy_matrix": POLICY_MATRIX,
        "sample_rows": df.head(10).to_dict("records")
    }


def recommend_scenario(traffic, utilization, priority, late_risk):
    score = 0
    if traffic == "tinggi":
        score += 3
    elif traffic == "sedang":
        score += 2
    else:
        score += 1
    if utilization == "rendah":
        score += 3
    elif utilization == "sedang":
        score += 2
    else:
        score += 1
    if priority == "high":
        score += 2
    if late_risk == "tinggi":
        score += 3
    elif late_risk == "sedang":
        score += 2
    else:
        score += 1

    if score >= 9:
        return {
            "scenario": "S4 - CVRP + off-peak + konsolidasi",
            "reason": "Kondisi menunjukkan kombinasi kemacetan, utilisasi rendah, dan risiko telat tinggi sehingga perlu optimasi rute sekaligus penjadwalan dan konsolidasi.",
            "policy": "Gunakan CVRP, gabungkan order dalam cluster terdekat, dan hindari jam macet."
        }
    if traffic == "tinggi":
        return {
            "scenario": "S2 - CVRP + penjadwalan off-peak",
            "reason": "Masalah utama berasal dari kemacetan sehingga jadwal off-peak perlu diprioritaskan.",
            "policy": "Susun rute CVRP dan pindahkan pengiriman non-prioritas ke jam lalu lintas lebih rendah."
        }
    if utilization == "rendah":
        return {
            "scenario": "S3 - CVRP + konsolidasi order",
            "reason": "Masalah utama berasal dari pemanfaatan kapasitas kendaraan yang rendah.",
            "policy": "Lakukan konsolidasi order sebelum kendaraan berangkat."
        }
    return {
        "scenario": "S1 - Optimasi rute CVRP",
        "reason": "Kondisi masih dapat diperbaiki dengan optimasi urutan kunjungan kendaraan.",
        "policy": "Gunakan CVRP sebagai standar alokasi rute harian."
    }


@app.route("/")
def index():
    ctx = build_context()
    return render_template("index.html", **ctx, page="home")

@app.route("/analisis")
def analisis():
    ctx = build_context()
    return render_template("analisis.html", **ctx, page="analisis")

@app.route("/model")
def model():
    ctx = build_context()
    return render_template("model.html", **ctx, page="model")

@app.route("/skenario")
def skenario():
    ctx = build_context()
    return render_template("skenario.html", **ctx, page="skenario")

@app.route("/rekomendasi")
def rekomendasi():
    ctx = build_context()
    return render_template("rekomendasi.html", **ctx, page="rekomendasi")

@app.route("/simulator", methods=["GET", "POST"])
def simulator():
    ctx = build_context()
    result = None
    if request.method == "POST":
        result = recommend_scenario(
            request.form.get("traffic"),
            request.form.get("utilization"),
            request.form.get("priority"),
            request.form.get("late_risk")
        )
    return render_template("simulator.html", **ctx, result=result, page="simulator")

@app.route("/data")
def data_page():
    ctx = build_context()
    return render_template("data.html", **ctx, page="data")

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
