-- Схема БД для «Площадки вакансий» (Project_work.db)
-- SQLite. Выполнить один раз: sqlite3 Project_work.db < schema.sql

CREATE TABLE IF NOT EXISTS employers (
    user_id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_name TEXT NOT NULL,
    email TEXT UNIQUE NOT NULL,
    password TEXT NOT NULL,
    phone INTEGER UNIQUE,
    company_address TEXT,
    industry TEXT,
    company_description TEXT,
    company_website TEXT,
    business_registration_number INTEGER UNIQUE NOT NULL
);

CREATE TABLE IF NOT EXISTS workers (
    user_id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT UNIQUE NOT NULL,
    password TEXT NOT NULL,
    first_name TEXT NOT NULL,
    last_name TEXT NOT NULL,
    phone INTEGER UNIQUE,
    education TEXT,
    experience INTEGER,
    profession TEXT,
    skills TEXT,
    languages TEXT,
    expected_salary INTEGER,
    work_schedule TEXT
);

CREATE TABLE IF NOT EXISTS works (
    work_id INTEGER PRIMARY KEY AUTOINCREMENT,
    work_schedule TEXT,
    profession TEXT NOT NULL,
    salary INTEGER,
    experience INTEGER,
    education TEXT,
    working_hours NUMERIC,
    job_description TEXT,
    requirements TEXT,
    benefits TEXT,
    user_id INTEGER REFERENCES employers (user_id)
);

CREATE TABLE IF NOT EXISTS admins (
    user_id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL UNIQUE,
    password TEXT NOT NULL,
    name_admin TEXT
);

CREATE TABLE IF NOT EXISTS clicked (
    clicked_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER REFERENCES workers (user_id),
    work_id INTEGER REFERENCES works (work_id),
    wiwtj TEXT,
    click_date NUMERIC
);
