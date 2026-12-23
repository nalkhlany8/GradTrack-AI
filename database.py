import sqlite3
import hashlib
import os
from datetime import datetime, timedelta

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "gradtrack.db")


def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db() -> None:
    conn = get_connection()
    cur = conn.cursor()

    cur.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('student', 'supervisor', 'admin')),
            department TEXT DEFAULT 'علوم الحاسوب',
            login_count INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS sessions (
            token TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS projects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            description TEXT NOT NULL,
            student_id INTEGER NOT NULL,
            supervisor_id INTEGER,
            deadline TEXT NOT NULL,
            grade INTEGER DEFAULT NULL,
            section_number TEXT DEFAULT '',
            status TEXT DEFAULT 'active',
            created_at TEXT NOT NULL,
            FOREIGN KEY (student_id) REFERENCES users(id) ON DELETE CASCADE,
            FOREIGN KEY (supervisor_id) REFERENCES users(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            stage TEXT NOT NULL,
            description TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'in_progress', 'completed')),
            priority TEXT NOT NULL DEFAULT 'medium' CHECK(priority IN ('low', 'medium', 'high')),
            deliverable TEXT DEFAULT '',
            due_date TEXT,
            completed_at TEXT DEFAULT NULL,
            FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS supervisor_notes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id INTEGER NOT NULL,
            supervisor_id INTEGER NOT NULL,
            note TEXT NOT NULL,
            rating INTEGER DEFAULT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
            FOREIGN KEY (supervisor_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS activity_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_name TEXT NOT NULL,
            role TEXT NOT NULL,
            action TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        """
    )

    # ترحيل تلقائي لقواعد البيانات القديمة
    user_cols = {r['name'] for r in conn.execute('PRAGMA table_info(users)').fetchall()}
    if 'login_count' not in user_cols:
        conn.execute("ALTER TABLE users ADD COLUMN login_count INTEGER NOT NULL DEFAULT 0")
    project_cols = {r['name'] for r in conn.execute('PRAGMA table_info(projects)').fetchall()}
    if 'section_number' not in project_cols:
        conn.execute("ALTER TABLE projects ADD COLUMN section_number TEXT DEFAULT ''")

    conn.commit()
    seed_data(conn)
    conn.close()


def log_activity(conn: sqlite3.Connection, user_name: str, role: str, action: str) -> None:
    conn.execute(
        "INSERT INTO activity_logs (user_name, role, action, created_at) VALUES (?, ?, ?, ?)",
        (user_name, role, action, datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
    )


def seed_data(conn: sqlite3.Connection) -> None:
    existing = conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
    if existing > 0:
        return

    now = datetime.now()
    now_str = now.strftime("%Y-%m-%d %H:%M:%S")

    users_seed = [
        ("م.  تركي حدادي", "admin@gradtrack.edu", hash_password("admin123"), "admin", "إدارة النظام الأكاديمي", now_str),
        ("د. خالد الغامدي", "doctor@gradtrack.edu", hash_password("doctor123"), "supervisor", "هندسة البرمجيات والذكاء الاصطناعي", now_str),
        ("تركي علي حدادي ", "student@gradtrack.edu", hash_password("student123"), "student", "علوم الحاسوب", now_str),
        ("عمر علي", "omar@gradtrack.edu", hash_password("student123"), "student", "الذكاء الاصطناعي", now_str),
        ("لينا حسن", "lina@gradtrack.edu", hash_password("student123"), "student", "أمن المعلومات", now_str),
    ]

    conn.executemany(
        "INSERT INTO users (full_name, email, password_hash, role, department, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        users_seed,
    )

    supervisor_id = conn.execute("SELECT id FROM users WHERE email = 'doctor@gradtrack.edu'").fetchone()["id"]
    ahmed_id = conn.execute("SELECT id FROM users WHERE email = 'student@gradtrack.edu'").fetchone()["id"]
    omar_id = conn.execute("SELECT id FROM users WHERE email = 'omar@gradtrack.edu'").fetchone()["id"]
    lina_id = conn.execute("SELECT id FROM users WHERE email = 'lina@gradtrack.edu'").fetchone()["id"]

    # Project 1: Ahmed (62.5% completed, 14 days remaining)
    p1_deadline = (now + timedelta(days=14, hours=6)).strftime("%Y-%m-%d %H:%M:%S")
    cur = conn.execute(
        """INSERT INTO projects (title, description, student_id, supervisor_id, deadline, grade, status, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            "منصة ذكية لمتابعة مشاريع التخرج بالذكاء الاصطناعي",
            "نظام ويب متكامل لإدارة مشاريع التخرج مع لوحة مؤشرات تفاعلية، وكيل ذكاء اصطناعي، شات بوت، متصفح ملفات، ومؤثرات WebGL Shader.",
            ahmed_id,
            supervisor_id,
            p1_deadline,
            88,
            "active",
            now_str,
        ),
    )
    p1_id = cur.lastrowid

    p1_tasks = [
        (p1_id, "إعداد مقترح المشروع وخطة العمل", "التحليل والتخطيط", "تحديد المشكلة والأهداف والجدول الزمني.", "completed", "high", "01_Proposal/project_proposal.md", (now - timedelta(days=20)).strftime("%Y-%m-%d"), (now - timedelta(days=21)).strftime("%Y-%m-%d %H:%M")),
        (p1_id, "تصميم معمارية النظام وقاعدة البيانات", "التصميم", "إعداد مخطط ERD وتدفق البيانات.", "completed", "high", "02_Design/database_schema.sql", (now - timedelta(days=12)).strftime("%Y-%m-%d"), (now - timedelta(days=13)).strftime("%Y-%m-%d %H:%M")),
        (p1_id, "بناء نظام الحسابات والصلاحيات الثلاثية", "التنفيذ", "تطوير واجهات وخادم تسجيل الدخول للطالب والمشرف والأدمن.", "completed", "high", "03_Implementation/main_controller.py", (now - timedelta(days=6)).strftime("%Y-%m-%d"), (now - timedelta(days=7)).strftime("%Y-%m-%d %H:%M")),
        (p1_id, "تطوير لوحة بيانات الطالب والرسوم البيانية", "التنفيذ", "عرض نسبة التقدم والمهام المنجزة والعداد التنازلي.", "completed", "medium", "static/js/charts.js", (now - timedelta(days=3)).strftime("%Y-%m-%d"), (now - timedelta(days=3)).strftime("%Y-%m-%d %H:%M")),
        (p1_id, "دمج المؤثر البصري WebGL GLSL Shader", "التنفيذ", "برمجة شادر تفاعلي يستجيب لحالة التقدم وحركة المؤشر.", "completed", "medium", "03_Implementation/visualizer.glsl", (now - timedelta(days=1)).strftime("%Y-%m-%d"), (now - timedelta(days=1)).strftime("%Y-%m-%d %H:%M")),
        (p1_id, "ربط وكيل الذكاء الاصطناعي والشات بوت", "التنفيذ", "تحليل حالة الطالب تلقائياً وتوليد التوصيات الذكية.", "in_progress", "high", "ai_engine.py", (now + timedelta(days=4)).strftime("%Y-%m-%d"), None),
        (p1_id, "اختبار النظام وتوثيق النتائج", "الاختبار", "تنفيذ اختبارات الأداء والتكامل وتوثيق الأخطاء.", "pending", "medium", "04_Testing_Report/test_results.md", (now + timedelta(days=9)).strftime("%Y-%m-%d"), None),
        (p1_id, "إعداد العرض النهائي والتقرير الأكاديمي", "التسليم النهائي", "مراجعة التقرير النهائي وتجهيز شرائح المناقشة.", "pending", "high", "Final_Presentation.pdf", (now + timedelta(days=13)).strftime("%Y-%m-%d"), None),
    ]
    conn.executemany(
        """INSERT INTO tasks (project_id, title, stage, description, status, priority, deliverable, due_date, completed_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        p1_tasks,
    )

    # Project 2: Omar (0% completed - demonstrates "لم ينجز شيئاً بعد" & urgent AI alerts!)
    p2_deadline = (now + timedelta(days=5, hours=12)).strftime("%Y-%m-%d %H:%M:%S")
    cur = conn.execute(
        """INSERT INTO projects (title, description, student_id, supervisor_id, deadline, grade, status, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            "منصة تحليل الصور الطبية بالرؤية الحاسوبية",
            "تطبيق ذكي لمساعدة الأطباء في قراءة صور الأشعة باستخدام نماذج التعلم العميق.",
            omar_id,
            supervisor_id,
            p2_deadline,
            None,
            "at_risk",
            now_str,
        ),
    )
    p2_id = cur.lastrowid

    p2_tasks = [
        (p2_id, "تسليم مقترح المشروع المعتمد", "التحليل والتخطيط", "صياغة أهداف المشروع ومجموعة البيانات.", "in_progress", "high", "proposal_v1.pdf", (now - timedelta(days=2)).strftime("%Y-%m-%d"), None),
        (p2_id, "تجهيز وتنظيف مجموعة البيانات الطبية", "التصميم", "تجميع الصور وتقسيمها للتدريب والاختبار.", "pending", "high", "dataset_pipeline.py", (now + timedelta(days=1)).strftime("%Y-%m-%d"), None),
        (p2_id, "تدريب نموذج التصنيف الأولي", "التنفيذ", "بناء شبكة CNN وقياس الدقة الأولية.", "pending", "high", "train_model.py", (now + timedelta(days=3)).strftime("%Y-%m-%d"), None),
        (p2_id, "بناء واجهة الويب لعرض النتائج", "التنفيذ", "تطوير واجهة رفع الصور وعرض التشخيص.", "pending", "medium", "web_ui/", (now + timedelta(days=4)).strftime("%Y-%m-%d"), None),
        (p2_id, "اختبار الدقة وتوثيق التقرير", "التسليم النهائي", "إعداد تقرير النتائج النهائي.", "pending", "medium", "final_report.pdf", (now + timedelta(days=5)).strftime("%Y-%m-%d"), None),
    ]
    conn.executemany(
        """INSERT INTO tasks (project_id, title, stage, description, status, priority, deliverable, due_date, completed_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        p2_tasks,
    )

    # Project 3: Lina (83.3% completed - ahead of schedule)
    p3_deadline = (now + timedelta(days=20, hours=3)).strftime("%Y-%m-%d %H:%M:%S")
    cur = conn.execute(
        """INSERT INTO projects (title, description, student_id, supervisor_id, deadline, grade, status, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            "نظام تتبع سلاسل الإمداد بتقنية البلوكتشين",
            "منصة لا مركزية لتوثيق حركة المنتجات الغذائية والدوائية والتحقق من مصدرها.",
            lina_id,
            supervisor_id,
            p3_deadline,
            95,
            "active",
            now_str,
        ),
    )
    p3_id = cur.lastrowid

    p3_tasks = [
        (p3_id, "تحليل المتطلبات والعقود الذكية", "التحليل والتخطيط", "تحديد أطراف السلسلة وصلاحياتها.", "completed", "high", "requirements.md", (now - timedelta(days=25)).strftime("%Y-%m-%d"), (now - timedelta(days=26)).strftime("%Y-%m-%d %H:%M")),
        (p3_id, "تصميم بنية العقد الذكي", "التصميم", "كتابة مواصفات العقود الذكية.", "completed", "high", "smart_contract_spec.md", (now - timedelta(days=18)).strftime("%Y-%m-%d"), (now - timedelta(days=19)).strftime("%Y-%m-%d %H:%M")),
        (p3_id, "تطوير العقد الذكي واختباره محلياً", "التنفيذ", "برمجة دوال التتبع والتحقق.", "completed", "high", "SupplyChain.sol", (now - timedelta(days=10)).strftime("%Y-%m-%d"), (now - timedelta(days=11)).strftime("%Y-%m-%d %H:%M")),
        (p3_id, "بناء لوحة تحكم التتبع ورموز QR", "التنفيذ", "واجهة مسح الرمز وعرض سجل المنتج.", "completed", "medium", "qr_dashboard.js", (now - timedelta(days=5)).strftime("%Y-%m-%d"), (now - timedelta(days=5)).strftime("%Y-%m-%d %H:%M")),
        (p3_id, "اختبارات الأمان والأداء", "الاختبار", "فحص الثغرات الشائعة واختبار الضغط.", "completed", "high", "security_audit.md", (now - timedelta(days=1)).strftime("%Y-%m-%d"), (now - timedelta(days=1)).strftime("%Y-%m-%d %H:%M")),
        (p3_id, "المراجعة النهائية وتجهيز المناقشة", "التسليم النهائي", "تسليم النسخة النهائية للتقرير.", "in_progress", "medium", "thesis_final.pdf", (now + timedelta(days=15)).strftime("%Y-%m-%d"), None),
    ]
    conn.executemany(
        """INSERT INTO tasks (project_id, title, stage, description, status, priority, deliverable, due_date, completed_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        p3_tasks,
    )

    # Seed supervisor notes
    notes_seed = [
        (p1_id, supervisor_id, "عمل ممتاز يا أحمد في تصميم المعمارية ومؤثر الـ Shader. ركّز هذا الأسبوع على إنهاء ربط الوكيل الذكي واختبارات التكامل.", 88, (now - timedelta(days=2)).strftime("%Y-%m-%d %H:%M")),
        (p2_id, supervisor_id, "تنبيه عاجل يا عمر: لم يتم إنجاز أي مهمة حتى الآن وموعد التسليم يقترب. يرجى التواصل معي خلال 24 ساعة لوضع خطة إنقاذ.", None, (now - timedelta(days=1)).strftime("%Y-%m-%d %H:%M")),
        (p3_id, supervisor_id, "تقدم متميز جداً يا لينا! التوثيق واختبارات الأمان مكتملة بجودة عالية، أنتِ جاهزة تقريباً للمناقشة.", 95, (now - timedelta(hours=12)).strftime("%Y-%m-%d %H:%M")),
    ]
    conn.executemany(
        "INSERT INTO supervisor_notes (project_id, supervisor_id, note, rating, created_at) VALUES (?, ?, ?, ?, ?)",
        notes_seed,
    )

    # Seed activity logs
    log_activity(conn, "م. سارة المنصور", "admin", "تهيئة النظام وربط المشاريع التجريبية بالمشرف د. خالد العتيبي")
    log_activity(conn, "أحمد محمد", "student", "أنجز مهمة: دمج المؤثر البصري WebGL GLSL Shader")
    log_activity(conn, "د. خالد العتيبي", "supervisor", "أضاف ملاحظة وتقييم (88/100) لمشروع الطالب أحمد محمد")
    log_activity(conn, "لينا حسن", "student", "أنجزت مهمة: اختبارات الأمان والأداء")

    conn.commit()
