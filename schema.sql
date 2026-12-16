CREATE DATABASE IF NOT EXISTS study_lab;
USE study_lab;

-- Student table name is singular: student
CREATE TABLE IF NOT EXISTS student (
    stuno VARCHAR(50) NOT NULL PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    date_of_birth DATE,
    major VARCHAR(100),
    year INT,
    email VARCHAR(100),
    phone VARCHAR(20),
    status ENUM('Still Learning', 'Graduated', 'Change Major')
        NOT NULL DEFAULT 'Still Learning'
);

-- Teacher table name is plural: teachers
CREATE TABLE IF NOT EXISTS teachers (
    teacher_id VARCHAR(20) NOT NULL PRIMARY KEY,
    teacher_name VARCHAR(100) NOT NULL,
    date_of_birth DATE,
    email VARCHAR(100),
    phone VARCHAR(20),
    major VARCHAR(10),
    work_year INT,
    teach_year VARCHAR(20),
    status ENUM('Teaching', 'Stopped')
        DEFAULT 'Teaching',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Login accounts table for authentication
CREATE TABLE IF NOT EXISTS login (
    id INT AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(50) NOT NULL UNIQUE,
    email VARCHAR(100) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
  