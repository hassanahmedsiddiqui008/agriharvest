from pymongo import MongoClient
from werkzeug.security import generate_password_hash
from datetime import datetime

MONGO_URI = "mongodb://localhost:27017/"
client = MongoClient(MONGO_URI)
db = client["agriharvest_db"]

users_col = db["users"]
records_col = db["agricultural_records"]
quarantine_col = db["quarantine_records"]
rules_col = db["alert_rules"]
alerts_col = db["active_alerts"]
tickets_col = db["support_tickets"]

def init_db():
    # Seed default users if none exist
    if users_col.count_documents({}) == 0:
        users_col.insert_many([
            {
                "name": "System Admin",
                "email": "admin@agriharvest.com",
                "password": generate_password_hash("admin123"),
                "role": "Admin",
                "assigned_region": "All"
            },
            {
                "name": "Sindh Officer",
                "email": "sindh@agriharvest.com",
                "password": generate_password_hash("officer123"),
                "role": "Regional_Officer",
                "assigned_region": "Sindh"
            },
            {
                "name": "Data Analyst",
                "email": "analyst@agriharvest.com",
                "password": generate_password_hash("analyst123"),
                "role": "Analyst",
                "assigned_region": "All"
            }
        ])

    # Seed default alert rule
    if rules_col.count_documents({}) == 0:
        rules_col.insert_one({
            "parameter": "soil_moisture_pct",
            "min_threshold": 20.0,
            "region": "All",
            "is_active": True
        })

    # Seed initial records if empty
    if records_col.count_documents({}) == 0:
        from data_processor import process_file
        process_file("sample_data.csv", "Initial Seed")
