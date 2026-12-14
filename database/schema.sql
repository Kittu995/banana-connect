-- Banana Connect - Farmer to Export Market
-- MySQL 8.0+ Schema
-- Note: Contains schema structure only. No simulated GPS, market price, or payment records are seeded.

CREATE DATABASE IF NOT EXISTS banana_connect
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE banana_connect;

-- 1. Users (Farmers, Dealers, Drivers, Admins)
CREATE TABLE IF NOT EXISTS users (
  id INT AUTO_INCREMENT PRIMARY KEY,
  role ENUM('farmer', 'dealer', 'driver', 'admin') NOT NULL,
  full_name VARCHAR(120) NOT NULL,
  mobile VARCHAR(20) NOT NULL UNIQUE,
  password_hash VARCHAR(255) NOT NULL,
  location_text VARCHAR(255) DEFAULT NULL,
  latitude DECIMAL(10, 7) DEFAULT NULL,
  longitude DECIMAL(10, 7) DEFAULT NULL,
  company_name VARCHAR(150) DEFAULT NULL,       -- For dealers/exporters
  vehicle_number VARCHAR(40) DEFAULT NULL,      -- For drivers
  vehicle_type VARCHAR(60) DEFAULT NULL,        -- Van, Mini Truck, Refrigerated Truck, Container
  is_active TINYINT(1) NOT NULL DEFAULT 1,
  is_verified TINYINT(1) NOT NULL DEFAULT 0,
  preferred_lang ENUM('en', 'te', 'hi') NOT NULL DEFAULT 'en',
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  INDEX idx_users_role (role),
  INDEX idx_users_mobile (mobile)
) ENGINE=InnoDB;

-- 2. Banana Listings (uploaded by farmers)
CREATE TABLE IF NOT EXISTS banana_listings (
  id INT AUTO_INCREMENT PRIMARY KEY,
  farmer_id INT NOT NULL,
  variety VARCHAR(80) NOT NULL,
  quality_grade VARCHAR(60) NOT NULL,
  quantity_kg DECIMAL(12, 2) NOT NULL,
  available_kg DECIMAL(12, 2) NOT NULL,
  expected_price_per_kg DECIMAL(10, 2) NOT NULL,
  harvest_date DATE NOT NULL,
  farm_location VARCHAR(255) NOT NULL,
  farm_latitude DECIMAL(10, 7) DEFAULT NULL,
  farm_longitude DECIMAL(10, 7) DEFAULT NULL,
  description TEXT DEFAULT NULL,
  status ENUM('available', 'reserved', 'sold', 'removed') NOT NULL DEFAULT 'available',
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT fk_listings_farmer FOREIGN KEY (farmer_id) REFERENCES users(id) ON DELETE CASCADE,
  INDEX idx_listings_status (status),
  INDEX idx_listings_variety (variety),
  INDEX idx_listings_location (farm_location)
) ENGINE=InnoDB;

-- 3. Banana Listing Images
CREATE TABLE IF NOT EXISTS listing_images (
  id INT AUTO_INCREMENT PRIMARY KEY,
  listing_id INT NOT NULL,
  image_path VARCHAR(255) NOT NULL,
  is_approved TINYINT(1) NOT NULL DEFAULT 1,
  uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_images_listing FOREIGN KEY (listing_id) REFERENCES banana_listings(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- 4. Market Prices (updated by admin from verified market data)
CREATE TABLE IF NOT EXISTS market_prices (
  id INT AUTO_INCREMENT PRIMARY KEY,
  variety VARCHAR(80) NOT NULL,
  quality_grade VARCHAR(60) NOT NULL,
  market_name VARCHAR(120) NOT NULL,
  price_per_kg DECIMAL(10, 2) NOT NULL,
  price_per_tonne DECIMAL(12, 2) NOT NULL,
  verified_source VARCHAR(180) NOT NULL,
  updated_by INT DEFAULT NULL,
  effective_date DATE NOT NULL,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT fk_prices_admin FOREIGN KEY (updated_by) REFERENCES users(id) ON DELETE SET NULL,
  INDEX idx_prices_date (effective_date)
) ENGINE=InnoDB;

-- 5. Dealer Offers & Purchases
CREATE TABLE IF NOT EXISTS orders (
  id INT AUTO_INCREMENT PRIMARY KEY,
  order_code VARCHAR(32) NOT NULL UNIQUE,
  listing_id INT NOT NULL,
  farmer_id INT NOT NULL,
  dealer_id INT NOT NULL,
  requested_kg DECIMAL(12, 2) NOT NULL,
  offered_price_per_kg DECIMAL(10, 2) NOT NULL,
  gross_amount DECIMAL(14, 2) NOT NULL,
  transport_charges DECIMAL(12, 2) NOT NULL DEFAULT 0.00,
  transport_paid_by ENUM('farmer', 'dealer') NOT NULL DEFAULT 'farmer',
  other_deductions DECIMAL(12, 2) NOT NULL DEFAULT 0.00,
  deduction_notes VARCHAR(255) DEFAULT NULL,
  farmer_net_amount DECIMAL(14, 2) NOT NULL,
  export_destination VARCHAR(255) DEFAULT NULL,
  dest_latitude DECIMAL(10, 7) DEFAULT NULL,
  dest_longitude DECIMAL(10, 7) DEFAULT NULL,
  requested_vehicle_type VARCHAR(60) DEFAULT NULL,
  dealer_notes TEXT DEFAULT NULL,
  status ENUM('offer_pending', 'accepted', 'rejected', 'purchased', 'in_transit', 'completed', 'cancelled') NOT NULL DEFAULT 'offer_pending',
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT fk_orders_listing FOREIGN KEY (listing_id) REFERENCES banana_listings(id) ON DELETE CASCADE,
  CONSTRAINT fk_orders_farmer FOREIGN KEY (farmer_id) REFERENCES users(id) ON DELETE CASCADE,
  CONSTRAINT fk_orders_dealer FOREIGN KEY (dealer_id) REFERENCES users(id) ON DELETE CASCADE,
  INDEX idx_orders_farmer (farmer_id),
  INDEX idx_orders_dealer (dealer_id),
  INDEX idx_orders_status (status)
) ENGINE=InnoDB;

-- 6. Payments
CREATE TABLE IF NOT EXISTS payments (
  id INT AUTO_INCREMENT PRIMARY KEY,
  receipt_number VARCHAR(40) NOT NULL UNIQUE,
  order_id INT NOT NULL UNIQUE,
  farmer_id INT NOT NULL,
  dealer_id INT NOT NULL,
  quantity_kg DECIMAL(12, 2) NOT NULL,
  agreed_price_per_kg DECIMAL(10, 2) NOT NULL,
  price_per_tonne DECIMAL(12, 2) NOT NULL,
  total_banana_amount DECIMAL(14, 2) NOT NULL,
  transportation_charges DECIMAL(12, 2) NOT NULL DEFAULT 0.00,
  transport_paid_by ENUM('farmer', 'dealer') NOT NULL DEFAULT 'farmer',
  other_deductions DECIMAL(12, 2) NOT NULL DEFAULT 0.00,
  final_farmer_payment DECIMAL(14, 2) NOT NULL,
  payment_status ENUM('pending', 'partially_paid', 'completed') NOT NULL DEFAULT 'pending',
  payment_method VARCHAR(60) DEFAULT NULL,
  transaction_ref VARCHAR(120) DEFAULT NULL,
  paid_at TIMESTAMP NULL DEFAULT NULL,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT fk_payments_order FOREIGN KEY (order_id) REFERENCES orders(id) ON DELETE CASCADE,
  CONSTRAINT fk_payments_farmer FOREIGN KEY (farmer_id) REFERENCES users(id) ON DELETE CASCADE,
  CONSTRAINT fk_payments_dealer FOREIGN KEY (dealer_id) REFERENCES users(id) ON DELETE CASCADE,
  INDEX idx_payments_status (payment_status)
) ENGINE=InnoDB;

-- 7. Transport Assignments & Live GPS Tracking
CREATE TABLE IF NOT EXISTS transport_trips (
  id INT AUTO_INCREMENT PRIMARY KEY,
  trip_code VARCHAR(32) NOT NULL UNIQUE,
  order_id INT NOT NULL UNIQUE,
  driver_id INT DEFAULT NULL,
  vehicle_number VARCHAR(40) DEFAULT NULL,
  vehicle_type VARCHAR(60) DEFAULT NULL,
  pickup_location VARCHAR(255) NOT NULL,
  pickup_latitude DECIMAL(10, 7) DEFAULT NULL,
  pickup_longitude DECIMAL(10, 7) DEFAULT NULL,
  delivery_location VARCHAR(255) NOT NULL,
  delivery_latitude DECIMAL(10, 7) DEFAULT NULL,
  delivery_longitude DECIMAL(10, 7) DEFAULT NULL,
  current_latitude DECIMAL(10, 7) DEFAULT NULL,
  current_longitude DECIMAL(10, 7) DEFAULT NULL,
  gps_accuracy_m DECIMAL(8, 2) DEFAULT NULL,
  last_gps_at TIMESTAMP NULL DEFAULT NULL,
  driver_accepted TINYINT(1) NOT NULL DEFAULT 0,
  stage ENUM(
    'pending_assignment',
    'vehicle_assigned',
    'travelling_to_farm',
    'bananas_collected',
    'travelling_to_warehouse',
    'reached_warehouse',
    'delivery_completed'
  ) NOT NULL DEFAULT 'pending_assignment',
  assigned_by INT DEFAULT NULL,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT fk_trips_order FOREIGN KEY (order_id) REFERENCES orders(id) ON DELETE CASCADE,
  CONSTRAINT fk_trips_driver FOREIGN KEY (driver_id) REFERENCES users(id) ON DELETE SET NULL,
  CONSTRAINT fk_trips_admin FOREIGN KEY (assigned_by) REFERENCES users(id) ON DELETE SET NULL,
  INDEX idx_trips_driver (driver_id),
  INDEX idx_trips_stage (stage)
) ENGINE=InnoDB;

-- 8. GPS Location Breadcrumbs (real device coordinates only)
CREATE TABLE IF NOT EXISTS trip_gps_logs (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  trip_id INT NOT NULL,
  latitude DECIMAL(10, 7) NOT NULL,
  longitude DECIMAL(10, 7) NOT NULL,
  accuracy_m DECIMAL(8, 2) DEFAULT NULL,
  speed_mps DECIMAL(8, 2) DEFAULT NULL,
  recorded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_gps_trip FOREIGN KEY (trip_id) REFERENCES transport_trips(id) ON DELETE CASCADE,
  INDEX idx_gps_trip_time (trip_id, recorded_at)
) ENGINE=InnoDB;

-- 9. Complaints / Support Tickets
CREATE TABLE IF NOT EXISTS complaints (
  id INT AUTO_INCREMENT PRIMARY KEY,
  user_id INT NOT NULL,
  order_id INT DEFAULT NULL,
  subject VARCHAR(160) NOT NULL,
  message TEXT NOT NULL,
  status ENUM('open', 'in_progress', 'resolved') NOT NULL DEFAULT 'open',
  admin_response TEXT DEFAULT NULL,
  handled_by INT DEFAULT NULL,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT fk_complaints_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
  CONSTRAINT fk_complaints_order FOREIGN KEY (order_id) REFERENCES orders(id) ON DELETE SET NULL,
  CONSTRAINT fk_complaints_admin FOREIGN KEY (handled_by) REFERENCES users(id) ON DELETE SET NULL
) ENGINE=InnoDB;

-- 10. Notifications
CREATE TABLE IF NOT EXISTS notifications (
  id INT AUTO_INCREMENT PRIMARY KEY,
  user_id INT NOT NULL,
  title VARCHAR(160) NOT NULL,
  message TEXT NOT NULL,
  link_url VARCHAR(255) DEFAULT NULL,
  is_read TINYINT(1) NOT NULL DEFAULT 0,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_notif_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
  INDEX idx_notif_user_read (user_id, is_read)
) ENGINE=InnoDB;
