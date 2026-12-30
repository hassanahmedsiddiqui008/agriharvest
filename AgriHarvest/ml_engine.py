import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor, IsolationForest
from sklearn.metrics import mean_absolute_error, root_mean_squared_error
from database import records_col

def run_ml_analysis(region_filter="All"):
    query = {} if region_filter == "All" else {"region": region_filter}
    records = list(records_col.find(query))
    if len(records) < 4:
        return {
            "model_ready": False,
            "mae": 0.0,
            "rmse": 0.0,
            "anomalies_count": 0,
            "predictions": []
        }

    df = pd.DataFrame(records)
    features = ["rainfall_mm", "soil_moisture_pct", "irrigation_liters"]
    X = df[features].astype(float)
    y = df["yield_tons"].astype(float)

    # 1. Yield Prediction (Random Forest)
    model = RandomForestRegressor(n_estimators=50, random_state=42)
    model.fit(X, y)
    preds = model.predict(X)
    mae = round(float(mean_absolute_error(y, preds)), 3)
    rmse = round(float(root_mean_squared_error(y, preds)), 3)

    # 2. Anomaly Detection (Isolation Forest)
    iso = IsolationForest(contamination=0.1, random_state=42)
    anomaly_flags = iso.fit_predict(X)
    anomalies_count = int((anomaly_flags == -1).sum())

    for idx, row in df.iterrows():
        is_anom = bool(anomaly_flags[idx] == -1)
        records_col.update_one({"_id": row["_id"]}, {"$set": {"is_anomaly": is_anom}})

    return {
        "model_ready": True,
        "mae": mae,
        "rmse": rmse,
        "anomalies_count": anomalies_count,
        "predicted_series": [round(float(p), 2) for p in preds]
    }

def predict_custom_yield(rainfall, moisture, irrigation):
    records = list(records_col.find({}))
    if len(records) < 3:
        # Fallback formula if DB has very few records
        est = (rainfall * 0.005) + (moisture * 0.04) + (irrigation * 0.0002)
        return round(est, 2)

    df = pd.DataFrame(records)
    X = df[["rainfall_mm", "soil_moisture_pct", "irrigation_liters"]].astype(float)
    y = df["yield_tons"].astype(float)
    model = RandomForestRegressor(n_estimators=50, random_state=42)
    model.fit(X, y)
    pred = model.predict([[float(rainfall), float(moisture), float(irrigation)]])[0]
    return round(float(pred), 2)
