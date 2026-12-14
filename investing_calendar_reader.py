#!/usr/bin/env python3
"""AZZAM_AUTO Investing.com calendar reader.
Only submits explicitly dated, impact-classified calendar rows.
An empty/blocked/unparseable page never clears the server's fail-closed gate.
"""
import getpass
import json
import sys
from datetime import datetime, timezone
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

URL = "https://sa.investing.com/economic-calendar"
ENDPOINT = "https://azzam-auto-api-gf2s.onrender.com/bridge/calendar"

EXTRACT_JS = r"""
() => {
  const rows = Array.from(document.querySelectorAll(
    'tr, [data-test*="event"], [class*="eventRow"], [data-event-datetime]'
  ));
  const out = [];
  const seen = new Set();
  let unknownImpact = 0;
  let candidateRows = 0;

  const clean = s => (s || '').replace(/\s+/g, ' ').trim();
  const toIso = value => {
    if (!value) return null;
    const s = String(value).trim();
    if (/^\d{13}$/.test(s)) return new Date(Number(s)).toISOString();
    if (/^\d{10}$/.test(s)) return new Date(Number(s) * 1000).toISOString();
    const d = new Date(s);
    return Number.isNaN(d.getTime()) ? null : d.toISOString();
  };

  for (const el of rows) {
    const text = clean(el.innerText);
    if (!text || text.length < 8 || text.length > 1600) continue;
    const cells = Array.from(el.querySelectorAll('td,[role="cell"]'))
      .map(x => clean(x.innerText)).filter(Boolean);
    const timeText = cells.find(x => /\b\d{1,2}:\d{2}\b/.test(x)) ||
                     (text.match(/\b\d{1,2}:\d{2}\b/) || [])[0];
    if (!timeText) continue;
    candidateRows++;

    let iso = null;
    const dateValues = [];
    for (const node of [el, ...Array.from(el.querySelectorAll('*'))]) {
      for (const a of Array.from(node.attributes || [])) {
        if (/date|time|datetime/i.test(a.name)) dateValues.push(a.value);
      }
      if (node.tagName === 'TIME' && node.getAttribute('datetime'))
        dateValues.unshift(node.getAttribute('datetime'));
    }
    for (const v of dateValues) {
      iso = toIso(v);
      if (iso) break;
    }

    // Some calendar versions store date and time separately on the row.
    if (!iso) {
      const dateText = cells.find(x =>
        /\b20\d{2}[-/.]\d{1,2}[-/.]\d{1,2}\b/.test(x) ||
        /\b\d{1,2}[-/.]\d{1,2}[-/.]20\d{2}\b/.test(x)
      ) || (text.match(/\b(?:20\d{2}[-/.]\d{1,2}[-/.]\d{1,2}|\d{1,2}[-/.]\d{1,2}[-/.]20\d{2})\b/) || [])[0];
      if (dateText) {
        const d = dateText.match(/\d+/g).map(Number);
        let y, m, day;
        if (d[0] >= 2000) [y,m,day] = d;
        else [day,m,y] = d;
        const tm = timeText.match(/(\d{1,2}):(\d{2})/);
        if (tm && y && m && day) {
          const local = new Date(y, m-1, day, Number(tm[1]), Number(tm[2]), 0);
          if (!Number.isNaN(local.getTime())) iso = local.toISOString();
        }
      }
    }
    if (!iso) continue;

    const meta = [el.className || '', text];
    for (const node of el.querySelectorAll('[title],[aria-label],img')) {
      meta.push(node.getAttribute('title') || '', node.getAttribute('aria-label') || '',
                node.getAttribute('alt') || '');
    }
    const impactText = meta.join(' ').toLowerCase();
    let impact = null;
    if (/high impact|high|3 bulls|three bulls|ثلاث.*(نجوم|ثيران)|تأثير مرتفع|مرتفع/.test(impactText)) impact = 'high';
    else if (/medium impact|medium|2 bulls|two bulls|تأثير متوسط|متوسط/.test(impactText)) impact = 'medium';
    else if (/low impact|low|1 bull|one bull|تأثير منخفض|منخفض/.test(impactText)) impact = 'low';
    if (!impact) { unknownImpact++; continue; }

    const title = cells.find(x => x.length > 3 &&
      !/^\d{1,2}:\d{2}$/.test(x) &&
      !/^[A-Z]{3}$/.test(x) &&
      !/\b20\d{2}[-/.]\d{1,2}[-/.]\d{1,2}\b/.test(x)
    ) || '';
    if (!title) continue;
    const country = cells.find(x => /^[A-Z]{3}$/.test(x)) || '';
    const key = iso + '|' + title;
    if (seen.has(key)) continue;
    seen.add(key);
    out.push({time: iso, country, title: title.slice(0,180), impact});
  }
  return {
    title: document.title,
    url: location.href,
    rowCount: rows.length,
    candidateRows,
    unknownImpact,
    events: out
  };
}
"""

def main():
    print("AZZAM_AUTO - قارئ التقويم الاقتصادي")
    token = getpass.getpass("أدخل BRIDGE_TOKEN (لن يظهر أثناء الكتابة): ").strip()
    if not token:
        print("لم يتم إدخال الرمز؛ تم الإلغاء.")
        return 2
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Playwright غير مثبت. شغّل RUN_INVESTING_READER.bat أولاً.")
        return 2

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(locale="en-US", timezone_id="Asia/Riyadh")
            try:
                page.goto(URL, wait_until="domcontentloaded", timeout=60000)
                page.wait_for_timeout(9000)
                result = page.evaluate(EXTRACT_JS)
            finally:
                browser.close()
    except Exception as exc:
        print("تعذر فتح التقويم:", str(exc))
        return 1

    events = result.get("events", [])
    print("عنوان الصفحة:", result.get("title", ""))
    print("عدد صفوف الصفحة:", result.get("rowCount", 0))
    print("صفوف تبدو كأحداث:", result.get("candidateRows", 0))
    print("أحداث مؤرخة ومصنفة:", len(events))
    print("صفوف تأثيرها غير معروف:", result.get("unknownImpact", 0))

    # Fail closed if the page is empty, event dates are missing, or any
    # event-like row has an unrecognized impact level.
    if not events or result.get("unknownImpact", 0) > 0:
        print("لم تُرسل بيانات: الصفحة فارغة أو بعض الأحداث/التأثيرات غير قابلة للتحقق.")
        print("حماية الأخبار في AZZAM_AUTO لم تتغير.")
        return 1

    payload = {
        "source": "investing.com",
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "events": events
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
            print(body[:2000])
    except HTTPError as exc:
        print("رفض الخادم الطلب:", exc.code, exc.read().decode("utf-8", "replace")[:1200])
        return 1
    except (URLError, TimeoutError) as exc:
        print("تعذر الاتصال بالخادم:", str(exc))
        return 1

    print("تم إرسال تقويم مؤرخ ومصنف. الخادم وحده يحدد حالة الحماية.")
    return 0

if __name__ == "__main__":
    sys.exit(main())
