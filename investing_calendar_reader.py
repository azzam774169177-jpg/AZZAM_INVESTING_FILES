#!/usr/bin/env python3
"""AZZAM_AUTO - Investing.com economic calendar reader.
Reads visible calendar rows and submits a read-only snapshot to the AZZAM_AUTO bridge.
It does NOT change the bot's news protection or enable trading.
"""
import getpass
import json
import re
import sys
import time
from datetime import datetime, timezone
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

URL = "https://sa.investing.com/economic-calendar"
ENDPOINT = "https://azzam-auto-api-gf2s.onrender.com/bridge/investing-calendar"

def extract_events(page):
    return page.evaluate("""() => {
      const rows = Array.from(document.querySelectorAll('tr, [data-test*="event"], [class*="eventRow"]'));
      const out = [];
      const seen = new Set();
      for (const el of rows) {
        const text = (el.innerText || '').replace(/\\s+/g, ' ').trim();
        if (!text || text.length < 8 || text.length > 1200) continue;
        const timeMatch = text.match(/\\b(?:Today|Tomorrow|Mon|Tue|Wed|Thu|Fri|Sat|Sun)?\\s*\\d{1,2}:\\d{2}\\b/i);
        if (!timeMatch) continue;
        const cells = Array.from(el.querySelectorAll('td,[role="cell"]'))
          .map(x => (x.innerText || '').replace(/\\s+/g, ' ').trim()).filter(Boolean);
        const title = cells.find(x => x.length > 3 && !/^\\d{1,2}:\\d{2}$/.test(x)) ||
                      text.replace(timeMatch[0], '').trim();
        if (!title || /^time|currency|event$/i.test(title)) continue;
        const impactText = (el.getAttribute('class') || '') + ' ' +
          Array.from(el.querySelectorAll('[title],[aria-label]'))
            .map(x => (x.getAttribute('title') || '') + ' ' + (x.getAttribute('aria-label') || '')).join(' ');
        const impact = /high|3 bulls|ثلاث|مرتفع/i.test(impactText) ? 'high' :
                       /medium|2 bulls|متوسط/i.test(impactText) ? 'medium' :
                       /low|1 bull|منخفض/i.test(impactText) ? 'low' : 'unknown';
        const currency = cells.find(x => /^[A-Z]{3}$/.test(x)) || '';
        const key = timeMatch[0] + '|' + title;
        if (seen.has(key)) continue;
        seen.add(key);
        out.push({time_text: timeMatch[0], currency, title, impact, row_text: text});
      }
      return out;
    }""")

def main():
    print("AZZAM_AUTO - قارئ التقويم الاقتصادي")
    token = getpass.getpass("أدخل BRIDGE_TOKEN (لن يظهر أثناء الكتابة): ").strip()
    if not token:
        print("لم يتم إدخال الرمز. تم الإلغاء.")
        return 2
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Playwright غير مثبت. شغّل ملف RUN_INVESTING_READER.bat أولاً.")
        return 2

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(locale="ar-SA")
            try:
                page.goto(URL, wait_until="domcontentloaded", timeout=60000)
                page.wait_for_timeout(7000)
                events = extract_events(page)
                title = page.title()
            finally:
                browser.close()
    except Exception as exc:
        print("تعذر فتح التقويم:", str(exc))
        return 1

    if not events:
        print("لم يتم العثور على أحداث مؤكدة في الصفحة؛ لم يتم إرسال بيانات فارغة.")
        print("قد تكون الصفحة محجوبة أو تغيّر تصميمها. افحص عرض التقويم يدوياً.")
        return 1

    payload = {
        "source": "investing.com",
        "url": URL,
        "page_title": title,
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "events": events,
        "event_count": len(events)
    }
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = Request(ENDPOINT, data=data, headers={
        "Content-Type": "application/json",
        "Authorization": "Bearer " + token
    }, method="POST")
    try:
        with urlopen(req, timeout=30) as response:
            body = response.read().decode("utf-8", "replace")
            print("استجابة الخادم:", response.status)
            print(body[:1500])
    except HTTPError as exc:
        print("رفض الخادم الطلب:", exc.code, exc.read().decode("utf-8", "replace")[:1000])
        return 1
    except (URLError, TimeoutError) as exc:
        print("تعذر الاتصال بالخادم:", str(exc))
        return 1

    print("عدد الأحداث المستخرجة:", len(events))
    print("ملاحظة: الإرسال يحفظ لقطة للتحقق فقط؛ لا يرفع حظر الأخبار ولا يفتح التداول.")
    return 0

if __name__ == "__main__":
    sys.exit(main())
