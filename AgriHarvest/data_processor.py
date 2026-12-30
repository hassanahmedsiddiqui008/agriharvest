import pandas as pd
import json
from datetime import datetime
from database import records_col, quarantine_col, rules_col, alerts_col

REQUIRED_COLS = [
    "field_id", "region", "crop_type", "season",
    "observation_date", "rainfall_mm", "soil_moisture_pct",
    "irrigation_liters", "yield_tons"
]

def check_and_trigger_alerts(record):
    rules = list(rules_col.find({"is_active": True}))
    for rule in rules:
        param = rule["parameter"]
        threshold = float(rule["min_threshold"])
        rule_region = rule.get("region", "All")

        if rule_region != "All" and rule_region != record["region"]:
            continue

        val = float(record.get(param, 999))
        if val < threshold:
            # Prevent duplicate active alert for same field & parameter
            existing = alerts_col.find_one({
                "field_id": record["field_id"],
                "alert_type": f"Low {param}",
                "status": "Active"
            })
            if not existing:
                alerts_col.insert_one({
                    "alert_type": f"Low {param}",
                    "message": f"Field {record['field_id']} ({record['region']}) reported {param} = {val} (Threshold: {threshold})",
                    "trigger_value": val,
                    "threshold": threshold,
                    "region": record["region"],
                    "field_id": record["field_id"],
                    "status": "Active",
                    "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                })

def process_dataframe(df, source_name="Upload"):
    inserted = 0
    quarantined = 0
    duplicates = 0

    for _, row in df.iterrows():
        raw_dict = {k: (None if pd.isna(v) else v) for k, v in row.to_dict().items()}

        # Check missing required columns/values
        missing = [c for c in REQUIRED_COLS if c not in raw_dict or raw_dict[c] is None or str(raw_dict[c]).strip() == ""]
        if missing:
            quarantine_col.insert_one({
                "raw_data": raw_dict,
                "error_reason": f"Missing values in: {', '.join(missing)}",
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            })
            quarantined += 1
            continue

        # Validate numeric fields
        try:
            rainfall = float(raw_dict["rainfall_mm"])
            moisture = float(raw_dict["soil_moisture_pct"])
            irrigation = float(raw_dict["irrigation_liters"])
            yield_tons = float(raw_dict["yield_tons"])
            if rainfall < 0 or moisture < 0 or moisture > 100 or irrigation < 0 or yield_tons < 0:
                raise ValueError("Out of valid range (negative or >100% moisture)")
        except Exception as e:
            quarantine_col.insert_one({
                "raw_data": raw_dict,
                "error_reason": f"Invalid numeric data: {str(e)}",
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            })
            quarantined += 1
            continue

        # Deduplication check
        dup = records_col.find_one({
            "field_id": str(raw_dict["field_id"]).strip(),
            "observation_date": str(raw_dict["observation_date"]).strip()
        })
        if dup:
            duplicates += 1
            continue

        clean_record = {
            "field_id": str(raw_dict["field_id"]).strip(),
            "region": str(raw_dict["region"]).strip(),
            "crop_type": str(raw_dict["crop_type"]).strip(),
            "season": str(raw_dict["season"]).strip(),
            "observation_date": str(raw_dict["observation_date"]).strip(),
            "rainfall_mm": rainfall,
            "soil_moisture_pct": moisture,
            "irrigation_liters": irrigation,
            "yield_tons": yield_tons,
            "source_file": source_name,
            "ingested_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "is_anomaly": False
        }

        records_col.insert_one(clean_record)
        check_and_trigger_alerts(clean_record)
        inserted += 1

    return {"inserted": inserted, "quarantined": quarantined, "duplicates": duplicates}

def process_file(filepath, source_name="Upload"):
    if filepath.endswith(".csv"):
        df = pd.read_csv(filepath)
    elif filepath.endswith(".json"):
        df = pd.read_json(filepath)
    else:
        raise ValueError("Unsupported file format. Upload .csv or .json")
    return process_dataframe(df, source_name)
