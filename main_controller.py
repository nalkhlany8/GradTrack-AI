"""
وحدة التحكم الرئيسية لمشروع التخرج — مثال برمجي يستعرضه متصفح المشروع
"""
from datetime import datetime


def evaluate_student_velocity(completed_tasks: int, total_tasks: int, days_left: float) -> dict:
    if total_tasks <= 0:
        return {"progress": 0.0, "status": "no_tasks"}
    progress = round((completed_tasks / total_tasks) * 100, 1)
    remaining = total_tasks - completed_tasks
    pace = round(days_left / remaining, 2) if remaining > 0 else 0.0
    return {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "progress_percent": progress,
        "has_started": completed_tasks > 0,
        "recommended_days_per_task": pace,
    }


if __name__ == "__main__":
    print(evaluate_student_velocity(5, 8, 14.0))
