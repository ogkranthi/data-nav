"""Creates and populates the Uber-like SQLite database."""

import sqlite3
import random
import os
from datetime import datetime, timedelta

DB_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(DB_DIR, "uber_data.db")
SCHEMA_PATH = os.path.join(DB_DIR, "schema.sql")
SEED_PATH = os.path.join(DB_DIR, "seed_data.sql")

CITIES = {
    "San Francisco": {
        "pickups": ["Downtown", "SOMA", "Mission", "Marina", "Financial District", "Castro", "Haight", "Sunset", "Richmond", "Nob Hill"],
        "dropoffs": ["Downtown", "SOMA", "Mission", "Marina", "Financial District", "Castro", "Haight", "SFO Airport", "Sunset", "Nob Hill"],
        "driver_ids": list(range(1, 11)),
        "rider_ids": list(range(1, 21)),
    },
    "New York": {
        "pickups": ["Manhattan Midtown", "Times Square", "Lower East Side", "Brooklyn Heights", "Upper West Side", "Williamsburg", "SoHo", "Chelsea", "Harlem", "Greenwich Village"],
        "dropoffs": ["Manhattan Midtown", "Times Square", "Lower East Side", "Brooklyn Heights", "Upper West Side", "Williamsburg", "JFK Airport", "LaGuardia Airport", "SoHo", "Chelsea"],
        "driver_ids": list(range(11, 21)),
        "rider_ids": list(range(21, 41)),
    },
    "Chicago": {
        "pickups": ["Loop", "River North", "Wicker Park", "Lincoln Park", "Old Town", "Gold Coast", "West Loop", "Hyde Park", "Lakeview", "Logan Square"],
        "dropoffs": ["Loop", "River North", "Wicker Park", "Lincoln Park", "Old Town", "Gold Coast", "O'Hare Airport", "Midway Airport", "West Loop", "Hyde Park"],
        "driver_ids": list(range(21, 31)),
        "rider_ids": list(range(41, 61)),
    },
    "Austin": {
        "pickups": ["Downtown", "South Congress", "East 6th", "Rainey Street", "Mueller", "Domain", "Zilker", "Westlake", "Round Rock", "Cedar Park"],
        "dropoffs": ["Downtown", "South Congress", "East 6th", "Rainey Street", "Mueller", "Domain", "Austin Airport", "UT Campus", "Zilker", "Westlake"],
        "driver_ids": list(range(31, 41)),
        "rider_ids": list(range(61, 81)),
    },
    "Seattle": {
        "pickups": ["Downtown", "Capitol Hill", "Fremont", "Ballard", "Queen Anne", "Pioneer Square", "University District", "Belltown", "South Lake Union", "Wallingford"],
        "dropoffs": ["Downtown", "Capitol Hill", "Fremont", "Ballard", "Queen Anne", "Pioneer Square", "SeaTac Airport", "University District", "Belltown", "South Lake Union"],
        "driver_ids": list(range(41, 51)),
        "rider_ids": list(range(81, 101)),
    },
}

VEHICLE_TYPES = ["UberX", "UberXL", "UberBlack", "UberPool"]
PAYMENT_METHODS = ["credit_card", "debit_card", "uber_cash", "paypal"]
TRIP_STATUSES = ["completed", "completed", "completed", "completed", "cancelled"]  # 80% completed


def generate_trips_and_payments(cursor, num_trips=500):
    """Generate realistic trip and payment records."""
    random.seed(42)
    start_date = datetime(2024, 7, 1)
    end_date = datetime(2024, 12, 31)
    date_range = (end_date - start_date).days

    for trip_id in range(1, num_trips + 1):
        city = random.choice(list(CITIES.keys()))
        city_data = CITIES[city]

        driver_id = random.choice(city_data["driver_ids"])
        rider_id = random.choice(city_data["rider_ids"])
        pickup = random.choice(city_data["pickups"])
        dropoff = random.choice([d for d in city_data["dropoffs"] if d != pickup] or city_data["dropoffs"])
        vehicle_type = random.choice(VEHICLE_TYPES)
        status = random.choice(TRIP_STATUSES)

        trip_date = start_date + timedelta(days=random.randint(0, date_range))
        hour = random.choices(
            range(24),
            weights=[1,1,1,1,1,2,4,8,6,4,3,3,4,3,3,4,5,8,9,8,6,4,3,2],
            k=1
        )[0]
        minute = random.randint(0, 59)
        trip_start = trip_date.replace(hour=hour, minute=minute)

        distance = round(random.uniform(0.5, 25.0), 1)
        if "Airport" in dropoff:
            distance = round(random.uniform(10.0, 30.0), 1)

        duration = round(distance * random.uniform(2.5, 5.0), 1)
        trip_end = trip_start + timedelta(minutes=duration) if status == "completed" else None

        rating = round(random.choices(
            [5.0, 4.0, 3.0, 2.0, 1.0],
            weights=[50, 30, 12, 5, 3],
            k=1
        )[0], 1) if status == "completed" else None

        cursor.execute(
            "INSERT INTO trips VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (trip_id, driver_id, rider_id, pickup, dropoff, city,
             trip_date.strftime("%Y-%m-%d"), trip_start.strftime("%Y-%m-%d %H:%M:%S"),
             trip_end.strftime("%Y-%m-%d %H:%M:%S") if trip_end else None,
             distance, duration if status == "completed" else None,
             status, vehicle_type, rating)
        )

        # Generate payment for this trip
        base_fare = round(2.50 + distance * random.uniform(1.2, 2.5), 2)
        if vehicle_type == "UberBlack":
            base_fare = round(base_fare * 1.8, 2)
        elif vehicle_type == "UberXL":
            base_fare = round(base_fare * 1.3, 2)
        elif vehicle_type == "UberPool":
            base_fare = round(base_fare * 0.7, 2)

        is_surge = random.random() < 0.25
        surge_mult = round(random.uniform(1.2, 2.5), 1) if is_surge else 1.0
        surge_amount = round(base_fare * (surge_mult - 1), 2) if is_surge else 0.0

        tips = round(random.uniform(0, base_fare * 0.3), 2) if status == "completed" and random.random() < 0.6 else 0.0
        tolls = round(random.uniform(2.0, 8.0), 2) if random.random() < 0.1 else 0.0

        total = round(base_fare + surge_amount + tips + tolls, 2)
        payment_method = random.choice(PAYMENT_METHODS)
        payment_status = "completed" if status == "completed" else random.choice(["completed", "refunded"])

        cursor.execute(
            "INSERT INTO payments VALUES (?,?,?,?,?,?,?,?,?,?)",
            (trip_id, trip_id, base_fare, surge_mult, surge_amount, tips, tolls,
             total, payment_method, payment_status)
        )


def setup_database():
    """Create and populate the database."""
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
        print(f"Removed existing database: {DB_PATH}")

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # Run schema
    with open(SCHEMA_PATH, "r") as f:
        cursor.executescript(f.read())
    print("Schema created.")

    # Run seed data (drivers, riders, surge_pricing)
    with open(SEED_PATH, "r") as f:
        cursor.executescript(f.read())
    print("Seed data loaded (drivers, riders, surge_pricing).")

    # Generate trips and payments
    generate_trips_and_payments(cursor, num_trips=500)
    conn.commit()
    print("Generated 500 trips and 500 payments.")

    # Print summary
    for table in ["drivers", "riders", "trips", "payments", "surge_pricing"]:
        count = cursor.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        print(f"  {table}: {count} rows")

    conn.close()
    print(f"\nDatabase ready at: {DB_PATH}")


if __name__ == "__main__":
    setup_database()
