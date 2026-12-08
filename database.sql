-- ============================================
-- KnowledgeHub Library Management System
-- MySQL Database Schema
-- ============================================

CREATE DATABASE IF NOT EXISTS knowledgehub;
USE knowledgehub;

-- ---------------------------
-- Admins
-- ---------------------------
CREATE TABLE admins (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    email VARCHAR(100) UNIQUE NOT NULL,
    password VARCHAR(255) NOT NULL,
    phone VARCHAR(20),
    photo VARCHAR(255) DEFAULT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ---------------------------
-- Categories
-- ---------------------------
CREATE TABLE categories (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) UNIQUE NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ---------------------------
-- Authors
-- ---------------------------
CREATE TABLE authors (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(150) NOT NULL,
    country VARCHAR(100),
    biography TEXT,
    photo VARCHAR(255) DEFAULT NULL
);

-- ---------------------------
-- Publishers
-- ---------------------------
CREATE TABLE publishers (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(150) NOT NULL,
    email VARCHAR(100),
    phone VARCHAR(20),
    website VARCHAR(150)
);

-- ---------------------------
-- Members (Students)
-- ---------------------------
CREATE TABLE members (
    id INT AUTO_INCREMENT PRIMARY KEY,
    student_id VARCHAR(50) UNIQUE NOT NULL,
    name VARCHAR(100) NOT NULL,
    department VARCHAR(100),
    semester VARCHAR(20),
    phone VARCHAR(20),
    email VARCHAR(100),
    photo VARCHAR(255) DEFAULT NULL,
    fine DECIMAL(10,2) DEFAULT 0.00,
    status ENUM('active','suspended') DEFAULT 'active',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ---------------------------
-- Books
-- ---------------------------
CREATE TABLE books (
    id INT AUTO_INCREMENT PRIMARY KEY,
    book_code VARCHAR(20) UNIQUE NOT NULL,      -- e.g. B0001
    name VARCHAR(200) NOT NULL,
    isbn VARCHAR(50),
    author_id INT,
    publisher_id INT,
    category_id INT,
    edition VARCHAR(50),
    language VARCHAR(50),
    pages INT,
    quantity INT DEFAULT 1,
    available_quantity INT DEFAULT 1,
    shelf_number VARCHAR(50),
    description TEXT,
    cover_image VARCHAR(255) DEFAULT NULL,
    qr_code VARCHAR(255) DEFAULT NULL,
    status ENUM('active','inactive') DEFAULT 'active',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (author_id) REFERENCES authors(id) ON DELETE SET NULL,
    FOREIGN KEY (publisher_id) REFERENCES publishers(id) ON DELETE SET NULL,
    FOREIGN KEY (category_id) REFERENCES categories(id) ON DELETE SET NULL
);

-- ---------------------------
-- Issues (Borrow / Return records)
-- ---------------------------
CREATE TABLE issues (
    id INT AUTO_INCREMENT PRIMARY KEY,
    book_id INT NOT NULL,
    member_id INT NOT NULL,
    issue_date DATE NOT NULL,
    due_date DATE NOT NULL,
    return_date DATE DEFAULT NULL,
    fine_per_day DECIMAL(10,2) DEFAULT 5.00,
    fine_total DECIMAL(10,2) DEFAULT 0.00,
    status ENUM('issued','returned','overdue') DEFAULT 'issued',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (book_id) REFERENCES books(id) ON DELETE CASCADE,
    FOREIGN KEY (member_id) REFERENCES members(id) ON DELETE CASCADE
);

-- ---------------------------
-- Activity Log
-- ---------------------------
CREATE TABLE activity_log (
    id INT AUTO_INCREMENT PRIMARY KEY,
    admin_name VARCHAR(100),
    action VARCHAR(255) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ---------------------------
-- Settings
-- ---------------------------
CREATE TABLE settings (
    id INT AUTO_INCREMENT PRIMARY KEY,
    library_name VARCHAR(150) DEFAULT 'KnowledgeHub',
    address VARCHAR(255),
    phone VARCHAR(20),
    email VARCHAR(100),
    fine_per_day DECIMAL(10,2) DEFAULT 5.00,
    borrow_limit INT DEFAULT 3,
    max_borrow_days INT DEFAULT 14,
    logo VARCHAR(255) DEFAULT NULL
);

-- ---------------------------
-- Seed data
-- ---------------------------

-- NOTE: The default admin account is created by running seed_admin.py
-- (see project instructions) so the password is properly hashed.

INSERT INTO categories (name) VALUES
('Computer Science'), ('Fiction'), ('Mathematics'), ('History'), ('Business');

INSERT INTO settings (library_name, address, phone, email, fine_per_day, borrow_limit, max_borrow_days)
VALUES ('KnowledgeHub', 'University Road, Dhaka', '01700000000', 'info@knowledgehub.com', 5.00, 3, 14);
