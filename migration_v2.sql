-- ============================================
-- KnowledgeHub — Migration v2
-- Adds: member login, reservations, wishlist,
-- borrow requests, book requests, contact messages,
-- and a couple of helper columns on issues.
--
-- HOW TO RUN:
--   1. Open phpMyAdmin -> click on the "knowledgehub" database
--   2. Click the "SQL" tab
--   3. Paste this whole file's content and click "Go"
-- (Safe to run even if some parts already exist — uses IF NOT EXISTS where possible)
-- ============================================

USE knowledgehub;

-- Let members log in themselves (nullable so old rows keep working)
ALTER TABLE members ADD COLUMN password VARCHAR(255) NULL AFTER email;

-- Track renew / return-request state on an issue
ALTER TABLE issues ADD COLUMN renewed TINYINT(1) DEFAULT 0;
ALTER TABLE issues ADD COLUMN return_requested TINYINT(1) DEFAULT 0;

-- Reservations (when all copies are borrowed)
CREATE TABLE IF NOT EXISTS reservations (
    id INT AUTO_INCREMENT PRIMARY KEY,
    book_id INT NOT NULL,
    member_id INT NOT NULL,
    reserved_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    queue_position INT DEFAULT 1,
    status ENUM('pending','ready','completed','cancelled') DEFAULT 'pending',
    FOREIGN KEY (book_id) REFERENCES books(id) ON DELETE CASCADE,
    FOREIGN KEY (member_id) REFERENCES members(id) ON DELETE CASCADE
);

-- Wishlist
CREATE TABLE IF NOT EXISTS wishlist (
    id INT AUTO_INCREMENT PRIMARY KEY,
    member_id INT NOT NULL,
    book_id INT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY unique_wish (member_id, book_id),
    FOREIGN KEY (member_id) REFERENCES members(id) ON DELETE CASCADE,
    FOREIGN KEY (book_id) REFERENCES books(id) ON DELETE CASCADE
);

-- Borrow requests (member asks to borrow -> admin approves -> becomes a real issue)
CREATE TABLE IF NOT EXISTS borrow_requests (
    id INT AUTO_INCREMENT PRIMARY KEY,
    book_id INT NOT NULL,
    member_id INT NOT NULL,
    request_date DATE NOT NULL,
    status ENUM('pending','approved','rejected') DEFAULT 'pending',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (book_id) REFERENCES books(id) ON DELETE CASCADE,
    FOREIGN KEY (member_id) REFERENCES members(id) ON DELETE CASCADE
);

-- Book requests (member asks the library to buy a book it doesn't own)
CREATE TABLE IF NOT EXISTS book_requests (
    id INT AUTO_INCREMENT PRIMARY KEY,
    member_id INT NOT NULL,
    book_name VARCHAR(200) NOT NULL,
    author_name VARCHAR(150),
    reason TEXT,
    status ENUM('pending','purchased','rejected') DEFAULT 'pending',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (member_id) REFERENCES members(id) ON DELETE CASCADE
);

-- Contact form messages from the public site
CREATE TABLE IF NOT EXISTS contact_messages (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    email VARCHAR(100) NOT NULL,
    subject VARCHAR(200),
    message TEXT NOT NULL,
    status ENUM('new','read') DEFAULT 'new',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
