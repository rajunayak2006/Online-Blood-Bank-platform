-- =============================================================================
-- Online Blood Bank Platform - MySQL Database Schema & Sample Seed Data
-- Database: online_blood_bank
-- =============================================================================

CREATE DATABASE IF NOT EXISTS online_blood_bank
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;

USE online_blood_bank;

SET FOREIGN_KEY_CHECKS = 0;

DROP TABLE IF EXISTS donor_messages;
DROP TABLE IF EXISTS contact_messages;
DROP TABLE IF EXISTS donations;
DROP TABLE IF EXISTS blood_requests;
DROP TABLE IF EXISTS blood_inventory;
DROP TABLE IF EXISTS admin;
DROP TABLE IF EXISTS patients;
DROP TABLE IF EXISTS donors;
DROP TABLE IF EXISTS users;

SET FOREIGN_KEY_CHECKS = 1;

-- -----------------------------------------------------------------------------
-- 1. Users Table (Central Authentication & Role Store)
-- -----------------------------------------------------------------------------
CREATE TABLE users (
    id INT AUTO_INCREMENT PRIMARY KEY,
    full_name VARCHAR(120) NOT NULL,
    email VARCHAR(150) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role ENUM('donor', 'patient', 'admin') NOT NULL,
    phone VARCHAR(20) NOT NULL,
    location VARCHAR(120) NOT NULL,
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_users_role (role),
    INDEX idx_users_location (location)
) ENGINE=InnoDB;

-- -----------------------------------------------------------------------------
-- 2. Donors Table
-- -----------------------------------------------------------------------------
CREATE TABLE donors (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL UNIQUE,
    blood_group ENUM('A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-') NOT NULL,
    age INT NOT NULL,
    gender ENUM('Male', 'Female', 'Other') NOT NULL DEFAULT 'Other',
    weight_kg DECIMAL(5,2) NOT NULL DEFAULT 60.00,
    location VARCHAR(120) NOT NULL,
    address VARCHAR(255) NOT NULL DEFAULT '',
    phone VARCHAR(20) NOT NULL,
    availability ENUM('Available', 'Unavailable') NOT NULL DEFAULT 'Available',
    last_donation_date DATE NULL,
    medical_notes TEXT NULL,
    is_verified TINYINT(1) NOT NULL DEFAULT 0,
    total_donations INT NOT NULL DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_donors_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    INDEX idx_donors_blood_group (blood_group),
    INDEX idx_donors_location (location),
    INDEX idx_donors_availability (availability)
) ENGINE=InnoDB;

-- -----------------------------------------------------------------------------
-- 3. Patients Table
-- -----------------------------------------------------------------------------
CREATE TABLE patients (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL UNIQUE,
    blood_group ENUM('A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-') NULL,
    age INT NULL,
    gender ENUM('Male', 'Female', 'Other') NOT NULL DEFAULT 'Other',
    location VARCHAR(120) NOT NULL,
    hospital_name VARCHAR(160) NOT NULL DEFAULT '',
    phone VARCHAR(20) NOT NULL,
    emergency_contact VARCHAR(20) NOT NULL DEFAULT '',
    medical_condition VARCHAR(255) NOT NULL DEFAULT '',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_patients_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    INDEX idx_patients_location (location)
) ENGINE=InnoDB;

-- -----------------------------------------------------------------------------
-- 4. Admin Table
-- -----------------------------------------------------------------------------
CREATE TABLE admin (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL UNIQUE,
    admin_title VARCHAR(100) NOT NULL DEFAULT 'Blood Bank Administrator',
    department VARCHAR(100) NOT NULL DEFAULT 'Central Blood Bank Operations',
    employee_code VARCHAR(50) NOT NULL UNIQUE,
    last_login TIMESTAMP NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_admin_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- -----------------------------------------------------------------------------
-- 5. Blood Inventory Table (Live Blood Bank Unit Stock per Blood Group)
-- -----------------------------------------------------------------------------
CREATE TABLE blood_inventory (
    id INT AUTO_INCREMENT PRIMARY KEY,
    blood_group ENUM('A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-') NOT NULL UNIQUE,
    units_available INT NOT NULL DEFAULT 0,
    min_threshold INT NOT NULL DEFAULT 5,
    center_name VARCHAR(160) NOT NULL DEFAULT 'LifePulse Central Blood Bank',
    last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- -----------------------------------------------------------------------------
-- 6. Blood Requests Table
-- -----------------------------------------------------------------------------
CREATE TABLE blood_requests (
    id INT AUTO_INCREMENT PRIMARY KEY,
    patient_id INT NULL,
    donor_id INT NULL,
    requester_name VARCHAR(120) NOT NULL,
    requester_email VARCHAR(150) NOT NULL,
    blood_group ENUM('A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-') NOT NULL,
    units_needed INT NOT NULL DEFAULT 1,
    urgency ENUM('Normal', 'Urgent', 'Critical') NOT NULL DEFAULT 'Normal',
    hospital_name VARCHAR(160) NOT NULL,
    location VARCHAR(120) NOT NULL,
    contact_phone VARCHAR(20) NOT NULL,
    required_date DATE NOT NULL,
    reason TEXT NULL,
    status ENUM('Pending', 'Accepted', 'Rejected', 'Fulfilled', 'Cancelled') NOT NULL DEFAULT 'Pending',
    donor_response_note VARCHAR(255) NOT NULL DEFAULT '',
    admin_note VARCHAR(255) NOT NULL DEFAULT '',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_requests_patient FOREIGN KEY (patient_id) REFERENCES patients(id) ON DELETE SET NULL,
    CONSTRAINT fk_requests_donor FOREIGN KEY (donor_id) REFERENCES donors(id) ON DELETE SET NULL,
    INDEX idx_requests_blood_group (blood_group),
    INDEX idx_requests_status (status),
    INDEX idx_requests_urgency (urgency),
    INDEX idx_requests_location (location)
) ENGINE=InnoDB;

-- -----------------------------------------------------------------------------
-- 7. Donations History Table
-- -----------------------------------------------------------------------------
CREATE TABLE donations (
    id INT AUTO_INCREMENT PRIMARY KEY,
    donor_id INT NOT NULL,
    request_id INT NULL,
    blood_group ENUM('A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-') NOT NULL,
    units_donated INT NOT NULL DEFAULT 1,
    donation_date DATE NOT NULL,
    blood_bank_center VARCHAR(160) NOT NULL,
    location VARCHAR(120) NOT NULL,
    status ENUM('Completed', 'Scheduled', 'Deferred') NOT NULL DEFAULT 'Completed',
    hemoglobin_level DECIMAL(4,1) NOT NULL DEFAULT 13.8,
    notes VARCHAR(255) NOT NULL DEFAULT '',
    verified_by_admin_id INT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_donations_donor FOREIGN KEY (donor_id) REFERENCES donors(id) ON DELETE CASCADE,
    CONSTRAINT fk_donations_request FOREIGN KEY (request_id) REFERENCES blood_requests(id) ON DELETE SET NULL,
    CONSTRAINT fk_donations_admin FOREIGN KEY (verified_by_admin_id) REFERENCES admin(id) ON DELETE SET NULL,
    INDEX idx_donations_donor (donor_id),
    INDEX idx_donations_date (donation_date),
    INDEX idx_donations_blood_group (blood_group)
) ENGINE=InnoDB;

-- -----------------------------------------------------------------------------
-- 8. Platform Donor-Patient Messages Table
-- -----------------------------------------------------------------------------
CREATE TABLE donor_messages (
    id INT AUTO_INCREMENT PRIMARY KEY,
    patient_id INT NOT NULL,
    donor_id INT NOT NULL,
    sender_role ENUM('patient', 'donor') NOT NULL,
    subject VARCHAR(150) NOT NULL,
    message TEXT NOT NULL,
    is_read TINYINT(1) NOT NULL DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_messages_patient FOREIGN KEY (patient_id) REFERENCES patients(id) ON DELETE CASCADE,
    CONSTRAINT fk_messages_donor FOREIGN KEY (donor_id) REFERENCES donors(id) ON DELETE CASCADE,
    INDEX idx_messages_donor (donor_id),
    INDEX idx_messages_patient (patient_id)
) ENGINE=InnoDB;

-- -----------------------------------------------------------------------------
-- 9. Contact Us Inquiries Table
-- -----------------------------------------------------------------------------
CREATE TABLE contact_messages (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(120) NOT NULL,
    email VARCHAR(150) NOT NULL,
    phone VARCHAR(20) NOT NULL DEFAULT '',
    subject VARCHAR(150) NOT NULL,
    message TEXT NOT NULL,
    status ENUM('New', 'Reviewed', 'Resolved') NOT NULL DEFAULT 'New',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- =============================================================================
-- SAMPLE SEED DATA (Passwords: Admin@123 | Donor@123 | Patient@123)
-- =============================================================================

-- Users (1 Admin, 8 Donors, 3 Patients)
INSERT INTO users (id, full_name, email, password_hash, role, phone, location, is_active) VALUES
(1, 'Dr. Kavita Deshmukh', 'admin@bloodbank.org', 'scrypt:32768:8:1$6VnJtOYOdhJ43ulS$be576542c395036702f9db3e5bfdf50866035ed30a08c907bdbfe6c964c0391228506a46c6bce9e68cbac6e1ee83b4dd8598122a70854696cf37ef0984ea53d2', 'admin', '+91 98000 11100', 'Bengaluru', 1),
(2, 'Arjun Mehta', 'arjun.mehta@example.com', 'scrypt:32768:8:1$FxX0XPb9BF5ywmbS$b47f9bd879be4f789a388828c14b547591e9afcb63dd2fba4084cd02724d8f5b5930899ab40787017449a1e79049b71558d71b8467ab891b0b9de43561335fcf', 'donor', '+91 98450 22331', 'Bengaluru', 1),
(3, 'Priya Sharma', 'priya.sharma@example.com', 'scrypt:32768:8:1$FxX0XPb9BF5ywmbS$b47f9bd879be4f789a388828c14b547591e9afcb63dd2fba4084cd02724d8f5b5930899ab40787017449a1e79049b71558d71b8467ab891b0b9de43561335fcf', 'donor', '+91 98201 44552', 'Mumbai', 1),
(4, 'Rohan Verma', 'rohan.verma@example.com', 'scrypt:32768:8:1$FxX0XPb9BF5ywmbS$b47f9bd879be4f789a388828c14b547591e9afcb63dd2fba4084cd02724d8f5b5930899ab40787017449a1e79049b71558d71b8467ab891b0b9de43561335fcf', 'donor', '+91 98112 66773', 'Delhi', 1),
(5, 'Sneha Nair', 'sneha.nair@example.com', 'scrypt:32768:8:1$FxX0XPb9BF5ywmbS$b47f9bd879be4f789a388828c14b547591e9afcb63dd2fba4084cd02724d8f5b5930899ab40787017449a1e79049b71558d71b8467ab891b0b9de43561335fcf', 'donor', '+91 98401 77884', 'Chennai', 1),
(6, 'Vikram Rao', 'vikram.rao@example.com', 'scrypt:32768:8:1$FxX0XPb9BF5ywmbS$b47f9bd879be4f789a388828c14b547591e9afcb63dd2fba4084cd02724d8f5b5930899ab40787017449a1e79049b71558d71b8467ab891b0b9de43561335fcf', 'donor', '+91 98490 88995', 'Hyderabad', 1),
(7, 'Ananya Iyer', 'ananya.iyer@example.com', 'scrypt:32768:8:1$FxX0XPb9BF5ywmbS$b47f9bd879be4f789a388828c14b547591e9afcb63dd2fba4084cd02724d8f5b5930899ab40787017449a1e79049b71558d71b8467ab891b0b9de43561335fcf', 'donor', '+91 98230 99006', 'Pune', 1),
(8, 'Kabir Das', 'kabir.das@example.com', 'scrypt:32768:8:1$FxX0XPb9BF5ywmbS$b47f9bd879be4f789a388828c14b547591e9afcb63dd2fba4084cd02724d8f5b5930899ab40787017449a1e79049b71558d71b8467ab891b0b9de43561335fcf', 'donor', '+91 98300 10117', 'Kolkata', 1),
(9, 'Meera Joshi', 'meera.joshi@example.com', 'scrypt:32768:8:1$FxX0XPb9BF5ywmbS$b47f9bd879be4f789a388828c14b547591e9afcb63dd2fba4084cd02724d8f5b5930899ab40787017449a1e79049b71558d71b8467ab891b0b9de43561335fcf', 'donor', '+91 99001 11228', 'Bengaluru', 1),
(10, 'Rahul Kapoor', 'rahul.kapoor@example.com', 'scrypt:32768:8:1$jFDLOg5QDfhjSGuh$f8b993eccb33c088b69d19aa03163ff7ba039084c739521c7c9177b532b70a2203fb6a857e5fda06b0e2c5832101c037bb5d0cbadcc25c99257c943cb9a81899', 'patient', '+91 97400 22110', 'Bengaluru', 1),
(11, 'Divya Patel', 'divya.patel@example.com', 'scrypt:32768:8:1$jFDLOg5QDfhjSGuh$f8b993eccb33c088b69d19aa03163ff7ba039084c739521c7c9177b532b70a2203fb6a857e5fda06b0e2c5832101c037bb5d0cbadcc25c99257c943cb9a81899', 'patient', '+91 97250 33221', 'Mumbai', 1),
(12, 'Sanjay Gupta', 'sanjay.gupta@example.com', 'scrypt:32768:8:1$jFDLOg5QDfhjSGuh$f8b993eccb33c088b69d19aa03163ff7ba039084c739521c7c9177b532b70a2203fb6a857e5fda06b0e2c5832101c037bb5d0cbadcc25c99257c943cb9a81899', 'patient', '+91 98104 44332', 'Delhi', 1);

-- Admin profile
INSERT INTO admin (id, user_id, admin_title, department, employee_code) VALUES
(1, 1, 'Chief Blood Bank Officer', 'Emergency Blood Logistics & Verification', 'EMP-BB-001');

-- Donor profiles
INSERT INTO donors (id, user_id, blood_group, age, gender, weight_kg, location, address, phone, availability, last_donation_date, medical_notes, is_verified, total_donations) VALUES
(1, 2, 'O+', 27, 'Male', 72.50, 'Bengaluru', 'Indiranagar 100ft Road, Bengaluru', '+91 98450 22331', 'Available', DATE_SUB(CURDATE(), INTERVAL 110 DAY), 'Regular voluntary donor, non-smoker, normal BP.', 1, 4),
(2, 3, 'A+', 24, 'Female', 58.00, 'Mumbai', 'Bandra West, Mumbai', '+91 98201 44552', 'Available', DATE_SUB(CURDATE(), INTERVAL 98 DAY), 'Cleared routine CBC screening.', 1, 2),
(3, 4, 'B+', 31, 'Male', 78.00, 'Delhi', 'Rohini Sector 11, New Delhi', '+91 98112 66773', 'Available', DATE_SUB(CURDATE(), INTERVAL 145 DAY), 'Available for emergency trauma calls.', 1, 3),
(4, 5, 'AB-', 29, 'Female', 61.50, 'Chennai', 'Adyar Main Road, Chennai', '+91 98401 77884', 'Available', DATE_SUB(CURDATE(), INTERVAL 160 DAY), 'Rare AB- platelet & whole blood donor.', 1, 2),
(5, 6, 'O-', 34, 'Male', 75.00, 'Hyderabad', 'Jubilee Hills, Hyderabad', '+91 98490 88995', 'Available', DATE_SUB(CURDATE(), INTERVAL 130 DAY), 'Universal negative donor, active emergency responder.', 1, 3),
(6, 7, 'A-', 22, 'Female', 55.50, 'Pune', 'Kothrud, Pune', '+91 98230 99006', 'Available', NULL, 'First-time registered donor awaiting verification.', 0, 0),
(7, 8, 'B-', 36, 'Male', 70.00, 'Kolkata', 'Salt Lake Sector V, Kolkata', '+91 98300 10117', 'Unavailable', DATE_SUB(CURDATE(), INTERVAL 25 DAY), 'Recently donated; eligible again in 65 days.', 1, 1),
(8, 9, 'AB+', 26, 'Female', 60.00, 'Bengaluru', 'Koramangala 4th Block, Bengaluru', '+91 99001 11228', 'Available', DATE_SUB(CURDATE(), INTERVAL 120 DAY), 'Healthy, willing to donate within 5 km radius.', 1, 2);

-- Patient profiles
INSERT INTO patients (id, user_id, blood_group, age, gender, location, hospital_name, phone, emergency_contact, medical_condition) VALUES
(1, 10, 'O+', 42, 'Male', 'Bengaluru', 'Manipal Hospital, Old Airport Road', '+91 97400 22110', '+91 97400 22111', 'Scheduled orthopedic surgery support'),
(2, 11, 'A+', 35, 'Female', 'Mumbai', 'Lilavati Hospital, Bandra', '+91 97250 33221', '+91 97250 33229', 'Post-operative hemoglobin support'),
(3, 12, 'O-', 54, 'Male', 'Delhi', 'AIIMS Trauma Center, New Delhi', '+91 98104 44332', '+91 98104 44339', 'Emergency cardiac procedure requirement');

-- Blood Inventory (All 8 blood groups)
INSERT INTO blood_inventory (blood_group, units_available, min_threshold, center_name) VALUES
('A+', 24, 8, 'LifePulse Central Blood Bank'),
('A-', 7, 5, 'LifePulse Central Blood Bank'),
('B+', 28, 8, 'LifePulse Central Blood Bank'),
('B-', 6, 5, 'LifePulse Central Blood Bank'),
('AB+', 14, 5, 'LifePulse Central Blood Bank'),
('AB-', 4, 5, 'LifePulse Central Blood Bank'),
('O+', 32, 10, 'LifePulse Central Blood Bank'),
('O-', 5, 6, 'LifePulse Central Blood Bank');

-- Blood Requests
INSERT INTO blood_requests (id, patient_id, donor_id, requester_name, requester_email, blood_group, units_needed, urgency, hospital_name, location, contact_phone, required_date, reason, status, donor_response_note, admin_note) VALUES
(1, 1, 1, 'Rahul Kapoor', 'rahul.kapoor@example.com', 'O+', 2, 'Urgent', 'Manipal Hospital, Old Airport Road', 'Bengaluru', '+91 97400 22110', DATE_ADD(CURDATE(), INTERVAL 1 DAY), 'Orthopedic surgery standby requirement', 'Pending', '', 'Prioritized for Bengaluru hub'),
(2, 2, 2, 'Divya Patel', 'divya.patel@example.com', 'A+', 1, 'Normal', 'Lilavati Hospital, Bandra', 'Mumbai', '+91 97250 33221', DATE_ADD(CURDATE(), INTERVAL 3 DAY), 'Scheduled transfusion support', 'Accepted', 'Happy to donate tomorrow morning at 10 AM.', 'Donor confirmed'),
(3, 3, 5, 'Sanjay Gupta', 'sanjay.gupta@example.com', 'O-', 2, 'Critical', 'AIIMS Trauma Center, New Delhi', 'Delhi', '+91 98104 44332', CURDATE(), 'Immediate trauma emergency - O- universal red cells', 'Pending', '', 'Critical alert broadcast active'),
(4, 1, NULL, 'Rahul Kapoor', 'rahul.kapoor@example.com', 'AB+', 1, 'Normal', 'Apollo Specialty Hospital', 'Bengaluru', '+91 97400 22110', DATE_ADD(CURDATE(), INTERVAL 5 DAY), 'Family member thalassemia care', 'Pending', '', ''),
(5, 2, 2, 'Divya Patel', 'divya.patel@example.com', 'A+', 1, 'Urgent', 'Kokilaben Dhirubhai Ambani Hospital', 'Mumbai', '+91 97250 33221', DATE_SUB(CURDATE(), INTERVAL 14 DAY), 'Emergency post-surgery care', 'Fulfilled', 'Donation completed cleanly.', 'Verified and inventory balanced'),
(6, 3, NULL, 'Sanjay Gupta', 'sanjay.gupta@example.com', 'B+', 3, 'Critical', 'Max Super Specialty Hospital', 'Delhi', '+91 98104 44332', DATE_ADD(CURDATE(), INTERVAL 1 DAY), 'ICU trauma transfusion', 'Pending', '', 'Urgent coordination underway'),
(7, 1, 1, 'Rahul Kapoor', 'rahul.kapoor@example.com', 'O+', 1, 'Normal', 'St. Johns Medical College', 'Bengaluru', '+91 97400 22110', DATE_SUB(CURDATE(), INTERVAL 40 DAY), 'Previous transfusion support', 'Fulfilled', 'Glad to help.', 'Completed');

-- Donations History
INSERT INTO donations (donor_id, request_id, blood_group, units_donated, donation_date, blood_bank_center, location, status, hemoglobin_level, notes, verified_by_admin_id) VALUES
(1, 7, 'O+', 1, DATE_SUB(CURDATE(), INTERVAL 110 DAY), 'LifePulse Central Blood Bank', 'Bengaluru', 'Completed', 14.4, 'Smooth whole blood donation', 1),
(1, NULL, 'O+', 1, DATE_SUB(CURDATE(), INTERVAL 210 DAY), 'Red Cross Regional Center', 'Bengaluru', 'Completed', 14.1, 'Voluntary camp donation', 1),
(2, 5, 'A+', 1, DATE_SUB(CURDATE(), INTERVAL 98 DAY), 'Mumbai Metro Blood Center', 'Mumbai', 'Completed', 13.2, 'Fulfilled urgent hospital request', 1),
(3, NULL, 'B+', 1, DATE_SUB(CURDATE(), INTERVAL 145 DAY), 'AIIMS Blood Bank', 'Delhi', 'Completed', 14.8, 'Voluntary donor drive', 1),
(4, NULL, 'AB-', 1, DATE_SUB(CURDATE(), INTERVAL 160 DAY), 'Apollo Blood Center', 'Chennai', 'Completed', 13.5, 'Rare blood group reserve', 1),
(5, NULL, 'O-', 1, DATE_SUB(CURDATE(), INTERVAL 130 DAY), 'NIMS Blood Bank', 'Hyderabad', 'Completed', 14.6, 'Emergency standby stock', 1),
(7, NULL, 'B-', 1, DATE_SUB(CURDATE(), INTERVAL 25 DAY), 'Kolkata Medical Blood Bank', 'Kolkata', 'Completed', 14.0, 'Recent donation', 1),
(8, NULL, 'AB+', 1, DATE_SUB(CURDATE(), INTERVAL 120 DAY), 'LifePulse Central Blood Bank', 'Bengaluru', 'Completed', 13.4, 'Plasma & whole blood screening cleared', 1),
(3, NULL, 'B+', 1, DATE_SUB(CURDATE(), INTERVAL 52 DAY), 'Delhi Trauma Blood Bank', 'Delhi', 'Completed', 14.5, 'Monthly community camp', 1),
(5, NULL, 'O-', 1, DATE_SUB(CURDATE(), INTERVAL 12 DAY), 'Hyderabad Red Cross Center', 'Hyderabad', 'Completed', 14.9, 'Critical trauma backup', 1);

-- Donor-Patient Messages
INSERT INTO donor_messages (patient_id, donor_id, sender_role, subject, message, is_read) VALUES
(1, 1, 'patient', 'Urgent O+ Blood Inquiry - Manipal Hospital', 'Hello Arjun, we need 2 units of O+ blood tomorrow at Manipal Hospital, Old Airport Road. Please let us know if you are available to help.', 0),
(2, 2, 'patient', 'Thank you for accepting A+ request', 'Hi Priya, thank you so much for confirming availability for Lilavati Hospital. We will coordinate with the blood bank desk.', 1),
(2, 2, 'donor', 'Re: Thank you for accepting A+ request', 'You are welcome Divya! I will arrive at the blood bank wing at 10:00 AM with my ID.', 0);

-- Contact Us Messages
INSERT INTO contact_messages (name, email, phone, subject, message, status) VALUES
('St. Martha Hospital Blood Desk', 'blooddesk@stmarthas.example.org', '+91 80 2227 5081', 'Hospital Partnership Request', 'We would like to integrate our emergency blood requirement desk with the LifePulse platform.', 'New'),
('Neha Kulkarni', 'neha.k@example.com', '+91 98800 55443', 'Upcoming College Blood Donation Camp', 'Our engineering college wants to host a 150-donor drive next month and record donations here.', 'Reviewed');
