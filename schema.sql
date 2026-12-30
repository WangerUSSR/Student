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

-- Persistent ID counters: deleted records and major/year changes never reuse IDs
CREATE TABLE IF NOT EXISTS student_id_sequence (
    major VARCHAR(10) NOT NULL,
    year INT NOT NULL,
    last_number INT UNSIGNED NOT NULL DEFAULT 0,
    PRIMARY KEY (major, year)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS teacher_id_sequence (
    major VARCHAR(10) NOT NULL,
    work_year INT NOT NULL,
    last_number INT UNSIGNED NOT NULL DEFAULT 0,
    PRIMARY KEY (major, work_year)
) ENGINE=InnoDB;

-- Login accounts table for authentication
CREATE TABLE IF NOT EXISTS login (
    id INT AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(50) NOT NULL UNIQUE,
    email VARCHAR(100) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    profile_photo VARCHAR(255) NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- If upgrading an existing database created before profile photos were added:
-- ALTER TABLE login ADD COLUMN profile_photo VARCHAR(255) NULL;

-- Track failed login attempts for temporary account lockout
CREATE TABLE IF NOT EXISTS login_attempts (
    identifier_hash CHAR(64) NOT NULL PRIMARY KEY,
    failed_attempts INT UNSIGNED NOT NULL DEFAULT 0,
    lock_level TINYINT UNSIGNED NOT NULL DEFAULT 0,
    locked_until DATETIME NULL,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- New student and teacher submissions remain private until an admin approves them.
CREATE TABLE IF NOT EXISTS pending_registrations (
    pending_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    person_type ENUM('student', 'teacher') NOT NULL,
    name VARCHAR(100) NOT NULL,
    date_of_birth DATE NULL,
    email VARCHAR(100) NULL,
    phone VARCHAR(20) NULL,
    major VARCHAR(10) NOT NULL,
    student_year INT NULL,
    work_year INT NULL,
    teach_year VARCHAR(20) NULL,
    status VARCHAR(30) NOT NULL,
    submitted_by VARCHAR(50) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- Academic year date setup for the 1-year timetable.
CREATE TABLE IF NOT EXISTS timetable_settings (
    setting_id INT NOT NULL PRIMARY KEY,
    academic_year VARCHAR(30) NOT NULL,
    start_date DATE NOT NULL,
    end_date DATE NOT NULL,
    updated_by VARCHAR(50) NOT NULL DEFAULT 'admin',
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT chk_settings_dates CHECK (end_date >= start_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Admin-managed 1-year weekly timetable (Mon-Fri, 4 parts per day) linked to existing teachers.
CREATE TABLE IF NOT EXISTS schedules (
    schedule_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    academic_year VARCHAR(30) NOT NULL,
    start_date DATE NOT NULL,
    end_date DATE NOT NULL,
    day_of_week ENUM('Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday') NOT NULL,
    part_number TINYINT UNSIGNED NOT NULL,
    subject VARCHAR(120) NOT NULL,
    teacher_id VARCHAR(20) NOT NULL,
    major VARCHAR(10) NOT NULL,
    year_level VARCHAR(20) NOT NULL,
    room VARCHAR(50) NULL,
    notes VARCHAR(255) NULL,
    created_by VARCHAR(50) NOT NULL DEFAULT 'admin',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uq_timetable_slot
        (academic_year, day_of_week, part_number, major, year_level),
    KEY idx_timetable_lookup (academic_year, major, year_level),
    KEY idx_timetable_teacher (academic_year, day_of_week, part_number, teacher_id),
    CONSTRAINT chk_schedule_part CHECK (part_number BETWEEN 1 AND 4),
    CONSTRAINT chk_schedule_dates CHECK (end_date >= start_date),
    CONSTRAINT fk_schedules_teacher
        FOREIGN KEY (teacher_id) REFERENCES teachers(teacher_id)
        ON UPDATE CASCADE ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
  