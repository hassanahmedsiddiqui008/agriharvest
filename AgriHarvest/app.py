import os
import time
import random
import pandas as pd
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from bson.objectid import ObjectId

from database import (
    init_db, users_col, records_col, quarantine_col,
    rules_col, alerts_col, tickets_col
)
from data_processor import process_file, process_dataframe
from ml_engine import run_ml_analysis, predict_custom_yield

app = Flask(__name__)
app.secret_key = "agriharvest_super_secret_key"
UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login"

class User(UserMixin):
    def __init__(self, user_doc):
        self.id = str(user_doc["_id"])
        self.name = user_doc["name"]
        self.email = user_doc["email"]
        self.role = user_doc["role"]
        self.assigned_region = user_doc.get("assigned_region", "All")

@login_manager.user_loader
def load_user(user_id):
    doc = users_col.find_one({"_id": ObjectId(user_id)})
    return User(doc) if doc else None

# Initialize DB & Seed Data
init_db()

# --- PUBLIC & AUTH ROUTES ---
@app.route("/")
def home():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))
    return render_template("index.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        action = request.form.get("action")
        if action == "register":
            name = request.form.get("name")
            email = request.form.get("email")
            password = request.form.get("password")
            role = request.form.get("role", "Analyst")
            region = request.form.get("assigned_region", "All")
            if users_col.find_one({"email": email}):
                flash("Email already registered!", "danger")
            else:
                users_col.insert_one({
                    "name": name,
                    "email": email,
                    "password": generate_password_hash(password),
                    "role": role,
                    "assigned_region": region if role == "Regional_Officer" else "All"
                })
                flash("Registration successful! Please login.", "success")
            return redirect(url_for("login"))
        else:
            email = request.form.get("email")
            password = request.form.get("password")
            user_doc = users_col.find_one({"email": email})
            if user_doc and check_password_hash(user_doc["password"], password):
                login_user(User(user_doc))
                return redirect(url_for("dashboard"))
            flash("Invalid email or password.", "danger")
    return render_template("login.html")

@app.route("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("home"))

# --- DASHBOARD & ANALYTICS ---
@app.route("/dashboard")
@login_required
def dashboard():
    # Role-based region enforcement
    if current_user.role == "Regional_Officer":
        selected_region = current_user.assigned_region
    else:
        selected_region = request.args.get("region", "All")

    selected_crop = request.args.get("crop", "All")
    selected_season = request.args.get("season", "All")

    query = {}
    if selected_region != "All":
        query["region"] = selected_region
    if selected_crop != "All":
        query["crop_type"] = selected_crop
    if selected_season != "All":
        query["season"] = selected_season

    records = list(records_col.find(query))
    ml_stats = run_ml_analysis(selected_region)

    total_records = len(records)
    avg_yield = round(sum(r["yield_tons"] for r in records) / total_records, 2) if total_records else 0
    alert_query = {"status": "Active"}
    if selected_region != "All":
        alert_query["region"] = selected_region
    active_alerts_count = alerts_col.count_documents(alert_query)
    last_update = records[-1]["ingested_at"] if records else "N/A"

    # Chart Data Preparation
    region_yields = {}
    for r in records:
        reg = r["region"]
        region_yields[reg] = region_yields.get(reg, 0) + r["yield_tons"]

    labels = [f"{r['field_id']} ({r['observation_date']})" for r in records]
    rainfall_data = [r["rainfall_mm"] for r in records]
    moisture_data = [r["soil_moisture_pct"] for r in records]
    observed_yield = [r["yield_tons"] for r in records]
    predicted_yield = ml_stats.get("predicted_series", observed_yield)

    all_regions = sorted(list(set(r["region"] for r in records_col.find({}))))
    all_crops = sorted(list(set(r["crop_type"] for r in records_col.find({}))))
    all_seasons = sorted(list(set(r["season"] for r in records_col.find({}))))

    return render_template(
        "dashboard.html",
        records=records,
        total_records=total_records,
        avg_yield=avg_yield,
        active_alerts_count=active_alerts_count,
        last_update=last_update,
        ml_stats=ml_stats,
        region_labels=list(region_yields.keys()),
        region_values=[round(v, 2) for v in region_yields.values()],
        labels=labels,
        rainfall_data=rainfall_data,
        moisture_data=moisture_data,
        observed_yield=observed_yield,
        predicted_yield=predicted_yield,
        all_regions=all_regions,
        all_crops=all_crops,
        all_seasons=all_seasons,
        selected_region=selected_region,
        selected_crop=selected_crop,
        selected_season=selected_season
    )

@app.route("/api/predict-yield", methods=["POST"])
@login_required
def api_predict_yield():
    data = request.get_json()
    rainfall = data.get("rainfall_mm", 150)
    moisture = data.get("soil_moisture_pct", 35)
    irrigation = data.get("irrigation_liters", 5000)
    prediction = predict_custom_yield(rainfall, moisture, irrigation)
    return jsonify({"predicted_yield_tons": prediction})

# --- DATA UPLOAD & LIVE SENSOR SIMULATION ---
@app.route("/upload", methods=["GET", "POST"])
@login_required
def upload():
    if request.method == "POST":
        if "file" not in request.files or request.files["file"].filename == "":
            flash("Please select a valid CSV or JSON file.", "warning")
            return redirect(url_for("upload"))
        file = request.files["file"]
        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config["UPLOAD_FOLDER"], filename)
        file.save(filepath)
        try:
            start = time.time()
            res = process_file(filepath, filename)
            elapsed = round(time.time() - start, 3)
            flash(
                f"Processed in {elapsed}s — Inserted: {res['inserted']}, "
                f"Quarantined: {res['quarantined']}, Duplicates Skipped: {res['duplicates']}",
                "success"
            )
        except Exception as e:
            flash(f"Error processing file: {str(e)}", "danger")
        return redirect(url_for("upload"))

    quarantined_records = list(quarantine_col.find().sort("_id", -1).limit(20))
    return render_template("upload.html", quarantined_records=quarantined_records)

@app.route("/api/simulate-sensor", methods=["POST"])
@login_required
def simulate_sensor():
    start = time.time()
    regions = ["Sindh", "Punjab", "Balochistan", "KPK"]
    crops = ["Wheat", "Rice", "Cotton", "Maize"]
    seasons = ["Rabi", "Kharif"]

    simulated_rows = []
    for _ in range(5):
        fid = f"F-{random.randint(200, 999)}"
        reg = current_user.assigned_region if current_user.role == "Regional_Officer" else random.choice(regions)
        simulated_rows.append({
            "field_id": fid,
            "region": reg,
            "crop_type": random.choice(crops),
            "season": random.choice(seasons),
            "observation_date": datetime.now().strftime("%Y-%m-%d"),
            "rainfall_mm": round(random.uniform(30.0, 420.0), 1),
            "soil_moisture_pct": round(random.uniform(12.0, 65.0), 1),
            "irrigation_liters": random.randint(2000, 12000),
            "yield_tons": round(random.uniform(1.8, 6.9), 2)
        })
    df = pd.DataFrame(simulated_rows)
    res = process_dataframe(df, "Live_IoT_Sensor_Stream")
    elapsed = round(time.time() - start, 3)
    return jsonify({
        "status": "ok",
        "elapsed": elapsed,
        "inserted": res["inserted"],
        "quarantined": res["quarantined"]
    })

# --- ALERTS & THRESHOLD RULES ---
@app.route("/alerts", methods=["GET", "POST"])
@login_required
def alerts():
    if request.method == "POST":
        if current_user.role != "Admin":
            flash("Only Admins can modify alert thresholds.", "danger")
            return redirect(url_for("alerts"))
        param = request.form.get("parameter")
        threshold = float(request.form.get("min_threshold"))
        region = request.form.get("region", "All")
        rules_col.insert_one({
            "parameter": param,
            "min_threshold": threshold,
            "region": region,
            "is_active": True
        })
        flash("New alert threshold rule added!", "success")
        return redirect(url_for("alerts"))

    query = {} if current_user.role != "Regional_Officer" else {"region": current_user.assigned_region}
    all_alerts = list(alerts_col.find(query).sort("_id", -1))
    all_rules = list(rules_col.find({}))
    return render_template("alerts.html", alerts=all_alerts, rules=all_rules)

@app.route("/alerts/resolve/<alert_id>", methods=["POST"])
@login_required
def resolve_alert(alert_id):
    alerts_col.update_one({"_id": ObjectId(alert_id)}, {"$set": {"status": "Resolved"}})
    flash("Alert marked as Resolved.", "success")
    return redirect(url_for("alerts"))

# --- SUPPORT & FEEDBACK ---
@app.route("/support", methods=["GET", "POST"])
@login_required
def support():
    if request.method == "POST":
        dataset_name = request.form.get("dataset_name")
        issue_desc = request.form.get("issue_description")
        tickets_col.insert_one({
            "user_email": current_user.email,
            "dataset_name": dataset_name,
            "issue_description": issue_desc,
            "status": "Open",
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        })
        flash("Support ticket submitted successfully!", "success")
        return redirect(url_for("support"))

    if current_user.role == "Admin":
        tickets = list(tickets_col.find({}).sort("_id", -1))
    else:
        tickets = list(tickets_col.find({"user_email": current_user.email}).sort("_id", -1))
    return render_template("support.html", tickets=tickets)

@app.route("/support/resolve/<ticket_id>", methods=["POST"])
@login_required
def resolve_ticket(ticket_id):
    if current_user.role == "Admin":
        tickets_col.update_one({"_id": ObjectId(ticket_id)}, {"$set": {"status": "Resolved"}})
        flash("Ticket resolved.", "success")
    return redirect(url_for("support"))

from functools import wraps

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role != "Admin":
            flash("Access denied. Administrator privileges required.", "danger")
            return redirect(url_for("dashboard"))
        return f(*args, **kwargs)
    return decorated_function


@app.route("/signup", methods=["GET", "POST"])
def signup():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        role = request.form.get("role", "Analyst")
        region = request.form.get("assigned_region", "All")

        if not name or not email or not password:
            flash("All fields are required.", "warning")
            return redirect(url_for("signup"))

        if users_col.find_one({"email": email}):
            flash("Email is already registered! Please login.", "danger")
            return redirect(url_for("signup"))

        users_col.insert_one({
            "name": name,
            "email": email,
            "password": generate_password_hash(password),
            "role": role,
            "assigned_region": region if role == "Regional_Officer" else "All"
        })
        flash("Account created successfully! Please log in.", "success")
        return redirect(url_for("login"))

    return render_template("signup.html")


@app.route("/admin")
@login_required
@admin_required
def admin_panel():
    all_users = list(users_col.find({}).sort("_id", -1))
    total_records = records_col.count_documents({})
    quarantine_count = quarantine_col.count_documents({})
    active_alerts = alerts_col.count_documents({"status": "Active"})
    open_complaints = tickets_col.count_documents({"status": "Open"})

    return render_template(
        "admin.html",
        users=all_users,
        total_records=total_records,
        quarantine_count=quarantine_count,
        active_alerts=active_alerts,
        open_complaints=open_complaints
    )


@app.route("/admin/users/role/<user_id>", methods=["POST"])
@login_required
@admin_required
def update_user_role(user_id):
    new_role = request.form.get("role", "Analyst")
    new_region = request.form.get("assigned_region", "All")
    users_col.update_one(
        {"_id": ObjectId(user_id)},
        {"$set": {
            "role": new_role,
            "assigned_region": new_region if new_role == "Regional_Officer" else "All"
        }}
    )
    flash("User role updated.", "success")
    return redirect(url_for("admin_panel"))


@app.route("/admin/users/delete/<user_id>", methods=["POST"])
@login_required
@admin_required
def delete_user(user_id):
    if str(current_user.id) == user_id:
        flash("You cannot delete your own active Admin account.", "warning")
        return redirect(url_for("admin_panel"))
    users_col.delete_one({"_id": ObjectId(user_id)})
    flash("User removed.", "success")
    return redirect(url_for("admin_panel"))


@app.route("/admin/complaints")
@login_required
@admin_required
def admin_complaints():
    status_filter = request.args.get("status", "All")
    query = {} if status_filter == "All" else {"status": status_filter}
    complaints = list(tickets_col.find(query).sort("_id", -1))
    return render_template(
        "complaints.html",
        complaints=complaints,
        status_filter=status_filter
    )


@app.route("/admin/complaints/resolve/<ticket_id>", methods=["POST"])
@login_required
@admin_required
def admin_resolve_complaint(ticket_id):
    admin_reply = (request.form.get("admin_reply") or "Issue reviewed and resolved.").strip()
    tickets_col.update_one(
        {"_id": ObjectId(ticket_id)},
        {"$set": {
            "status": "Resolved",
            "admin_reply": admin_reply,
            "resolved_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }}
    )
    flash("Complaint marked as Resolved.", "success")
    return redirect(url_for("admin_complaints"))

if __name__ == "__main__":
    app.run(debug=True)
