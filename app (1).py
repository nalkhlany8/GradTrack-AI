import json
import mimetypes
import os
import secrets
import sys
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

from database import get_connection, init_db, hash_password, log_activity
from ai_engine import compute_project_metrics, run_ai_agent_analysis, generate_chatbot_reply

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = BASE_DIR
PROJECT_FILES_DIR = os.path.join(BASE_DIR, "sample_project_files")
PORT = int(os.environ.get("PORT", 8080))


def _row_to_dict(row):
    return dict(row) if row is not None else None


def _build_file_tree(root_dir: str, rel_base: str = ""):
    items = []
    if not os.path.exists(root_dir):
        return items
    for entry in sorted(os.listdir(root_dir)):
        full_path = os.path.join(root_dir, entry)
        rel_path = os.path.join(rel_base, entry).replace("\\", "/")
        if os.path.isdir(full_path):
            items.append({
                "name": entry,
                "path": rel_path,
                "type": "folder",
                "children": _build_file_tree(full_path, rel_path),
            })
        else:
            size_bytes = os.path.getsize(full_path)
            ext = os.path.splitext(entry)[1].lower()
            items.append({
                "name": entry,
                "path": rel_path,
                "type": "file",
                "ext": ext,
                "size": size_bytes,
            })
    return items


class GradTrackHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        sys.stdout.write(f"[{datetime.now().strftime('%H:%M:%S')}] {format % args}\n")
        sys.stdout.flush()

    def _send_json(self, data, status=200):
        payload = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)

    def _read_json_body(self):
        length = int(self.headers.get("Content-Length", 0))
        if length == 0:
            return {}
        raw = self.rfile.read(length)
        try:
            return json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError:
            return {}

    def _get_current_user(self, conn):
        auth = self.headers.get("Authorization", "")
        token = auth.replace("Bearer ", "").strip()
        if not token:
            return None
        row = conn.execute(
            """SELECT u.id, u.full_name, u.email, u.role, u.department, u.created_at
               FROM sessions s JOIN users u ON s.user_id = u.id
               WHERE s.token = ?""",
            (token,),
        ).fetchone()
        return _row_to_dict(row)

    def _serve_static(self, req_path: str):
        if req_path == "/" or req_path == "":
            req_path = "/index.html"
        safe_rel = os.path.normpath(req_path.lstrip("/"))
        if safe_rel.startswith(".."):
            self.send_error(403, "Forbidden")
            return
        full_path = os.path.join(STATIC_DIR, safe_rel)
        if not os.path.isfile(full_path):
            self.send_error(404, "Not Found")
            return
        mime, _ = mimetypes.guess_type(full_path)
        if not mime:
            mime = "application/octet-stream"
        if mime.startswith("text/") or mime in ("application/javascript", "application/json"):
            mime += "; charset=utf-8"
        with open(full_path, "rb") as f:
            content = f.read()
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    # ---------------- GET ----------------
    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        if path == "/":
            path = "/index.html"
        qs = parse_qs(parsed.query)

        if not path.startswith("/api/"):
            self._serve_static(path)
            return

        conn = get_connection()
        try:
            if path == "/api/health":
                self._send_json({"status": "ok", "server_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")})
                return

            user = self._get_current_user(conn)
            if not user:
                self._send_json({"error": "يرجى تسجيل الدخول أولاً"}, 401)
                return

            if path == "/api/me":
                self._send_json({"user": user})
                return

            # Student Dashboard (also accessible by supervisor/admin via ?student_id=)
            if path == "/api/student/dashboard":
                target_student_id = user["id"]
                if user["role"] in ("supervisor", "admin") and "student_id" in qs:
                    target_student_id = int(qs["student_id"][0])

                student = _row_to_dict(
                    conn.execute(
                        "SELECT id, full_name, email, role, department FROM users WHERE id = ?",
                        (target_student_id,),
                    ).fetchone()
                )
                project = _row_to_dict(
                    conn.execute(
                        """SELECT p.*, u.full_name AS supervisor_name, u.email AS supervisor_email, u.department AS supervisor_department
                           FROM projects p LEFT JOIN users u ON p.supervisor_id = u.id
                           WHERE p.student_id = ? LIMIT 1""",
                        (target_student_id,),
                    ).fetchone()
                )
                if not project:
                    self._send_json({"student": student, "project": None, "tasks": [], "notes": [], "metrics": None, "ai_agent": None})
                    return

                tasks = [dict(r) for r in conn.execute("SELECT * FROM tasks WHERE project_id = ? ORDER BY id ASC", (project["id"],)).fetchall()]
                notes = [
                    dict(r)
                    for r in conn.execute(
                        """SELECT n.*, u.full_name AS supervisor_name
                           FROM supervisor_notes n JOIN users u ON n.supervisor_id = u.id
                           WHERE n.project_id = ? ORDER BY n.id DESC""",
                        (project["id"],),
                    ).fetchall()
                ]
                metrics = compute_project_metrics(project, tasks)
                ai_agent = run_ai_agent_analysis(student["full_name"], project, tasks, notes)
                self._send_json({
                    "student": {**student, "login_count": int(conn.execute("SELECT COALESCE(login_count,0) FROM users WHERE id = ?", (target_student_id,)).fetchone()[0])},
                    "project": project,
                    "tasks": tasks,
                    "notes": notes,
                    "metrics": metrics,
                    "ai_agent": ai_agent,
                })
                return

            # Supervisor Dashboard
            if path == "/api/supervisor/students":
                if user["role"] not in ("supervisor", "admin"):
                    self._send_json({"error": "غير مصرح لك بالوصول"}, 403)
                    return

                if user["role"] == "admin":
                    projects = [
                        dict(r)
                        for r in conn.execute(
                            """SELECT p.*, s.full_name AS student_name, s.email AS student_email, s.department AS student_department,
                                      sup.full_name AS supervisor_name
                               FROM projects p
                               JOIN users s ON p.student_id = s.id
                               LEFT JOIN users sup ON p.supervisor_id = sup.id
                               ORDER BY p.id ASC"""
                        ).fetchall()
                    ]
                else:
                    projects = [
                        dict(r)
                        for r in conn.execute(
                            """SELECT p.*, s.full_name AS student_name, s.email AS student_email, s.department AS student_department,
                                      sup.full_name AS supervisor_name
                               FROM projects p
                               JOIN users s ON p.student_id = s.id
                               LEFT JOIN users sup ON p.supervisor_id = sup.id
                               WHERE p.supervisor_id = ?
                               ORDER BY p.id ASC""",
                            (user["id"],),
                        ).fetchall()
                    ]

                enriched = []
                for p in projects:
                    tasks = [dict(r) for r in conn.execute("SELECT * FROM tasks WHERE project_id = ? ORDER BY id ASC", (p["id"],)).fetchall()]
                    notes = [
                        dict(r)
                        for r in conn.execute(
                            """SELECT n.*, u.full_name AS supervisor_name
                               FROM supervisor_notes n JOIN users u ON n.supervisor_id = u.id
                               WHERE n.project_id = ? ORDER BY n.id DESC""",
                            (p["id"],),
                        ).fetchall()
                    ]
                    metrics = compute_project_metrics(p, tasks)
                    ai_agent = run_ai_agent_analysis(p["student_name"], p, tasks, notes)
                    p["student_login_count"] = int(conn.execute(
                        "SELECT COALESCE(login_count, 0) FROM users WHERE id = ?", (p["student_id"],)
                    ).fetchone()[0])
                    enriched.append({
                        "project": p,
                        "tasks": tasks,
                        "notes": notes,
                        "metrics": metrics,
                        "ai_agent": ai_agent,
                    })

                at_risk_count = sum(1 for e in enriched if e["ai_agent"]["risk_score"] >= 65)
                achieved_count = sum(1 for e in enriched if e["metrics"]["has_achieved"])
                avg_progress = (
                    round(sum(e["metrics"]["progress_pct"] for e in enriched) / len(enriched), 1)
                    if enriched
                    else 0.0
                )

                self._send_json({
                    "students": enriched,
                    "cohort_summary": {
                        "total_students": len(enriched),
                        "achieved_students": achieved_count,
                        "not_started_students": len(enriched) - achieved_count,
                        "at_risk_students": at_risk_count,
                        "avg_progress": avg_progress,
                    },
                })
                return

            # Admin Overview
            if path == "/api/admin/overview":
                if user["role"] != "admin":
                    self._send_json({"error": "هذه اللوحة مخصصة للأدمن فقط"}, 403)
                    return

                users = [
                    dict(r)
                    for r in conn.execute(
                        "SELECT id, full_name, email, role, department, created_at FROM users ORDER BY id ASC"
                    ).fetchall()
                ]
                projects = [
                    dict(r)
                    for r in conn.execute(
                        """SELECT p.*, s.full_name AS student_name, sup.full_name AS supervisor_name
                           FROM projects p
                           JOIN users s ON p.student_id = s.id
                           LEFT JOIN users sup ON p.supervisor_id = sup.id
                           ORDER BY p.id ASC"""
                    ).fetchall()
                ]
                for p in projects:
                    p_tasks = [dict(r) for r in conn.execute("SELECT * FROM tasks WHERE project_id = ?", (p["id"],)).fetchall()]
                    p["metrics"] = compute_project_metrics(p, p_tasks)
                    p["tasks"] = p_tasks

                logs = [dict(r) for r in conn.execute("SELECT * FROM activity_logs ORDER BY id DESC LIMIT 25").fetchall()]
                total_tasks = conn.execute("SELECT COUNT(*) AS c FROM tasks").fetchone()["c"]
                done_tasks = conn.execute("SELECT COUNT(*) AS c FROM tasks WHERE status = 'completed'").fetchone()["c"]

                self._send_json({
                    "stats": {
                        "total_users": len(users),
                        "students_count": sum(1 for u in users if u["role"] == "student"),
                        "supervisors_count": sum(1 for u in users if u["role"] == "supervisor"),
                        "admins_count": sum(1 for u in users if u["role"] == "admin"),
                        "total_projects": len(projects),
                        "total_tasks": total_tasks,
                        "completed_tasks": done_tasks,
                        "system_status": "نشط ومستقر (SQLite + Python Engine)",
                    },
                    "users": users,
                    "projects": projects,
                    "logs": logs,
                })
                return

            # Project Browser - Tree
            if path == "/api/browser/tree":
                tree = _build_file_tree(PROJECT_FILES_DIR)
                self._send_json({"root": "sample_project_files", "tree": tree})
                return

            # Project Browser - File Content
            if path == "/api/browser/file":
                rel = qs.get("path", [""])[0]
                safe_rel = os.path.normpath(rel.lstrip("/"))
                if not safe_rel or safe_rel.startswith(".."):
                    self._send_json({"error": "مسار غير صالح"}, 400)
                    return
                full_path = os.path.join(PROJECT_FILES_DIR, safe_rel)
                if not os.path.isfile(full_path):
                    self._send_json({"error": "الملف غير موجود"}, 404)
                    return
                with open(full_path, "r", encoding="utf-8", errors="replace") as f:
                    content = f.read()
                self._send_json({
                    "path": safe_rel.replace("\\", "/"),
                    "name": os.path.basename(full_path),
                    "size": os.path.getsize(full_path),
                    "content": content,
                })
                return

            self._send_json({"error": "نقطة النهاية غير موجودة"}, 404)
        finally:
            conn.close()

    # ---------------- POST ----------------
    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path
        body = self._read_json_body()
        conn = get_connection()
        try:
            # Login
            if path == "/api/auth/login":
                email = (body.get("email") or "").strip().lower()
                password = body.get("password") or ""
                row = conn.execute(
                    "SELECT * FROM users WHERE lower(email) = ?", (email,)
                ).fetchone()
                if not row or row["password_hash"] != hash_password(password):
                    self._send_json({"error": "البريد الإلكتروني أو كلمة المرور غير صحيحة"}, 401)
                    return

                conn.execute("UPDATE users SET login_count = COALESCE(login_count, 0) + 1 WHERE id = ?", (row['id'],))
                token = secrets.token_hex(24)
                conn.execute(
                    "INSERT INTO sessions (token, user_id, created_at) VALUES (?, ?, ?)",
                    (token, row["id"], datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
                )
                log_activity(conn, row["full_name"], row["role"], "تسجيل دخول إلى النظام")
                conn.commit()
                self._send_json({
                    "token": token,
                    "user": {
                        "id": row["id"],
                        "full_name": row["full_name"],
                        "email": row["email"],
                        "role": row["role"],
                        "department": row["department"],
                        "login_count": int(row['login_count'] or 0) + 1,
                    },
                })
                return

            user = self._get_current_user(conn)
            if not user:
                self._send_json({"error": "يرجى تسجيل الدخول أولاً"}, 401)
                return

            # Logout
            if path == "/api/auth/logout":
                token = self.headers.get("Authorization", "").replace("Bearer ", "").strip()
                conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
                conn.commit()
                self._send_json({"ok": True})
                return

            # Update Task Status (Student / Supervisor / Admin)
            if path == "/api/tasks/status":
                task_id = int(body.get("task_id", 0))
                new_status = body.get("status", "pending")
                if new_status not in ("pending", "in_progress", "completed"):
                    self._send_json({"error": "حالة غير صالحة"}, 400)
                    return
                if user["role"] not in ("supervisor", "admin"):
                    self._send_json({"error": "تحديد حالة المهام متاح للمشرف فقط"}, 403)
                    return
                task = _row_to_dict(conn.execute(
                    "SELECT t.*, p.supervisor_id FROM tasks t JOIN projects p ON p.id=t.project_id WHERE t.id = ?", (task_id,)
                ).fetchone())
                if not task:
                    self._send_json({"error": "المهمة غير موجودة"}, 404)
                    return
                if user["role"] == "supervisor" and task["supervisor_id"] != user["id"]:
                    self._send_json({"error": "لا يمكنك تعديل مهام طالب غير تابع لإشرافك"}, 403)
                    return
                completed_at = datetime.now().strftime("%Y-%m-%d %H:%M") if new_status == "completed" else None
                conn.execute(
                    "UPDATE tasks SET status = ?, completed_at = ? WHERE id = ?",
                    (new_status, completed_at, task_id),
                )
                status_ar = {"completed": "منجزة", "in_progress": "قيد التنفيذ", "pending": "قيد الانتظار"}[new_status]
                log_activity(conn, user["full_name"], user["role"], f"تحديث حالة المهمة «{task['title']}» إلى ({status_ar})")
                conn.commit()
                self._send_json({"ok": True, "task_id": task_id, "status": new_status})
                return

            # Supervisor Add Note & Rating
            if path == "/api/supervisor/notes":
                if user["role"] not in ("supervisor", "admin"):
                    self._send_json({"error": "غير مصرح لك بإضافة ملاحظات"}, 403)
                    return
                project_id = int(body.get("project_id", 0))
                note_text = (body.get("note") or "").strip()
                rating = body.get("rating")
                if not note_text:
                    self._send_json({"error": "يرجى كتابة نص الملاحظة"}, 400)
                    return
                rating_val = int(rating) if rating not in (None, "") else None
                conn.execute(
                    "INSERT INTO supervisor_notes (project_id, supervisor_id, note, rating, created_at) VALUES (?, ?, ?, ?, ?)",
                    (project_id, user["id"], note_text, rating_val, datetime.now().strftime("%Y-%m-%d %H:%M")),
                )
                if rating_val is not None:
                    conn.execute("UPDATE projects SET grade = ? WHERE id = ?", (rating_val, project_id))
                log_activity(conn, user["full_name"], user["role"], f"أضاف ملاحظة/تقييم للمشروع #{project_id}")
                conn.commit()
                self._send_json({"ok": True})
                return

            # Chatbot
            if path == "/api/chatbot":
                message = body.get("message", "")
                project_id = body.get("project_id")
                project = None
                tasks = []
                notes = []
                if project_id:
                    project = _row_to_dict(conn.execute("SELECT * FROM projects WHERE id = ?", (int(project_id),)).fetchone())
                elif user["role"] == "student":
                    project = _row_to_dict(conn.execute("SELECT * FROM projects WHERE student_id = ? LIMIT 1", (user["id"],)).fetchone())

                if project:
                    tasks = [dict(r) for r in conn.execute("SELECT * FROM tasks WHERE project_id = ?", (project["id"],)).fetchall()]
                    notes = [dict(r) for r in conn.execute("SELECT * FROM supervisor_notes WHERE project_id = ? ORDER BY id DESC", (project["id"],)).fetchall()]

                res = generate_chatbot_reply(message, user, project, tasks, notes)
                self._send_json(res)
                return

            # Project Browser - Create New File
            if path == "/api/browser/create":
                folder = (body.get("folder") or "03_Implementation").strip().strip("/")
                filename = (body.get("filename") or "").strip()
                content = body.get("content") or ""
                if not filename or "/" in filename or "\\" in filename or ".." in filename or ".." in folder:
                    self._send_json({"error": "اسم الملف أو المجلد غير صالح"}, 400)
                    return
                target_dir = os.path.join(PROJECT_FILES_DIR, folder)
                os.makedirs(target_dir, exist_ok=True)
                target_path = os.path.join(target_dir, filename)
                with open(target_path, "w", encoding="utf-8") as f:
                    f.write(content)
                log_activity(conn, user["full_name"], user["role"], f"أنشأ ملفاً جديداً في متصفح المشروع: {folder}/{filename}")
                conn.commit()
                self._send_json({"ok": True, "path": f"{folder}/{filename}"})
                return

            # Admin - Create User
            if path == "/api/admin/users":
                if user["role"] != "admin":
                    self._send_json({"error": "غير مصرح"}, 403)
                    return
                full_name = (body.get("full_name") or "").strip()
                email = (body.get("email") or "").strip().lower()
                password = body.get("password") or "123456"
                role = body.get("role", "student")
                department = (body.get("department") or "علوم الحاسوب").strip()
                if not full_name or not email or role not in ("student", "supervisor", "admin"):
                    self._send_json({"error": "بيانات الحساب غير مكتملة"}, 400)
                    return
                try:
                    conn.execute(
                        "INSERT INTO users (full_name, email, password_hash, role, department, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                        (full_name, email, hash_password(password), role, department, datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
                    )
                    log_activity(conn, user["full_name"], "admin", f"أنشأ حساباً جديداً: {full_name} ({role})")
                    conn.commit()
                    self._send_json({"ok": True})
                except Exception:
                    self._send_json({"error": "البريد الإلكتروني مسجل مسبقاً"}, 409)
                return

            # Admin - Delete User
            if path == "/api/admin/users/delete":
                if user["role"] != "admin":
                    self._send_json({"error": "غير مصرح"}, 403)
                    return
                uid = int(body.get("user_id", 0))
                if uid == user["id"]:
                    self._send_json({"error": "لا يمكنك حذف حسابك الحالي"}, 400)
                    return
                target = _row_to_dict(conn.execute("SELECT full_name FROM users WHERE id = ?", (uid,)).fetchone())
                conn.execute("DELETE FROM users WHERE id = ?", (uid,))
                if target:
                    log_activity(conn, user["full_name"], "admin", f"حذف الحساب: {target['full_name']}")
                conn.commit()
                self._send_json({"ok": True})
                return

            # Admin - Create Project
            if path == "/api/admin/projects":
                if user["role"] != "admin":
                    self._send_json({"error": "غير مصرح"}, 403)
                    return
                title = (body.get("title") or "").strip()
                description = (body.get("description") or "مشروع تخرج").strip()
                student_id = int(body.get("student_id", 0))
                supervisor_id = int(body.get("supervisor_id", 0)) if body.get("supervisor_id") else None
                deadline = (body.get("deadline") or "").strip()
                section_number = (body.get("section_number") or "").strip()
                if not title or not student_id or not deadline:
                    self._send_json({"error": "يرجى إدخال عنوان المشروع والطالب وموعد التسليم"}, 400)
                    return
                if len(deadline) == 10:
                    deadline += " 23:59:00"
                conn.execute(
                    """INSERT INTO projects (title, description, student_id, supervisor_id, deadline, section_number, status, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, 'active', ?)""",
                    (title, description, student_id, supervisor_id, deadline, section_number, datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
                )
                log_activity(conn, user["full_name"], "admin", f"أنشأ مشروعاً جديداً: {title}")
                conn.commit()
                self._send_json({"ok": True})
                return

            # Admin / Supervisor - Add Task
            if path == "/api/admin/tasks":
                if user["role"] not in ("admin", "supervisor"):
                    self._send_json({"error": "غير مصرح"}, 403)
                    return
                project_id = int(body.get("project_id", 0))
                title = (body.get("title") or "").strip()
                stage = (body.get("stage") or "التنفيذ").strip()
                priority = body.get("priority", "medium")
                deliverable = (body.get("deliverable") or "").strip()
                if not project_id or not title:
                    self._send_json({"error": "يرجى تحديد المشروع وعنوان المهمة"}, 400)
                    return
                conn.execute(
                    """INSERT INTO tasks (project_id, title, stage, description, status, priority, deliverable)
                       VALUES (?, ?, ?, '', 'pending', ?, ?)""",
                    (project_id, title, stage, priority, deliverable),
                )
                log_activity(conn, user["full_name"], user["role"], f"أضاف مهمة جديدة «{title}» للمشروع #{project_id}")
                conn.commit()
                self._send_json({"ok": True})
                return

            self._send_json({"error": "نقطة النهاية غير موجودة"}, 404)
        finally:
            conn.close()


def run_server():
    init_db()
    server = ThreadingHTTPServer(("0.0.0.0", PORT), GradTrackHandler)
    print("=" * 60)
    print(f"  GradTrack AI Server is running on: http://localhost:{PORT}")
    print("  Demo Accounts:")
    print("   - Student   : student@gradtrack.edu / student123")
    print("   - Supervisor: doctor@gradtrack.edu  / doctor123")
    print("   - Admin     : admin@gradtrack.edu   / admin123")
    print("=" * 60)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer stopped.")
        server.server_close()


if __name__ == "__main__":
    run_server()
