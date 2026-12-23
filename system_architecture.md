# معمارية النظام (System Architecture)

## الطبقات الأساسية
1. **طبقة العرض (Frontend Layer):**
   - HTML5 / CSS3 (تصميم RTL عربي متجاوب بنمط Glassmorphism)
   - JavaScript معياري (Vanilla ES6+)
   - محرك رسوميات WebGL 1.0 / GLSL Fragment Shaders
   - محرك رسوم بيانية Canvas 2D

2. **طبقة الخدمات والذكاء الاصطناعي (Backend & AI Layer):**
   - خادم Python REST API متعدد الخيوط (`ThreadingHTTPServer`)
   - نظام توثيق الجلسات بالرموز (`Bearer Token`) وصلاحيات ثلاثية (RBAC)
   - محرك وكيل الذكاء الاصطناعي (`ai_engine.py`) لتحليل المخاطر واقتراح الخطوة التالية

3. **طبقة البيانات (Data Layer):**
   - قاعدة بيانات SQLite علائقية تضم جداول: `users`, `sessions`, `projects`, `tasks`, `supervisor_notes`, `activity_logs`.
