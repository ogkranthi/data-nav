-- UberAI Navigator - Database Schema
-- Simulates Uber's core ride-sharing data model

CREATE TABLE IF NOT EXISTS drivers (
    driver_id INTEGER PRIMARY KEY,
    first_name TEXT NOT NULL,
    last_name TEXT NOT NULL,
    email TEXT UNIQUE,
    phone TEXT,
    city TEXT NOT NULL,
    vehicle_type TEXT NOT NULL,  -- 'UberX', 'UberXL', 'UberBlack', 'UberPool'
    rating REAL,                 -- Average rating 1.0-5.0
    total_trips INTEGER DEFAULT 0,
    status TEXT DEFAULT 'active', -- 'active', 'inactive', 'suspended'
    joined_date DATE NOT NULL
);

CREATE TABLE IF NOT EXISTS riders (
    rider_id INTEGER PRIMARY KEY,
    first_name TEXT NOT NULL,
    last_name TEXT NOT NULL,
    email TEXT UNIQUE,           -- PII field
    phone TEXT,                  -- PII field
    city TEXT NOT NULL,
    rider_tier TEXT DEFAULT 'standard', -- 'standard', 'gold', 'platinum', 'diamond'
    signup_date DATE NOT NULL,
    total_rides INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS trips (
    trip_id INTEGER PRIMARY KEY,
    driver_id INTEGER NOT NULL,
    rider_id INTEGER NOT NULL,
    pickup_location TEXT NOT NULL,
    dropoff_location TEXT NOT NULL,
    city TEXT NOT NULL,
    trip_date DATE NOT NULL,
    trip_start_time TIMESTAMP NOT NULL,
    trip_end_time TIMESTAMP,
    distance_miles REAL NOT NULL,
    duration_minutes REAL,
    status TEXT NOT NULL,         -- 'completed', 'cancelled', 'in_progress'
    vehicle_type TEXT NOT NULL,
    rating REAL,                 -- Rider-given rating for this trip
    FOREIGN KEY (driver_id) REFERENCES drivers(driver_id),
    FOREIGN KEY (rider_id) REFERENCES riders(rider_id)
);

CREATE TABLE IF NOT EXISTS payments (
    payment_id INTEGER PRIMARY KEY,
    trip_id INTEGER NOT NULL,
    base_fare REAL NOT NULL,
    surge_multiplier REAL DEFAULT 1.0,
    surge_amount REAL DEFAULT 0.0,
    tips REAL DEFAULT 0.0,
    tolls REAL DEFAULT 0.0,
    total_amount REAL NOT NULL,
    payment_method TEXT NOT NULL, -- 'credit_card', 'debit_card', 'uber_cash', 'paypal'
    payment_status TEXT DEFAULT 'completed', -- 'completed', 'pending', 'refunded'
    FOREIGN KEY (trip_id) REFERENCES trips(trip_id)
);

CREATE TABLE IF NOT EXISTS surge_pricing (
    surge_id INTEGER PRIMARY KEY,
    city TEXT NOT NULL,
    zone TEXT NOT NULL,
    surge_multiplier REAL NOT NULL,
    surge_start_time TIMESTAMP NOT NULL,
    surge_end_time TIMESTAMP,
    demand_level TEXT NOT NULL,  -- 'low', 'medium', 'high', 'very_high'
    available_drivers INTEGER,
    ride_requests INTEGER
);

-- Indexes for common query patterns
CREATE INDEX IF NOT EXISTS idx_trips_city ON trips(city);
CREATE INDEX IF NOT EXISTS idx_trips_date ON trips(trip_date);
CREATE INDEX IF NOT EXISTS idx_trips_driver ON trips(driver_id);
CREATE INDEX IF NOT EXISTS idx_trips_rider ON trips(rider_id);
CREATE INDEX IF NOT EXISTS idx_trips_status ON trips(status);
CREATE INDEX IF NOT EXISTS idx_payments_trip ON payments(trip_id);
CREATE INDEX IF NOT EXISTS idx_surge_city ON surge_pricing(city);
CREATE INDEX IF NOT EXISTS idx_drivers_city ON drivers(city);
