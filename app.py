import os
from datetime import date
from functools import wraps

from flask import (
    Flask,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from database import execute_query, fetch_all, fetch_one

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-change-me")

ROLE_TABLES = ("workers", "employers", "admins")

# значения‑справочники, которые хранятся в БД по-английски, но показываются по-казахски
KK_LABELS = {
    "High School": "Орта мектеп",
    "College": "Колледж",
    "Bachelor": "Бакалавр",
    "Master": "Магистр",
    "PhD": "PhD",
    "Full-Time": "Толық күн",
    "Part-Time": "Жарты күн",
    "Remote": "Қашықтан",
    "Flexible": "Икемді",
    "IT": "Ақпараттық технологиялар",
    "Construction": "Құрылыс",
    "Marketing": "Маркетинг",
    "Finance": "Қаржы",
    "Healthcare": "Денсаулық сақтау",
    "Education": "Білім беру",
    "Service": "Қызмет көрсету",
}


@app.template_filter("kk")
def kk_label(value):
    if value is None:
        return ""
    return KK_LABELS.get(str(value).strip(), value)

WORKER_FIELDS = (
    "email",
    "password",
    "first_name",
    "last_name",
    "phone",
    "education",
    "experience",
    "profession",
    "skills",
    "languages",
    "expected_salary",
    "work_schedule",
)

EMPLOYER_FIELDS = (
    "company_name",
    "email",
    "password",
    "phone",
    "company_address",
    "industry",
    "company_description",
    "company_website",
    "business_registration_number",
)

JOB_FIELDS = (
    "work_schedule",
    "profession",
    "salary",
    "experience",
    "education",
    "working_hours",
    "job_description",
    "requirements",
    "benefits",
)


# --------------------------------------------------------------------------
# Вспомогательные функции
# --------------------------------------------------------------------------

def hash_password(password):
    return generate_password_hash(password)


def is_password_hash(value):
    return bool(value) and value.startswith(("scrypt:", "pbkdf2:"))


def password_matches(stored, given):
    """Поддержка и хэшей, и старых паролей открытым текстом."""
    if not stored:
        return False
    if is_password_hash(stored):
        return check_password_hash(stored, given)
    return stored == given


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            flash("Алдымен аккаунтқа кіріңіз.", "error")
            return redirect(url_for("login"))
        return view(*args, **kwargs)

    return wrapped


def role_required(*allowed_roles):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if "user_id" not in session:
                flash("Алдымен аккаунтқа кіріңіз.", "error")
                return redirect(url_for("login"))
            if session.get("role") not in allowed_roles:
                flash("Бұл бетке кіруге рұқсатыңыз жоқ.", "error")
                return redirect(url_for("profile"))
            return view(*args, **kwargs)

        return wrapped

    return decorator


def current_user_id():
    return session.get("user_id")


def owns_job(job_id):
    """Вакансия принадлежит текущему работодателю (админ может любую)."""
    job = fetch_one("SELECT user_id FROM works WHERE work_id = ?", (job_id,))
    if not job:
        return False
    if session.get("role") == "admins":
        return True
    return session.get("role") == "employers" and job[0] == session.get("user_id")


def form_values(fields):
    return [request.form.get(field, "").strip() for field in fields]


def edited_profile_target(default_role):
    """Кого сохраняем: себя или (для админа) пользователя из формы."""
    if session.get("role") == "admins":
        raw_id = request.form.get("user_id")
        if not raw_id:
            return None, default_role
        try:
            return int(raw_id), default_role
        except ValueError:
            return None, default_role
    return current_user_id(), default_role


def job_to_dict(row):
    company = fetch_one(
        "SELECT company_name FROM employers WHERE user_id = ?", (row[10],)
    )
    return {
        "job_id": row[0],
        "work_schedule": row[1],
        "profession": row[2],
        "salary": row[3],
        "experience": row[4],
        "education": row[5],
        "working_hours": row[6],
        "job_description": row[7],
        "requirements": row[8],
        "benefits": row[9],
        "user_id": row[10],
        "company_name": company[0] if company else "—",
    }


@app.before_request
def normalize_session():
    """Старые сессии хранили user_id списком — приводим к int."""
    user_id = session.get("user_id")
    if isinstance(user_id, (list, tuple)) and user_id:
        session["user_id"] = user_id[0]


# --------------------------------------------------------------------------
# Публичные страницы
# --------------------------------------------------------------------------

@app.route("/")
def home():
    return render_template("2/index.html")


@app.route("/register-select")
def register_select():
    return render_template("2/register-select.html")


@app.route("/worker-register")
def worker_register():
    if "user_id" in session:
        return redirect(url_for("profile"))
    return render_template("2/worker-register.html")


@app.route("/employer-register")
def employer_register():
    if "user_id" in session:
        return redirect(url_for("profile"))
    return render_template("2/employer-register.html")


@app.route("/choose", methods=["POST"])
def choose():
    user_type_reg = request.form.get("action")
    if user_type_reg == "worker":
        return redirect(url_for("worker_register"))
    elif user_type_reg == "employer":
        return redirect(url_for("employer_register"))
    return redirect(url_for("register_select"))


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))


# --------------------------------------------------------------------------
# Регистрация и вход
# --------------------------------------------------------------------------

@app.route("/add_worker", methods=["POST"])
def add_worker():
    values = form_values(WORKER_FIELDS)

    if "user_id" not in session:
        # новая регистрация
        values[1] = hash_password(values[1])
        query = (
            "INSERT INTO workers (email, password, first_name, last_name, phone, "
            "education, experience, profession, skills, languages, expected_salary, "
            "work_schedule) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)"
        )
        if execute_query(query, tuple(values)):
            flash("Сәтті тіркелдіңіз! Енді аккаунтқа кіріңіз.", "success")
            return redirect(url_for("login"))
        flash("Тіркелу сәтсіз: бұл email немесе телефон бұрын тіркелген.", "error")
        return redirect(url_for("worker_register"))

    if session.get("role") not in ("workers", "admins"):
        flash("Бұл — жұмыс іздеушінің формасы.", "error")
        return redirect(url_for("profile"))

    target_id, _ = edited_profile_target("workers")
    if target_id is None:
        flash("Өңдеу үшін пайдаланушы таңдалмаған.", "error")
        return redirect(url_for("profile"))

    if values[1]:
        values[1] = hash_password(values[1])
    else:
        old = fetch_one("SELECT password FROM workers WHERE user_id = ?", (target_id,))
        values[1] = old[0] if old else ""

    query = """
        UPDATE workers
        SET email = ?, password = ?, first_name = ?, last_name = ?, phone = ?,
            education = ?, experience = ?, profession = ?, skills = ?, languages = ?,
            expected_salary = ?, work_schedule = ?
        WHERE user_id = ?
    """
    success = execute_query(query, tuple(values) + (target_id,))
    if not success:
        flash("Профильді сақтау мүмкін болмады: email немесе телефон бұрын тіркелген болуы мүмкін.", "error")
    else:
        flash("Профиль сәтті жаңартылды!", "success")

    if session.get("role") == "admins" and target_id != current_user_id():
        return redirect(url_for("admin_worker", user_id=target_id))
    return redirect(url_for("profile"))


@app.route("/add_employer", methods=["POST"])
def add_employer():
    values = form_values(EMPLOYER_FIELDS)

    if "user_id" not in session:
        values[2] = hash_password(values[2])
        query = (
            "INSERT INTO employers (company_name, email, password, phone, "
            "company_address, industry, company_description, company_website, "
            "business_registration_number) VALUES (?,?,?,?,?,?,?,?,?)"
        )
        if execute_query(query, tuple(values)):
            flash("Сәтті тіркелдіңіз! Енді аккаунтқа кіріңіз.", "success")
            return redirect(url_for("login"))
        flash("Тіркелу сәтсіз: бұл email, телефон немесе БСН бұрын тіркелген.", "error")
        return redirect(url_for("employer_register"))

    if session.get("role") not in ("employers", "admins"):
        flash("Бұл — жұмыс берушінің формасы.", "error")
        return redirect(url_for("profile"))

    target_id, _ = edited_profile_target("employers")
    if target_id is None:
        flash("Өңдеу үшін пайдаланушы таңдалмаған.", "error")
        return redirect(url_for("profile"))

    if values[2]:
        values[2] = hash_password(values[2])
    else:
        old = fetch_one("SELECT password FROM employers WHERE user_id = ?", (target_id,))
        values[2] = old[0] if old else ""

    query = """
        UPDATE employers
        SET company_name = ?, email = ?, password = ?, phone = ?,
            company_address = ?, industry = ?, company_description = ?,
            company_website = ?, business_registration_number = ?
        WHERE user_id = ?
    """
    success = execute_query(query, tuple(values) + (target_id,))
    if not success:
        flash("Профильді сақтау мүмкін болмады: email, телефон немесе БСН бұрын тіркелген болуы мүмкін.", "error")
    else:
        flash("Профиль сәтті жаңартылды!", "success")

    if session.get("role") == "admins" and target_id != current_user_id():
        return redirect(url_for("admin_employer", user_id=target_id))
    return redirect(url_for("profile"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")

        for table in ROLE_TABLES:
            row = fetch_one(
                f"SELECT user_id, password FROM {table} WHERE email = ?", (email,)
            )
            if not row:
                continue

            user_id, stored = row
            if not password_matches(stored, password):
                flash("Құпия сөз қате!", "error")
                return redirect(url_for("login"))

            # старый пароль открытым текстом — сразу сохраняем хэш
            if not is_password_hash(stored):
                execute_query(
                    f"UPDATE {table} SET password = ? WHERE user_id = ?",
                    (hash_password(password), user_id),
                )

            session.clear()
            session["user_id"] = user_id
            session["role"] = table
            return redirect(url_for("profile"))

        flash("Бұл email-мен пайдаланушы табылмады!", "error")
        return redirect(url_for("login"))

    return render_template("2/login.html")


# --------------------------------------------------------------------------
# Кабинет и профиль
# --------------------------------------------------------------------------

@app.route("/profile")
@login_required
def profile():
    role = session["role"]
    user = fetch_one(f"SELECT * FROM {role} WHERE user_id = ?", (current_user_id(),))
    if not user:
        session.clear()
        flash("Аккаунт табылмады, қайта кіріңіз.", "error")
        return redirect(url_for("login"))

    if role == "workers":
        user_data = {
            "user_id": user[0],
            "email": user[1],
            "password": user[2],
            "first_name": user[3],
            "last_name": user[4],
            "phone": user[5],
            "education": user[6],
            "experience": user[7],
            "profession": user[8],
            "skills": user[9],
            "languages": user[10],
            "expected_salary": user[11],
            "work_schedule": user[12],
        }
        return render_template("2/worker-dashboard.html", user=user_data)

    if role == "employers":
        stats = fetch_one(
            """
            SELECT
                (SELECT COUNT(*) FROM clicked c JOIN works w ON w.work_id = c.work_id
                 WHERE w.user_id = ?) AS total_applicants,
                (SELECT COUNT(*) FROM works WHERE user_id = ?) AS total_jobs,
                (SELECT profession FROM works WHERE user_id = ?
                 ORDER BY work_id DESC LIMIT 1) AS job_name,
                (SELECT COUNT(*) FROM clicked c JOIN works w ON w.work_id = c.work_id
                 WHERE w.user_id = ?
                   AND w.work_id = (SELECT work_id FROM works WHERE user_id = ?
                                    ORDER BY work_id DESC LIMIT 1)) AS job_applicants
            """,
            (current_user_id(),) * 5,
        )
        user_data = {
            "user_id": user[0],
            "company_name": user[1],
            "email": user[2],
            "password": user[3],
            "phone": user[4],
            "company_address": user[5],
            "industry": user[6],
            "company_description": user[7],
            "company_website": user[8],
            "business_registration_number": user[9],
            "total_applicants": stats[0] if stats else 0,
            "total_jobs": stats[1] if stats else 0,
            "job_name": (stats[2] if stats else None) or "—",
            "job_applicants": stats[3] if stats else 0,
        }
        return render_template("2/employer-dashboard.html", user=user_data)

    stats = fetch_one(
        """
        SELECT
            (SELECT COUNT(*) FROM workers) AS workers_count,
            (SELECT COUNT(*) FROM employers) AS employers_count,
            (SELECT COUNT(*) FROM works) AS works_count
        """
    )
    user_data = {
        "user_id": user[0],
        "name_admin": user[3],
        "email": user[1],
        "password": user[2],
        "total_workers": stats[0] if stats else 0,
        "total_employers": stats[1] if stats else 0,
        "total_jobs": stats[2] if stats else 0,
    }
    return render_template("2/admin-dashboard.html", user=user_data)


@app.route("/edit_profile")
@app.route("/edit_profile/<int:user_id>/<role>")
@login_required
def edit_profile(user_id=None, role=None):
    if session.get("role") == "admins":
        if user_id is None or role not in ("workers", "employers"):
            return redirect(url_for("admin_index"))
        target_id, target_role = user_id, role
    else:
        target_id, target_role = current_user_id(), session["role"]

    if target_role not in ("workers", "employers"):
        flash("Әкімші профилі мұнда өңделмейді.", "error")
        return redirect(url_for("profile"))

    user = fetch_one(f"SELECT * FROM {target_role} WHERE user_id = ?", (target_id,))
    if not user:
        flash("Пайдаланушы табылмады.", "error")
        return redirect(url_for("profile"))

    if target_role == "workers":
        user_data = {
            "user_id": user[0],
            "email": user[1],
            "password": user[2],
            "first_name": user[3],
            "last_name": user[4],
            "phone": user[5],
            "education": user[6],
            "experience": user[7],
            "profession": user[8],
            "skills": user[9],
            "languages": user[10],
            "expected_salary": user[11],
            "work_schedule": user[12],
        }
        return render_template("2/change_worker_profile.html", user=user_data)

    user_data = {
        "user_id": user[0],
        "company_name": user[1],
        "email": user[2],
        "password": user[3],
        "phone": user[4],
        "company_address": user[5],
        "industry": user[6],
        "company_description": user[7],
        "company_website": user[8],
        "business_registration_number": user[9],
    }
    return render_template("2/change_employer_profile.html", user=user_data)


@app.route("/delete_account", methods=["POST"])
@login_required
def delete_account():
    role = session["role"]
    if role == "admins":
        flash("Әкімші аккаунтын жоюға болмайды.", "error")
        return redirect(url_for("profile"))

    password = request.form.get("password", "")
    row = fetch_one(f"SELECT password FROM {role} WHERE user_id = ?", (current_user_id(),))
    if not row or not password_matches(row[0], password):
        flash("Құпия сөз дұрыс емес!", "error")
        return redirect(url_for("profile"))

    if role == "workers":
        execute_query("DELETE FROM clicked WHERE user_id = ?", (current_user_id(),))
    else:
        execute_query(
            "DELETE FROM clicked WHERE work_id IN "
            "(SELECT work_id FROM works WHERE user_id = ?)",
            (current_user_id(),),
        )
        execute_query("DELETE FROM works WHERE user_id = ?", (current_user_id(),))

    if execute_query(f"DELETE FROM {role} WHERE user_id = ?", (current_user_id(),)):
        session.clear()
        flash("Аккаунтыңыз жойылды.", "success")
        return redirect(url_for("home"))

    flash("Аккаунтты жою мүмкін болмады.", "error")
    return redirect(url_for("profile"))


# --------------------------------------------------------------------------
# Вакансии
# --------------------------------------------------------------------------

@app.route("/job_create")
@role_required("employers")
def job_create():
    return render_template("2/job_create.html")


@app.route("/jobs")
@login_required
def jobs():
    role = session.get("role")
    if role == "employers":
        rows = fetch_all(
            "SELECT * FROM works WHERE user_id = ? ORDER BY work_id DESC",
            (current_user_id(),),
        )
    else:
        rows = fetch_all("SELECT * FROM works ORDER BY work_id DESC")

    return render_template(
        "2/jobs.html", jobs=[job_to_dict(row) for row in rows], role=role
    )


@app.route("/job_details/<int:job_id>")
def job_details(job_id):
    job = fetch_one("SELECT * FROM works WHERE work_id = ?", (job_id,))
    if not job:
        flash("Вакансия табылмады.", "error")
        return redirect(url_for("home"))

    job_data = job_to_dict(job)
    has_applied = False
    clicked_info = None

    if session.get("role") == "workers":
        clicked = fetch_one(
            "SELECT clicked_id, user_id, work_id FROM clicked "
            "WHERE user_id = ? AND work_id = ?",
            (current_user_id(), job_id),
        )
        if clicked:
            has_applied = True
            clicked_info = {"clicked_id": clicked[0]}

    return render_template(
        "2/job-details.html",
        job=job_data,
        role=session.get("role"),
        has_applied=has_applied,
        clicked=clicked_info,
    )


@app.route("/apply/<int:job_id>")
@role_required("workers")
def apply(job_id):
    job = fetch_one(
        "SELECT work_id, profession, salary, experience, user_id FROM works WHERE work_id = ?",
        (job_id,),
    )
    if not job:
        flash("Вакансия табылмады.", "error")
        return redirect(url_for("jobs"))

    already = fetch_one(
        "SELECT clicked_id FROM clicked WHERE user_id = ? AND work_id = ?",
        (current_user_id(), job_id),
    )
    if already:
        flash("Сіз бұл вакансияға өтініш беріп қойғансыз.", "error")
        return redirect(url_for("job_details", job_id=job_id))

    company = fetch_one("SELECT company_name FROM employers WHERE user_id = ?", (job[4],))
    res = {
        "job_id": job[0],
        "user_id": current_user_id(),
        "profession": job[1],
        "company_name": company[0] if company else "—",
        "salary": job[2],
        "experience": job[3],
    }
    return render_template("2/apply.html", res=res, role=session["role"])


@app.route("/applicants/<int:job_id>")
@role_required("employers", "admins")
def applicants(job_id):
    if not owns_job(job_id):
        flash("Бұл сіздің вакансияңыз емес.", "error")
        return redirect(url_for("profile"))

    rows = fetch_all(
        "SELECT clicked_id, user_id, wiwtj, click_date FROM clicked "
        "WHERE work_id = ? ORDER BY click_date DESC",
        (job_id,),
    )
    res = []
    for row in rows:
        worker = fetch_one("SELECT * FROM workers WHERE user_id = ?", (row[1],))
        if not worker:
            continue
        res.append(
            {
                "clicked_id": row[0],
                "email": worker[1],
                "full_name": f"{worker[3]} {worker[4]}",
                "phone": worker[5],
                "education": worker[6],
                "experience": worker[7],
                "profession": worker[8],
                "skills": worker[9],
                "languages": worker[10],
                "expected_salary": worker[11],
                "work_schedule": worker[12],
                "wiwtj": row[2],
                "click_date": row[3],
            }
        )

    view_role = "employers" if session["role"] == "admins" else session["role"]
    return render_template(
        "2/apply.html", res=res, role=view_role, applicants_view=True
    )


@app.route("/send_apply/<int:job_id>", methods=["POST"])
@role_required("workers")
def send_apply(job_id):
    if not fetch_one("SELECT work_id FROM works WHERE work_id = ?", (job_id,)):
        flash("Вакансия табылмады.", "error")
        return redirect(url_for("jobs"))

    already = fetch_one(
        "SELECT clicked_id FROM clicked WHERE user_id = ? AND work_id = ?",
        (current_user_id(), job_id),
    )
    if already:
        flash("Сіз бұл вакансияға өтініш беріп қойғансыз.", "error")
        return redirect(url_for("job_details", job_id=job_id))

    motivation = request.form.get("wiwtj", "").strip()
    if not motivation:
        flash("Өзіңіз туралы бірнеше сөз жазыңыз.", "error")
        return redirect(url_for("apply", job_id=job_id))

    success = execute_query(
        "INSERT INTO clicked (user_id, work_id, wiwtj, click_date) VALUES (?,?,?,?)",
        (current_user_id(), job_id, motivation, date.today().isoformat()),
    )
    if success:
        flash("Өтініш жіберілді!", "success")
        return redirect(url_for("profile"))

    flash("Өтінішті жіберу мүмкін болмады.", "error")
    return redirect(url_for("profile"))


@app.route("/dell_apply/<int:clicked_id>")
@app.route("/dell_apply/<int:user_id>/<int:clicked_id>")
@login_required
def dell_apply(clicked_id, user_id=None):
    row = fetch_one("SELECT user_id FROM clicked WHERE clicked_id = ?", (clicked_id,))
    if not row:
        flash("Өтініш табылмады.", "error")
        return redirect(url_for("profile"))

    allowed = session["role"] == "admins" or (
        session["role"] == "workers" and row[0] == current_user_id()
    )
    if not allowed:
        flash("Бұл өтінішке кіруге рұқсатыңыз жоқ.", "error")
        return redirect(url_for("profile"))

    if execute_query("DELETE FROM clicked WHERE clicked_id = ?", (clicked_id,)):
        flash("Өтініш жойылды.", "success")
    else:
        flash("Өтінішті жою мүмкін болмады.", "error")
    return redirect(url_for("profile"))


@app.route("/dell_job/<int:job_id>")
@login_required
def dell_job(job_id):
    if not owns_job(job_id):
        flash("Бұл сіздің вакансияңыз емес.", "error")
        return redirect(url_for("profile"))

    execute_query("DELETE FROM clicked WHERE work_id = ?", (job_id,))
    if execute_query("DELETE FROM works WHERE work_id = ?", (job_id,)):
        flash("Вакансия жойылды.", "success")
    else:
        flash("Вакансияны жою мүмкін болмады.", "error")
    return redirect(url_for("profile"))


@app.route("/applied_jobs")
@role_required("workers")
def applied_jobs():
    rows = fetch_all(
        "SELECT w.* FROM works w JOIN clicked c ON w.work_id = c.work_id "
        "WHERE c.user_id = ? ORDER BY c.click_date DESC",
        (current_user_id(),),
    )
    return render_template(
        "2/jobs.html",
        jobs=[job_to_dict(row) for row in rows],
        role=session["role"],
        applied=True,
    )


@app.route("/edit_job/<int:job_id>")
@role_required("employers", "admins")
def edit_job(job_id):
    if not owns_job(job_id):
        flash("Бұл сіздің вакансияңыз емес.", "error")
        return redirect(url_for("profile"))

    job = fetch_one("SELECT * FROM works WHERE work_id = ?", (job_id,))
    job_data = {
        "work_id": job[0],
        "work_schedule": job[1],
        "profession": job[2],
        "salary": job[3],
        "experience": job[4],
        "education": job[5],
        "working_hours": job[6],
        "job_description": job[7],
        "requirements": job[8],
        "benefits": job[9],
        "user_id": job[10],
    }
    return render_template("2/change_job.html", job=job_data)


@app.route("/add_job/<int:job_id>", methods=["POST"])
@app.route("/add_job", methods=["POST"])
@role_required("employers", "admins")
def add_job(job_id=None):
    values = form_values(JOB_FIELDS)

    if job_id is None:
        if session["role"] != "employers":
            flash("Вакансияны жұмыс беруші жариялайды.", "error")
            return redirect(url_for("profile"))

        query = (
            "INSERT INTO works (work_schedule, profession, salary, experience, "
            "education, working_hours, job_description, requirements, benefits, user_id) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)"
        )
        if execute_query(query, tuple(values) + (current_user_id(),)):
            flash("Вакансия жарияланды!", "success")
        else:
            flash("Вакансияны сақтау мүмкін болмады.", "error")
        return redirect(url_for("profile"))

    if not owns_job(job_id):
        flash("Бұл сіздің вакансияңыз емес.", "error")
        return redirect(url_for("profile"))

    owner = fetch_one("SELECT user_id FROM works WHERE work_id = ?", (job_id,))
    owner_id = owner[0] if owner else None

    query = """
        UPDATE works
        SET work_schedule = ?, profession = ?, salary = ?, experience = ?,
            education = ?, working_hours = ?, job_description = ?,
            requirements = ?, benefits = ?
        WHERE work_id = ?
    """
    if execute_query(query, tuple(values) + (job_id,)):
        flash("Вакансия жаңартылды!", "success")
    else:
        flash("Вакансияны сақтау мүмкін болмады.", "error")

    if session["role"] == "admins" and owner_id:
        return redirect(url_for("admin_employer", user_id=owner_id))
    return redirect(url_for("profile"))


# --------------------------------------------------------------------------
# Админ-панель
# --------------------------------------------------------------------------

@app.route("/admin_index")
@role_required("admins")
def admin_index():
    employers = fetch_all("SELECT user_id, company_name FROM employers")
    workers = fetch_all("SELECT user_id, first_name, last_name FROM workers")
    return render_template(
        "2/admin_index.html", workers=workers, employers=employers
    )


@app.route("/admin_worker/<int:user_id>")
@role_required("admins")
def admin_worker(user_id):
    worker = fetch_one("SELECT * FROM workers WHERE user_id = ?", (user_id,))
    if not worker:
        flash("Жұмыс іздеуші табылмады.", "error")
        return redirect(url_for("admin_index"))
    applicants = fetch_all("SELECT * FROM clicked WHERE user_id = ?", (user_id,))
    return render_template(
        "2/admin_worker.html", worker=worker, applicants=applicants
    )


@app.route("/admin_employer/<int:user_id>")
@role_required("admins")
def admin_employer(user_id):
    employer = fetch_one("SELECT * FROM employers WHERE user_id = ?", (user_id,))
    if not employer:
        flash("Жұмыс беруші табылмады.", "error")
        return redirect(url_for("admin_index"))
    jobs = fetch_all("SELECT * FROM works WHERE user_id = ?", (user_id,))
    return render_template(
        "2/admin_employer.html", employer=employer, jobs=jobs
    )


if __name__ == "__main__":
    app.run(debug=True)
