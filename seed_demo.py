"""Демо-данные для «Площадки вакансий».

Запуск:  python seed_demo.py

Скрипт идемпотентный: существующие записи не удаляет и не перезаписывает,
просто добавляет недостающие демо-аккаунты, вакансии и один отклик.
"""

import os
import sqlite3
from datetime import date

from werkzeug.security import generate_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "Project_work.db")
DEMO_PASSWORD = "demo12345"

WORKER = dict(
    email="demo.worker@gmail.com",
    first_name="Нұрдәулет",
    last_name="Қабыл",
    phone="77001234567",
    education="Bachelor",
    experience=3,
    profession="Frontend-әзірлеуші",
    skills="HTML, CSS, JavaScript, React",
    languages="Қазақша, орысша, ағылшынша",
    expected_salary=500000,
    work_schedule="Remote",
)

EMPLOYER = dict(
    company_name='ЖШС "Demo Tech"',
    email="demo.employer@gmail.com",
    phone="77007654321",
    company_address="Алматы, Абай даңғылы 10",
    industry="IT",
    company_description="Платформаны тексеруге арналған демо IT-компания.",
    company_website="https://demo.tech",
    business_registration_number="123456789012",
)

ADMIN = dict(
    email="demo.admin@gmail.com",
    name_admin="Demo әкімші",
)

JOBS = [
    dict(
        work_schedule="Full-Time",
        profession="Frontend-әзірлеуші",
        salary=450000,
        experience=2,
        education="Bachelor",
        working_hours="09:00-18:00",
        job_description="React негізінде жеке кабинет интерфейсін әзірлеу.",
        requirements="HTML, CSS, JavaScript, React, Git",
        benefits="Ресми жұмысқа орналасу, гибридтік кесте.",
    ),
    dict(
        work_schedule="Remote",
        profession="Python-әзірлеуші",
        salary=600000,
        experience=3,
        education="Bachelor",
        working_hours="10:00-19:00",
        job_description="Flask негізінде API әзірлеу және сыртқы сервистермен интеграциялау.",
        requirements="Python, Flask, SQL, REST API",
        benefits="Қашықтан жұмыс, оқуға төлем.",
    ),
    dict(
        work_schedule="Full-Time",
        profession="Сату менеджері",
        salary=300000,
        experience=1,
        education="College",
        working_hours="09:00-18:00",
        job_description="Кіріс өтінімдермен және қолданыстағы клиенттермен жұмыс.",
        requirements="Қарым-қатынас дағдылары, Excel-де сенімді жұмыс",
        benefits="Жалақы + сатудан пайыз.",
    ),
]


def existing_id(cursor, table, email):
    cursor.execute(f"SELECT user_id FROM {table} WHERE email = ?", (email,))
    row = cursor.fetchone()
    return row[0] if row else None


def ensure_worker(cursor):
    worker_id = existing_id(cursor, "workers", WORKER["email"])
    if worker_id:
        return worker_id
    cursor.execute(
        """
        INSERT INTO workers (email, password, first_name, last_name, phone,
                             education, experience, profession, skills, languages,
                             expected_salary, work_schedule)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
        """,
        (
            WORKER["email"],
            generate_password_hash(DEMO_PASSWORD),
            WORKER["first_name"],
            WORKER["last_name"],
            WORKER["phone"],
            WORKER["education"],
            WORKER["experience"],
            WORKER["profession"],
            WORKER["skills"],
            WORKER["languages"],
            WORKER["expected_salary"],
            WORKER["work_schedule"],
        ),
    )
    return cursor.lastrowid


def ensure_employer(cursor):
    employer_id = existing_id(cursor, "employers", EMPLOYER["email"])
    if employer_id:
        return employer_id
    cursor.execute(
        """
        INSERT INTO employers (company_name, email, password, phone, company_address,
                               industry, company_description, company_website,
                               business_registration_number)
        VALUES (?,?,?,?,?,?,?,?,?)
        """,
        (
            EMPLOYER["company_name"],
            EMPLOYER["email"],
            generate_password_hash(DEMO_PASSWORD),
            EMPLOYER["phone"],
            EMPLOYER["company_address"],
            EMPLOYER["industry"],
            EMPLOYER["company_description"],
            EMPLOYER["company_website"],
            EMPLOYER["business_registration_number"],
        ),
    )
    return cursor.lastrowid


def ensure_admin(cursor):
    if existing_id(cursor, "admins", ADMIN["email"]):
        return
    cursor.execute(
        "INSERT INTO admins (email, password, name_admin) VALUES (?,?,?)",
        (ADMIN["email"], generate_password_hash(DEMO_PASSWORD), ADMIN["name_admin"]),
    )


def ensure_job(cursor, employer_id, job):
    cursor.execute(
        "SELECT work_id FROM works WHERE user_id = ? AND profession = ?",
        (employer_id, job["profession"]),
    )
    if cursor.fetchone():
        return None
    cursor.execute(
        """
        INSERT INTO works (work_schedule, profession, salary, experience, education,
                           working_hours, job_description, requirements, benefits, user_id)
        VALUES (?,?,?,?,?,?,?,?,?,?)
        """,
        (
            job["work_schedule"],
            job["profession"],
            job["salary"],
            job["experience"],
            job["education"],
            job["working_hours"],
            job["job_description"],
            job["requirements"],
            job["benefits"],
            employer_id,
        ),
    )
    return cursor.lastrowid


def ensure_application(cursor, worker_id, job_id):
    cursor.execute(
        "SELECT clicked_id FROM clicked WHERE user_id = ? AND work_id = ?",
        (worker_id, job_id),
    )
    if cursor.fetchone():
        return False
    cursor.execute(
        "INSERT INTO clicked (user_id, work_id, wiwtj, click_date) VALUES (?,?,?,?)",
        (
            worker_id,
            job_id,
            "Сәлеметсіз бе! Бұл вакансия қызықтырды, толығырақ талқылауға дайынмын.",
            date.today().isoformat(),
        ),
    )
    return True


def main():
    if not os.path.exists(DB_PATH):
        raise SystemExit(
            "Не найден Project_work.db. Сначала выполните: sqlite3 Project_work.db < schema.sql"
        )

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    worker_id = ensure_worker(cursor)
    employer_id = ensure_employer(cursor)
    ensure_admin(cursor)

    created_jobs = [jid for jid in (ensure_job(cursor, employer_id, job) for job in JOBS) if jid]
    first_job = cursor.execute(
        "SELECT MIN(work_id) FROM works WHERE user_id = ?", (employer_id,)
    ).fetchone()[0]
    applied = ensure_application(cursor, worker_id, first_job)

    conn.commit()
    conn.close()

    print("Демо-данные готовы.")
    print(f"  Соискатель:   {WORKER['email']} / {DEMO_PASSWORD}")
    print(f"  Работодатель: {EMPLOYER['email']} / {DEMO_PASSWORD}")
    print(f"  Админ:        {ADMIN['email']} / {DEMO_PASSWORD}")
    print(f"  Новых вакансий: {len(created_jobs)}, новый отклик: {'да' if applied else 'нет'}")


if __name__ == "__main__":
    main()
