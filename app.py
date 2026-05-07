#!/usr/bin/env python3
"""
Event Cost Forecaster — Local web server that queries Snowflake directly.
Run: python app.py
Opens http://localhost:8766 in your browser.
"""

import csv
import http.server
import json
import os
import socketserver
import threading
import time
import webbrowser
from datetime import date, datetime
from decimal import Decimal

import snowflake.connector

PORT = 8766
_connection = None
_lock = threading.Lock()
_query_lock = threading.Lock()
_user_email = os.environ.get("SNOWFLAKE_SSO_EMAIL", "")
_cpdo_data = {}
_cpdo_loaded = False


def get_connection():
    global _connection
    with _lock:
        if _connection is None or _connection.is_closed():
            if not _user_email:
                raise RuntimeError("No Snowflake email configured")
            print(f"Connecting to Snowflake as {_user_email} (SSO)...")
            _connection = snowflake.connector.connect(
                account=os.environ.get("SNOWFLAKE_ACCOUNT", "ig78751.eu-west-1"),
                user=_user_email,
                password="",
                database=os.environ.get("SNOWFLAKE_DATABASE", "production"),
                schema=os.environ.get("SNOWFLAKE_SCHEMA", "public"),
                role=os.environ.get("SNOWFLAKE_ROLE", "base_user"),
                authenticator="externalbrowser",
                warehouse=os.environ.get("SNOWFLAKE_WAREHOUSE", "EXPLORATION_L"),
            )
            print("Connected.")
        return _connection


def load_cpdo_data():
    global _cpdo_data, _cpdo_loaded
    base = os.path.dirname(os.path.abspath(__file__))
    csv_path = os.path.join(base, "volume_data.csv")
    if not os.path.exists(csv_path):
        print("volume_data.csv not found, CPDO data unavailable.")
        return
    print("Loading volume_data.csv...")
    cities = {}
    with open(csv_path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            city = (row.get("city") or "").strip()
            if not city:
                continue
            country = (row.get("country") or "").strip()
            region = (row.get("region") or "").strip()
            try:
                delivery_count = float(row.get("delivery_count") or 0)
                cpdo = float(row.get("courier_cost_per_order") or 0)
                hour = int(row.get("report_hour") or 0)
                dow = int(row.get("day_of_week_index") or 0)
            except (ValueError, TypeError):
                continue

            if city not in cities:
                cities[city] = {
                    "country": country,
                    "region": region,
                    "totalCost": 0.0,
                    "totalDel": 0.0,
                    "buckets": {},
                    "dateDel": {},
                }
            c = cities[city]
            cost = cpdo * delivery_count
            c["totalCost"] += cost
            c["totalDel"] += delivery_count
            key = f"{dow}_{hour}"
            if key not in c["buckets"]:
                c["buckets"][key] = {"cost": 0.0, "del": 0.0}
            c["buckets"][key]["cost"] += cost
            c["buckets"][key]["del"] += delivery_count
            date_key = (row.get("report_date") or "").strip()
            date_dow_key = f"{dow}_{date_key}"
            if date_dow_key not in c["dateDel"]:
                c["dateDel"][date_dow_key] = 0.0
            c["dateDel"][date_dow_key] += delivery_count

    result = {}
    for city, c in cities.items():
        avg_cpdo = c["totalCost"] / c["totalDel"] if c["totalDel"] > 0 else 0
        grid = {}
        vol_grid = {}
        for key, b in c["buckets"].items():
            grid[key] = b["cost"] / b["del"] if b["del"] > 0 else 0
            vol_grid[key] = b["del"]

        dow_day_counts = {}
        dow_day_totals = {}
        for date_dow_key, del_count in c["dateDel"].items():
            dow_str = date_dow_key.split("_")[0]
            if dow_str not in dow_day_counts:
                dow_day_counts[dow_str] = 0
                dow_day_totals[dow_str] = 0.0
            dow_day_counts[dow_str] += 1
            dow_day_totals[dow_str] += del_count

        vol_profile = {}
        for key, total_del in vol_grid.items():
            dow_str = key.split("_")[0]
            num_days = dow_day_counts.get(dow_str, 1)
            vol_profile[key] = round(total_del / num_days, 2) if num_days > 0 else 0

        result[city] = {
            "country": c["country"],
            "region": c["region"],
            "avgCpdo": round(avg_cpdo, 4),
            "cpdoGrid": {k: round(v, 4) for k, v in grid.items()},
            "volProfile": vol_profile,
        }
    _cpdo_data = result
    _cpdo_loaded = True
    print(f"Loaded CPDO data for {len(result)} cities.")


def serialize_value(val):
    if isinstance(val, Decimal):
        return float(val)
    if isinstance(val, (datetime, date)):
        return val.isoformat()
    return val


class Handler(http.server.SimpleHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length))

        if self.path == "/api/connect":
            global _user_email, _connection
            email = body.get("email", "").strip()
            if not email or "@" not in email:
                return self._json_response(400, {"error": "Please enter a valid email"})
            _user_email = email
            _connection = None
            try:
                get_connection()
                self._json_response(200, {"status": "connected", "user": _user_email})
            except Exception as e:
                _user_email = ""
                self._json_response(500, {"error": str(e)})

        elif self.path == "/api/status":
            self._json_response(200, {
                "connected": _user_email != "" and _connection is not None and not _connection.is_closed(),
                "user": _user_email,
            })

        elif self.path == "/api/query":
            sql = body.get("sql", "")
            try:
                with _query_lock:
                    conn = get_connection()
                    cur = conn.cursor()
                    cur.execute(sql)
                    rows = cur.fetchall()
                    columns = [d[0] for d in cur.description] if cur.description else []
                    processed = [[serialize_value(v) for v in row] for row in rows]
                    cur.close()
                self._json_response(200, {
                    "columns": columns,
                    "rows": processed,
                    "count": len(processed),
                })
            except Exception as e:
                self._json_response(500, {"error": str(e)})
        else:
            self.send_error(404)

    def do_OPTIONS(self):
        self.send_response(200)
        self._cors_headers()
        self.end_headers()

    def do_GET(self):
        if self.path in ("/", "") or self.path.startswith("/app") or self.path == "/index.html":
            html_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "forecaster.html")
            content = open(html_path, "rb").read()
            self._serve_bytes(content, "text/html; charset=utf-8")
        elif self.path == "/api/events":
            self._serve_events()
        elif self.path.startswith("/api/cpdo"):
            self._serve_cpdo()
        else:
            super().do_GET()

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")
        super().end_headers()

    def _serve_bytes(self, content, content_type):
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")
        self.end_headers()
        self.wfile.write(content)

    def _serve_cpdo(self):
        if not _cpdo_loaded:
            return self._json_response(503, {"error": "CPDO data not loaded yet"})
        from urllib.parse import urlparse, parse_qs
        qs = parse_qs(urlparse(self.path).query)
        country_code = qs.get("country", [None])[0]
        city_name = qs.get("city", [None])[0]

        if city_name:
            entry = _cpdo_data.get(city_name)
            if entry:
                return self._json_response(200, {"cities": {city_name: entry}})
            return self._json_response(200, {"cities": {}})

        if country_code:
            filtered = {k: v for k, v in _cpdo_data.items() if v["country"] == country_code}
            return self._json_response(200, {"cities": filtered})

        return self._json_response(200, {"cities": _cpdo_data})

    def _serve_events(self):
        base = os.path.dirname(os.path.abspath(__file__))
        csv_path = os.path.join(base,
            "Special Events Calendar Global - Main_Data_Inputs_Dynamic_North_EventsExpanded.csv")
        try:
            with open(csv_path, newline="", encoding="utf-8-sig") as f:
                reader = csv.DictReader(f)
                events = []
                for row in reader:
                    name = (row.get("Event Name") or "").strip()
                    if not name:
                        continue
                    events.append({
                        "name": name,
                        "start": (row.get("Start Date") or "").strip(),
                        "end": (row.get("End Date") or "").strip(),
                        "country": (row.get("Country") or "").strip(),
                        "city": (row.get("City") or "").strip(),
                    })
            self._json_response(200, {"events": events})
        except FileNotFoundError:
            self._json_response(404, {"error": "Events CSV not found. Place the CSV file in this folder."})

    def _json_response(self, code, data):
        body = json.dumps(data, default=str).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self._cors_headers()
        self.end_headers()
        self.wfile.write(body)

    def _cors_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def log_message(self, fmt, *args):
        msg = str(args[0]) if args else ""
        if "/api/" in msg or "forecaster" in msg:
            super().log_message(fmt, *args)


if __name__ == "__main__":
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    load_cpdo_data()
    print(f"Starting Event Cost Forecaster on http://localhost:{PORT}")
    print("Open the page and enter your Wolt email to connect.\n")

    class ThreadedServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
        daemon_threads = True

    with ThreadedServer(("", PORT), Handler) as httpd:
        webbrowser.open(f"http://localhost:{PORT}/?t={int(time.time())}")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nShutting down.")
