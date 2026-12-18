#!/usr/bin/env python3
"""AZZAM_AUTO Investing.com calendar reader.
Only submits explicitly dated, impact-classified calendar rows.
An empty/blocked/unparseable page never clears the server's fail-closed gate.
"""
import getpass
import json
import sys
import time
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

URL = "https://sa.investing.com/economic-calendar"
ENDPOINT = "https://azzam-auto-api-gf2s.onrender.com/bridge/investing-calendar"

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


def fetch_and_send(token):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Playwright غير مثبت. شغّل RUN_INVESTING_READER.bat أولاً.")
        return False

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
        return False

    events = result.get("events", [])
    print("عنوان الصفحة:", result.get("title", ""))
    print("عدد صفوف الصفحة:", result.get("rowCount", 0))
    print("صفوف تبدو كأحداث:", result.get("candidateRows", 0))
    print("أحداث مؤرخة ومصنفة:", len(events))
    print("صفوف تأثيرها غير معروف:", result.get("unknownImpact", 0))

    # Never submit an empty, blocked, or partly-unclassified calendar snapshot.
    if not events or result.get("unknownImpact", 0) > 0:
        print("لم تُرسل بيانات: الصفحة فارغة أو بعض الأحداث/التأثيرات غير قابلة للتحقق.")
        print("حماية الأخبار في AZZAM_AUTO تبقى fail-closed.")
        return False

    # Build the coverage window only from dates actually present in the
    # scraped calendar rows. If the visible calendar does not cover now,
    # do not claim coverage and do not update the server.
    riyadh = ZoneInfo("Asia/Riyadh")
    parsed_times = []
    normalized_events = []
    try:
        for event in events:
            dt = datetime.fromisoformat(str(event["time"]).replace("Z", "+00:00"))
            if dt.tzinfo is None:
                raise ValueError("event time is missing timezone")
            dt_riyadh = dt.astimezone(riyadh)
            parsed_times.append(dt_riyadh)
            normalized_events.append({
                "title": str(event["title"])[:180],
                "country": str(event.get("country", ""))[:12],
                "impact": event["impact"],
                "time": dt.astimezone(timezone.utc).isoformat()
            })
    except Exception as exc:
        print("تعذر التحقق من تواريخ الأحداث:", str(exc))
        print("حماية الأخبار لم تتغير.")
        return False

    first_day = min(x.date() for x in parsed_times)
    last_day = max(x.date() for x in parsed_times)
    coverage_start = datetime.combine(first_day, datetime.min.time(), tzinfo=riyadh)
    coverage_end = datetime.combine(last_day + timedelta(days=1), datetime.min.time(), tzinfo=riyadh)
    now_riyadh = datetime.now(riyadh)

    if not (coverage_start <= now_riyadh <= coverage_end):
        print("لم تُرسل البيانات: نطاق التواريخ الظاهر في التقويم لا يثبت تغطية الوقت الحالي.")
        print("نطاق التقويم:", coverage_start.isoformat(), "إلى", coverage_end.isoformat())
        print("حماية الأخبار لم تتغير.")
        return False

    payload = {
        "source": "investing.com",
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "coverage_start": coverage_start.isoformat(),
        "coverage_end": coverage_end.isoformat(),
        "events": normalized_events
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
            return 200 <= response.status < 300
    except HTTPError as exc:
        print("رفض الخادم الطلب:", exc.code, exc.read().decode("utf-8", "replace")[:1200])
        return False
    except (URLError, TimeoutError) as exc:
        print("تعذر الاتصال بالخادم:", str(exc))
        return False


def main():
    print("AZZAM_AUTO - قارئ تقويم Investing.com المحلي")
    token = getpass.getpass("أدخل BRIDGE_TOKEN (لن يظهر أثناء الكتابة): ").strip()
    if not token:
        print("لم يتم إدخال الرمز؛ تم الإلغاء.")
        return 2

    print("بدأ القارئ. سيحدّث التقويم كل 5 دقائق. أوقفه باستخدام Ctrl+C.")
    while True:
        try:
            print("\\n[" + datetime.now().astimezone().isoformat(timespec="seconds") + "] فحص التقويم...")
            fetch_and_send(token)
            print("موعد الفحص التالي بعد 300 ثانية.")
            time.sleep(300)
        except KeyboardInterrupt:
            print("\\nتم إيقاف قارئ التقويم.")
            return 0
        except Exception as exc:
            print("خطأ غير متوقع؛ الحماية تبقى fail-closed:", str(exc))
            time.sleep(300)


if __name__ == "__main__":
    sys.exit(main())
