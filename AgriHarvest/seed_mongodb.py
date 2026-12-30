from pymongo import MongoClient
from werkzeug.security import generate_password_hash
from datetime import datetime

client = MongoClient("mongodb://localhost:27017/")
db = client["agriharvest_db"]

# 1. Create all 6 collections explicitly
collections = [
    "users",
    "agricultural_records",
    "quarantine_records",
    "alert_rules",
    "active_alerts",
    "support_tickets",
]

existing = db.list_collection_names()
for col in collections:
    if col not in existing:
        db.create_collection(col)

# 2. Create unique indexes for data integrity & deduplication
db.users.create_index("email", unique=True)
db.agricultural_records.create_index(
    [("field_id", 1), ("observation_date", 1)], unique=True
)

# 3. Seed users with hashed passwords
users_data = [
    {
        "name": "System Admin",
        "email": "admin@agriharvest.com",
        "password": generate_password_hash("admin123"),
        "role": "Admin",
        "assigned_region": "All",
    },
    {
        "name": "Sindh Officer",
        "email": "sindh@agriharvest.com",
        "password": generate_password_hash("officer123"),
        "role": "Regional_Officer",
        "assigned_region": "Sindh",
    },
    {
        "name": "Data Analyst",
        "email": "analyst@agriharvest.com",
        "password": generate_password_hash("analyst123"),
        "role": "Analyst",
        "assigned_region": "All",
    },
]

for u in users_data:
    db.users.update_one({"email": u["email"]}, {"$setOnInsert": u}, upsert=True)

# 4. Seed alert rules
if db.alert_rules.count_documents({}) == 0:
    db.alert_rules.insert_many(
        [
            {
                "parameter": "soil_moisture_pct",
                "min_threshold": 20.0,
                "region": "All",
                "is_active": True,
            },
            {
                "parameter": "rainfall_mm",
                "min_threshold": 50.0,
                "region": "All",
                "is_active": True,
            },
        ]
    )

# 5. Seed clean agricultural records
records_data = [
    {
        "field_id": "F-101",
        "region": "Sindh",
        "crop_type": "Wheat",
        "season": "Rabi",
        "observation_date": "2025-02-10",
        "rainfall_mm": 120.5,
        "soil_moisture_pct": 35.2,
        "irrigation_liters": 5000,
        "yield_tons": 4.2,
        "source_file": "sample_data.csv",
        "ingested_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "is_anomaly": False,
    },
    {
        "field_id": "F-102",
        "region": "Punjab",
        "crop_type": "Rice",
        "season": "Kharif",
        "observation_date": "2025-07-15",
        "rainfall_mm": 450.0,
        "soil_moisture_pct": 62.0,
        "irrigation_liters": 12000,
        "yield_tons": 6.8,
        "source_file": "sample_data.csv",
        "ingested_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "is_anomaly": False,
    },
    {
        "field_id": "F-103",
        "region": "Sindh",
        "crop_type": "Cotton",
        "season": "Kharif",
        "observation_date": "2025-08-01",
        "rainfall_mm": 80.0,
        "soil_moisture_pct": 14.5,
        "irrigation_liters": 3000,
        "yield_tons": 2.1,
        "source_file": "sample_data.csv",
        "ingested_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "is_anomaly": False,
    },
    {
        "field_id": "F-105",
        "region": "KPK",
        "crop_type": "Maize",
        "season": "Kharif",
        "observation_date": "2025-06-20",
        "rainfall_mm": 310.2,
        "soil_moisture_pct": 48.5,
        "irrigation_liters": 7500,
        "yield_tons": 5.4,
        "source_file": "sample_data.csv",
        "ingested_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "is_anomaly": False,
    },
]
for r in records_data:
    db.agricultural_records.update_one(
        {"field_id": r["field_id"], "observation_date": r["observation_date"]},
        {"$setOnInsert": r},
        upsert=True,
    )

# 6. Seed quarantine record
if db.quarantine_records.count_documents({}) == 0:
    db.quarantine_records.insert_one(
        {
            "raw_data": {
                "field_id": "F-104",
                "region": "Balochistan",
                "crop_type": None,
                "season": "Rabi",
                "observation_date": "2025-03-12",
                "rainfall_mm": 45.0,
                "soil_moisture_pct": 18.0,
                "irrigation_liters": 2000,
                "yield_tons": 1.5,
            },
            "error_reason": "Missing values in: crop_type",
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
    )

# 7. Seed active alert
if db.active_alerts.count_documents({}) == 0:
    db.active_alerts.insert_one(
        {
            "alert_type": "Low soil_moisture_pct",
            "message": "Field F-103 (Sindh) reported soil_moisture_pct = 14.5 (Threshold: 20.0)",
            "trigger_value": 14.5,
            "threshold": 20.0,
            "region": "Sindh",
            "field_id": "F-103",
            "status": "Active",
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
    )

# 8. Seed support ticket
if db.support_tickets.count_documents({}) == 0:
    db.support_tickets.insert_one(
        {
            "user_email": "sindh@agriharvest.com",
            "dataset_name": "sample_data.csv",
            "issue_description": "Soil moisture sensor on Field F-103 reported 14.5%, please verify irrigation schedule.",
            "status": "Open",
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
    )

print("Successfully created 'agriharvest_db' with all 6 collections and sample data")