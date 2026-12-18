# AZZAM ECONOMIC CALENDAR

قارئ التقويم الاقتصادي المحلي لـ AZZAM_AUTO باستخدام جلسة Microsoft Edge الموجودة على خادم Windows.

## الملفات
- `investing_calendar_reader.py`: قراءة أحداث Investing.com وإرسال نسخة التقويم الموثقة.
- `RUN_INVESTING_READER.bat`: تجهيز Playwright وتشغيل القارئ.

## التشغيل على VPS
1. ضع الملفين في مجلد واحد، مثل `Desktop\INVESTING`.
2. أغلق جميع نوافذ Microsoft Edge قبل التشغيل حتى لا يتعارض قفل ملف المستخدم.
3. شغّل `RUN_INVESTING_READER.bat`.
4. سيستخدم القارئ آخر ملف تعريف Edge استُخدم على Windows؛ لا ينشئ ملف دخول جديدًا ولا يطلب كلمة مرور Investing.com.
5. أدخل `BRIDGE_TOKEN` في نافذة القارئ فقط. لا ترسله في Telegram أو المحادثات.
6. اترك النافذة مفتوحة؛ يجدد القارئ كل 5 دقائق. أوقفه بـ `Ctrl+C`.

## الأمان والتحقق
- المصدر الوحيد: Investing.com.
- الإرسال إلى `/bridge/investing-calendar` بصيغة تتضمن `fetched_at` و`coverage_start` و`coverage_end`.
- لا تُرسل صفحة فارغة أو أحداثًا غير مؤرخة أو ذات تأثير غير معروف.
- إذا لم تثبت البيانات تغطية الوقت الحالي، لا يرسل القارئ تحديثًا.
- يبقى نظام حماية الأخبار في AZZAM_AUTO مغلقًا عند غياب تحديث موثوق أو انتهاء صلاحيته.
- لا يفتح هذا القارئ صفقات ولا يغير الحساب أو اللوت أو قرارات Gemini.
