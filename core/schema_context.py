"""Reads SQLite schema and builds structured context for LLM consumption."""

import sqlite3

TABLE_DESCRIPTIONS = {
    "drivers": {
        "description": "Contains information about Uber drivers including their profile, vehicle type, rating, and activity status.",
        "columns": {
            "driver_id": "Unique driver identifier (primary key)",
            "first_name": "Driver's first name",
            "last_name": "Driver's last name",
            "email": "Driver's email address (unique)",
            "phone": "Driver's phone number",
            "city": "City where the driver operates (San Francisco, New York, Chicago, Austin, Seattle)",
            "vehicle_type": "Type of vehicle: UberX, UberXL, UberBlack, or UberPool",
            "rating": "Average driver rating from 1.0 to 5.0",
            "total_trips": "Total number of completed lifetime trips",
            "status": "Current status: active, inactive, or suspended",
            "joined_date": "Date the driver joined the platform",
        },
    },
    "riders": {
        "description": "Contains rider/passenger profiles including loyalty tier and ride history. Note: email and phone are PII fields.",
        "columns": {
            "rider_id": "Unique rider identifier (primary key)",
            "first_name": "Rider's first name",
            "last_name": "Rider's last name",
            "email": "Rider's email address (PII - unique)",
            "phone": "Rider's phone number (PII)",
            "city": "Rider's primary city",
            "rider_tier": "Loyalty tier: standard, gold, platinum, or diamond",
            "signup_date": "Date the rider signed up",
            "total_rides": "Total number of rides taken",
        },
    },
    "trips": {
        "description": "Records of individual rides including route, timing, distance, and completion status. Central fact table linking drivers and riders.",
        "columns": {
            "trip_id": "Unique trip identifier (primary key)",
            "driver_id": "Foreign key to drivers.driver_id",
            "rider_id": "Foreign key to riders.rider_id",
            "pickup_location": "Pickup neighborhood/area name",
            "dropoff_location": "Dropoff neighborhood/area name",
            "city": "City where the trip occurred",
            "trip_date": "Date of the trip (YYYY-MM-DD)",
            "trip_start_time": "Trip start timestamp",
            "trip_end_time": "Trip end timestamp (NULL if cancelled)",
            "distance_miles": "Trip distance in miles",
            "duration_minutes": "Trip duration in minutes (NULL if cancelled)",
            "status": "Trip status: completed, cancelled, or in_progress",
            "vehicle_type": "Vehicle type used for this trip",
            "rating": "Rider-given rating for this trip (1.0-5.0, NULL if cancelled)",
        },
    },
    "payments": {
        "description": "Payment records for each trip including fare breakdown, surge pricing, tips, and payment method.",
        "columns": {
            "payment_id": "Unique payment identifier (primary key)",
            "trip_id": "Foreign key to trips.trip_id",
            "base_fare": "Base fare amount in dollars",
            "surge_multiplier": "Surge pricing multiplier applied (1.0 = no surge)",
            "surge_amount": "Additional surge charge in dollars",
            "tips": "Tip amount in dollars",
            "tolls": "Toll charges in dollars",
            "total_amount": "Total amount charged to the rider",
            "payment_method": "Payment method: credit_card, debit_card, uber_cash, or paypal",
            "payment_status": "Payment status: completed, pending, or refunded",
        },
    },
    "surge_pricing": {
        "description": "Historical surge pricing records showing demand-supply dynamics by city zone and time period.",
        "columns": {
            "surge_id": "Unique surge record identifier (primary key)",
            "city": "City where surge pricing applies",
            "zone": "Geographic zone/neighborhood within the city",
            "surge_multiplier": "Price multiplier (1.0 = no surge, 2.0 = double price)",
            "surge_start_time": "When the surge period began",
            "surge_end_time": "When the surge period ended",
            "demand_level": "Demand classification: low, medium, high, or very_high",
            "available_drivers": "Number of available drivers in the zone during surge",
            "ride_requests": "Number of incoming ride requests during surge",
        },
    },
}

RELATIONSHIPS = [
    "trips.driver_id -> drivers.driver_id (each trip is assigned to one driver)",
    "trips.rider_id -> riders.rider_id (each trip is requested by one rider)",
    "payments.trip_id -> trips.trip_id (each trip has one payment record)",
]


class DataCatalog:
    """Reads SQLite schema and provides structured context for LLM prompts."""

    def __init__(self, db_path: str):
        self.db_path = db_path

    def _connect(self):
        return sqlite3.connect(self.db_path)

    def get_table_names(self) -> list[str]:
        conn = self._connect()
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
        tables = [row[0] for row in cursor.fetchall()]
        conn.close()
        return tables

    def get_table_info(self, table_name: str) -> dict:
        """Get structured info for a single table."""
        conn = self._connect()
        cursor = conn.cursor()
        cursor.execute(f"PRAGMA table_info({table_name})")
        columns = []
        for row in cursor.fetchall():
            col_name = row[1]
            col_type = row[2]
            desc = TABLE_DESCRIPTIONS.get(table_name, {}).get("columns", {}).get(col_name, "")
            columns.append({"name": col_name, "type": col_type, "description": desc})

        count = cursor.execute(f"SELECT COUNT(*) FROM {table_name}").fetchone()[0]
        conn.close()

        return {
            "name": table_name,
            "description": TABLE_DESCRIPTIONS.get(table_name, {}).get("description", ""),
            "columns": columns,
            "row_count": count,
        }

    def get_sample_rows(self, table_name: str, limit: int = 3) -> list[dict]:
        conn = self._connect()
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute(f"SELECT * FROM {table_name} LIMIT {limit}")
        rows = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return rows

    def get_full_schema_context(self) -> str:
        """Build the complete schema context string for LLM system prompt."""
        lines = []
        for table_name in self.get_table_names():
            info = self.get_table_info(table_name)
            lines.append(f"Table: {table_name}")
            lines.append(f"Description: {info['description']}")
            lines.append(f"Row count: {info['row_count']}")
            lines.append("Columns:")
            for col in info["columns"]:
                lines.append(f"  - {col['name']} ({col['type']}): {col['description']}")

            # Add sample rows
            samples = self.get_sample_rows(table_name, limit=3)
            if samples:
                lines.append("Sample rows:")
                for sample in samples:
                    lines.append(f"  {sample}")
            lines.append("")

        lines.append("Relationships:")
        for rel in RELATIONSHIPS:
            lines.append(f"  - {rel}")

        return "\n".join(lines)
