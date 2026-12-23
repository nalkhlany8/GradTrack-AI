from datetime import datetime
from typing import Dict, List, Any


def _parse_deadline(deadline_str: str) -> datetime:
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(deadline_str, fmt)
        except ValueError:
            continue
    return datetime.now()


def compute_project_metrics(project: Dict[str, Any], tasks: List[Dict[str, Any]]) -> Dict[str, Any]:
    total = len(tasks)
    completed = sum(1 for t in tasks if t["status"] == "completed")
    in_progress = sum(1 for t in tasks if t["status"] == "in_progress")
    pending = total - completed - in_progress
    progress_pct = round((completed / total) * 100, 1) if total > 0 else 0.0
    has_achieved = completed > 0

    deadline_dt = _parse_deadline(project["deadline"])
    now = datetime.now()
    remaining_seconds = max(0, int((deadline_dt - now).total_seconds()))
    remaining_days = remaining_seconds / 86400.0
    is_overdue = deadline_dt < now and completed < total

    # Stage breakdown
    stages_map: Dict[str, Dict[str, int]] = {}
    for t in tasks:
        st = t["stage"]
        if st not in stages_map:
            stages_map[st] = {"total": 0, "completed": 0, "in_progress": 0}
        stages_map[st]["total"] += 1
        if t["status"] == "completed":
            stages_map[st]["completed"] += 1
        elif t["status"] == "in_progress":
            stages_map[st]["in_progress"] += 1

    stage_breakdown = [
        {
            "stage": k,
            "total": v["total"],
            "completed": v["completed"],
            "in_progress": v["in_progress"],
            "percent": round((v["completed"] / v["total"]) * 100, 1) if v["total"] else 0.0,
        }
        for k, v in stages_map.items()
    ]

    return {
        "total_tasks": total,
        "completed_tasks": completed,
        "in_progress_tasks": in_progress,
        "pending_tasks": pending,
        "remaining_tasks": total - completed,
        "progress_pct": progress_pct,
        "has_achieved": has_achieved,
        "achievement_label": (
            f"نعم — أنجز {completed} من أصل {total} مهام ({progress_pct}%)"
            if has_achieved
            else "لا — لم يتم إنجاز أي مهمة من المشروع حتى الآن"
        ),
        "remaining_seconds": remaining_seconds,
        "remaining_days": round(remaining_days, 1),
        "is_overdue": is_overdue,
        "stage_breakdown": stage_breakdown,
    }


def run_ai_agent_analysis(
    student_name: str,
    project: Dict[str, Any],
    tasks: List[Dict[str, Any]],
    notes: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    وكيل الذكاء الاصطناعي (AI Agent):
    يحلل بيانات الطالب والمشروع تلقائياً، يحسب مستوى الخطورة،
    يقترح الخطوة التالية بدقة، يصدر تنبيهات التأخر، ويلخص التقدم للمشرف.
    """
    m = compute_project_metrics(project, tasks)
    remaining_tasks = [t for t in tasks if t["status"] != "completed"]

    # Sort remaining tasks: in_progress first, then high priority
    priority_rank = {"high": 0, "medium": 1, "low": 2}
    status_rank = {"in_progress": 0, "pending": 1}
    remaining_tasks.sort(
        key=lambda t: (status_rank.get(t["status"], 2), priority_rank.get(t["priority"], 2))
    )

    # Risk evaluation
    risk_score = 0
    alerts: List[Dict[str, str]] = []

    if m["is_overdue"]:
        risk_score = 95
        alerts.append({
            "level": "critical",
            "title": "تجاوز الموعد النهائي للتسليم",
            "message": f"انتهى موعد التسليم ولا تزال هناك {m['remaining_tasks']} مهام غير مكتملة. يجب التواصل الفوري مع المشرف.",
        })
    elif not m["has_achieved"]:
        risk_score = 88 if m["remaining_days"] <= 10 else 72
        alerts.append({
            "level": "critical",
            "title": "لم يتم إنجاز أي مهمة بعد!",
            "message": f"الطالب {student_name} لم ينجز أي مهمة من المشروع حتى الآن، والمتبقي للتسليم {m['remaining_days']} يوماً فقط.",
        })
    elif m["remaining_days"] <= 5 and m["progress_pct"] < 80:
        risk_score = 80
        alerts.append({
            "level": "warning",
            "title": "خطر التأخر مع اقتراب التسليم",
            "message": f"متبقي {m['remaining_days']} أيام فقط ونسبة الإنجاز {m['progress_pct']}%. يُنصح بتكثيف العمل اليومي فوراً.",
        })
    elif m["progress_pct"] < 40 and m["remaining_days"] <= 14:
        risk_score = 65
        alerts.append({
            "level": "warning",
            "title": "وتيرة الإنجاز أقل من المطلوب",
            "message": f"تم إنجاز {m['completed_tasks']} من {m['total_tasks']} مهام. تحتاج لرفع معدل الإنجاز لتفادي الضغط قبل المناقشة.",
        })
    elif m["progress_pct"] == 100:
        risk_score = 5
        alerts.append({
            "level": "success",
            "title": "المشروع مكتمل بالكامل!",
            "message": "تم إنجاز جميع مهام المشروع بنجاح. راجع العرض التقديمي وجهّز نفسك للمناقشة.",
        })
    else:
        risk_score = max(12, int(45 - (m["progress_pct"] * 0.35)))
        alerts.append({
            "level": "info",
            "title": "التقدم على المسار الصحيح",
            "message": f"وتيرة الإنجاز مستقرة ({m['progress_pct']}%). استمر وفق الخطة المقترحة أدناه.",
        })

    # Health label
    if risk_score >= 75:
        health_status = "حرج — يحتاج تدخل فوري"
        health_code = "critical"
    elif risk_score >= 50:
        health_status = "متأخر — يحتاج تسريع"
        health_code = "warning"
    elif m["progress_pct"] >= 80:
        health_status = "ممتاز — متقدم على الجدول"
        health_code = "excellent"
    else:
        health_status = "جيد — على المسار"
        health_code = "good"

    # Next step suggestion
    if remaining_tasks:
        nxt = remaining_tasks[0]
        pace_days = round(max(0.5, m["remaining_days"] / len(remaining_tasks)), 1)
        next_step = {
            "task_id": nxt["id"],
            "task_title": nxt["title"],
            "stage": nxt["stage"],
            "priority": nxt["priority"],
            "deliverable": nxt["deliverable"] or "مخرج المهمة",
            "recommended_window": f"خلال {pace_days} يوم كحد أقصى",
            "action_plan": [
                f"ابدأ مباشرة بمهمة «{nxt['title']}» ضمن مرحلة ({nxt['stage']}).",
                f"تأكد من تجهيز المخرج المطلوب ({nxt['deliverable'] or 'ملف التوثيق'}) ورفعه في متصفح المشروع.",
                "حدّث حالة المهمة إلى «منجزة» فور الانتهاء ليعيد الوكيل حساب الجدول تلقائياً.",
            ],
        }
    else:
        next_step = {
            "task_id": None,
            "task_title": "التحضير النهائي للمناقشة",
            "stage": "التسليم النهائي",
            "priority": "low",
            "deliverable": "العرض التقديمي النهائي",
            "recommended_window": "قبل موعد المناقشة",
            "action_plan": [
                "راجع جميع ملفات المشروع عبر متصفح المشروع للتأكد من اكتمالها.",
                "تدرّب على عرض الـ Shader ولوحة التحكم في 5 دقائق.",
                "اطّلع على آخر ملاحظات المشرف للتأكد من تنفيذ جميع التعديلات.",
            ],
        }

    # Automated pace calculation
    days_per_task = (
        round(m["remaining_days"] / m["remaining_tasks"], 1)
        if m["remaining_tasks"] > 0
        else 0
    )

    # Executive summary for Supervisor
    latest_note_text = notes[0]["note"] if notes else "لا توجد ملاحظات مسجلة بعد."
    supervisor_summary = (
        f"الطالب {student_name} يعمل على مشروع «{project['title']}». "
        f"حالة الإنجاز: {'أنجز ' + str(m['completed_tasks']) + ' من ' + str(m['total_tasks']) + ' مهام (' + str(m['progress_pct']) + '%)' if m['has_achieved'] else 'لم ينجز أي مهمة حتى الآن (0%)'}. "
        f"الوقت المتبقي للتسليم: {m['remaining_days']} يوماً. "
        f"تقييم الوكيل الذكي: {health_status} (مؤشر الخطورة: {risk_score}/100). "
        f"الخطوة التالية المقترحة: «{next_step['task_title']}». "
        f"آخر ملاحظة مشرف: {latest_note_text}"
    )

    return {
        "health_status": health_status,
        "health_code": health_code,
        "risk_score": risk_score,
        "required_pace": (
            f"مهمة واحدة كل {days_per_task} يوم"
            if m["remaining_tasks"] > 0
            else "اكتملت جميع المهام"
        ),
        "alerts": alerts,
        "next_step": next_step,
        "supervisor_summary": supervisor_summary,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }


def generate_chatbot_reply(
    user_message: str,
    user: Dict[str, Any],
    project: Dict[str, Any] | None,
    tasks: List[Dict[str, Any]],
    notes: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    شات بوت تفاعلي ذكي مرتبط ببيانات المشروع الحالية للمستخدم.
    """
    msg = (user_message or "").strip().lower()
    suggestions = [
        "كم أنجزت من المشروع؟",
        "كم باقي من الوقت؟",
        "ما هي الخطوة التالية؟",
        "ما هي ملاحظات المشرف؟",
        "كيف أجهز عرض المناقشة؟",
    ]

    if not project:
        return {
            "reply": (
                f"أهلاً بك يا {user['full_name']}! أنا المساعد الذكي لمنصة GradTrack. "
                "يمكنك سؤالي عن حالة الطلاب، إدارة المشاريع، كيفية استخدام متصفح المشروع أو مؤثر الـ Shader، أو نصائح تنظيم مشاريع التخرج."
            ),
            "suggestions": [
                "كيف أتابع إنجاز الطلاب؟",
                "كيف يعمل الوكيل الذكي؟",
                "ما هي مكونات النظام؟",
            ],
        }

    m = compute_project_metrics(project, tasks)
    analysis = run_ai_agent_analysis(user["full_name"], project, tasks, notes)

    # Intent matching (Arabic + English keywords)
    if any(k in msg for k in ["كم أنجز", "انجز", "تقدم", "نسبة", "حالة", "progress", "status"]):
        reply = (
            f"📊 **ملخص إنجازك الحالي:**\n"
            f"- هل أنجزت شيئاً من المشروع؟ **{'نعم' if m['has_achieved'] else 'لا، لم تنجز أي مهمة بعد'}**.\n"
            f"- عدد المهام المنجزة: **{m['completed_tasks']} من أصل {m['total_tasks']} مهام** ({m['progress_pct']}%).\n"
            f"- المهام قيد التنفيذ: **{m['in_progress_tasks']}** | المتبقية: **{m['pending_tasks']}**.\n"
            f"- التقييم العام من الوكيل الذكي: **{analysis['health_status']}**."
        )
    elif any(k in msg for k in ["وقت", "باقي", "موعد", "متى", "تسليم", "deadline", "time"]):
        days = int(m["remaining_seconds"] // 86400)
        hours = int((m["remaining_seconds"] % 86400) // 3600)
        reply = (
            f"⏳ **الوقت المتبقي للتسليم:**\n"
            f"متبقي لك **{days} يوم و {hours} ساعة** حتى الموعد النهائي ({project['deadline']}).\n"
            f"لإنهاء الـ {m['remaining_tasks']} مهام المتبقية في الوقت المحدد، يوصي الوكيل الذكي بوتيرة: **{analysis['required_pace']}**."
        )
    elif any(k in msg for k in ["خطوة", "التالي", "ابدأ", "أبدأ", "مهمة", "next", "task", "خطة"]):
        nxt = analysis["next_step"]
        steps_str = "\n".join(f"{idx+1}. {s}" for idx, s in enumerate(nxt["action_plan"]))
        reply = (
            f"🎯 **الخطوة التالية المقترحة لك:**\n"
            f"المهمة ذات الأولوية القصوى الآن هي: **«{nxt['task_title']}»** (مرحلة: {nxt['stage']}).\n"
            f"الإطار الزمني الموصى به: **{nxt['recommended_window']}**.\n\n"
            f"**خطة التنفيذ السريعة:**\n{steps_str}"
        )
    elif any(k in msg for k in ["مشرف", "دكتور", "ملاحظ", "تقييم", "درجة", "supervisor", "note", "grade"]):
        if notes:
            latest = notes[0]
            grade_str = f"{project['grade']}/100" if project.get("grade") is not None else "لم تُرصد بعد"
            reply = (
                f"👨‍🏫 **آخر ملاحظة من المشرف ({latest['created_at']}):**\n"
                f"«{latest['note']}»\n\n"
                f"التقييم الحالي المسجل للمشروع: **{grade_str}**."
            )
        else:
            reply = "لا توجد ملاحظات مسجلة من المشرف حتى الآن. أنجز مهمة وارفع مخرجها في متصفح المشروع ليقوم المشرف بمراجعتها."
    elif any(k in msg for k in ["شادر", "shader", "webgl", "مؤثر", "بصري"]):
        reply = (
            "🎨 **المؤثر البصري (WebGL / GLSL Shader):**\n"
            "النظام يدمج محرك WebGL حقيقي بلغة GLSL يعمل مباشرة على بطاقة الرسوميات:\n"
            "1. خلفية تفاعلية ذكية تتغير ألوانها تلقائياً حسب نسبة إنجاز مشروعك.\n"
            "2. مختبر معاينة داخل قسم **متصفح المشروع / Shader Studio** يتيح لك التبديل بين 3 مؤثرات (الشبكة العصبية، البلازما الكمية، الشبكة الرقمية) والتحكم في سرعتها وكثافتها."
        )
    elif any(k in msg for k in ["ملف", "متصفح", "هيكل", "browser", "files", "كود"]):
        reply = (
            "🗂️ **متصفح المشروع (Project Browser):**\n"
            "يمكنك من خلال تبويب «متصفح المشروع» استعراض شجرة المجلدات الحقيقية للمشروع (المقترح، التصميم، التنفيذ، الاختبار)، قراءة الأكواد والتقارير مباشرة، وحتى إنشاء وحفظ ملفات مخرجات جديدة مرتبطة بمشروعك."
        )
    elif any(k in msg for k in ["مناقش", "عرض", "تقرير", "تقديم", "presentation"]):
        reply = (
            "🎤 **نصائح ذهبية لعرض المناقشة:**\n"
            "1. ابدأ بعرض المشكلة في 60 ثانية ثم انتقل مباشرة للتطبيق العملي الحي.\n"
            "2. استعرض لوحة بيانات الطالب ووضّح كيف يتفاعل الـ AI Agent والـ Shader مع تحديث المهام.\n"
            "3. خصّص شريحة لمعمارية النظام وقاعدة البيانات (موجودة في مجلد `02_Design`).\n"
            "4. اختم بنتائج الاختبارات والتطويرات المستقبلية."
        )
    elif any(k in msg for k in ["مرحبا", "أهلا", "السلام", "هلا", "hi", "hello"]):
        reply = (
            f"وعليكم السلام وأهلاً بك يا {user['full_name']}! 👋\n"
            f"مشروعك «{project['title']}» وصلت نسبة إنجازه إلى **{m['progress_pct']}%**. "
            "كيف أساعدك اليوم؟ يمكنك الضغط على أحد الأسئلة السريعة أدناه أو كتابة سؤالك مباشرة."
        )
    else:
        nxt = analysis["next_step"]
        reply = (
            f"فهمت استفسارك حول مشروع «{project['title']}». "
            f"حالياً أنجزت **{m['completed_tasks']} من {m['total_tasks']} مهام** ({m['progress_pct']}%)، "
            f"ومتبقي **{m['remaining_days']} يوماً** للتسليم.\n"
            f"أنصحك بالتركيز الآن على مهمة **«{nxt['task_title']}»**. "
            "هل تريد تفصيلاً حول الوقت المتبقي، ملاحظات المشرف، أو خطة المناقشة؟"
        )

    return {"reply": reply, "suggestions": suggestions}
