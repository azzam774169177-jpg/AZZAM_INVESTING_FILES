#!/usr/bin/env python3
"""AZZAM_AUTO Investing.com calendar reader.
Only submits explicitly dated, impact-classified calendar rows.
An empty/blocked/unparseable page never clears the server's fail-closed gate.
"""
import getpass
import json
import sys
import time
import os
import shutil
import subprocess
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
    if (/★★★|★\s*★\s*★|high impact|high|3 bulls|three bulls|ثلاث.*(نجوم|ثيران)|تأثير مرتفع|مرتفع/.test(impactText)) impact = 'high';
    else if (/★★(?!★)|★\s*★(?!\s*★)|medium impact|medium|2 bulls|two bulls|تأثير متوسط|متوسط/.test(impactText)) impact = 'medium';
    else if (/★(?!★)|low impact|low|1 bull|one bull|تأثير منخفض|منخفض/.test(impactText)) impact = 'low';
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
  // Read visible text from the full document, including nested shadow roots.
  // Investing.com may render the empty-state message outside the ordinary body text.
  const textParts = [];
  const collectText = root => {
    if (!root) return;
    if (root.nodeType === Node.ELEMENT_NODE) {
      const el = root;
      if (el.innerText) textParts.push(el.innerText);
      if (el.getAttribute) {
        textParts.push(el.getAttribute('aria-label') || '');
        textParts.push(el.getAttribute('title') || '');
      }
      if (el.shadowRoot) collectText(el.shadowRoot);
    } else if (root.nodeType === Node.TEXT_NODE && root.nodeValue) {
      textParts.push(root.nodeValue);
    }
    for (const child of Array.from(root.childNodes || [])) collectText(child);
  };
  collectText(document.documentElement);
  const bodyText = clean(textParts.join(' ')).replace(/[\u0640\u064B-\u065F\u0670]/g, '');
  const emptyState = /لا\\s*يوجد\\s*حدث\\s*مدرج|لا\\s*توجد\\s*أحداث(?:\\s*لعرضها)?|no\\s*events\\s*(?:to\\s*display|found)/i.test(bodyText);
  const calendarHeader = Array.from(document.querySelectorAll('table')).some(table => {
    const h = clean(table.querySelector('thead')?.innerText || table.querySelector('tr')?.innerText || '');
    return /وقت/.test(h) && /عملة/.test(h) && /حدث/.test(h) && /أهمية/.test(h);
  });
  return {
    title: document.title,
    url: location.href,
    rowCount: rows.length,
    candidateRows,
    unknownImpact,
    emptyState,
    calendarHeader,
    events: out
  };
}
"""


EDGE_PROCESS = None


def open_investing_page(playwright):
    global EDGE_PROCESS
    # Use a dedicated copy of the last-used Edge profile, launched with local CDP.
    # This avoids touching/locking the user's original Edge profile.
    import subprocess
    import urllib.request

    local_app_data = os.environ.get("LOCALAPPDATA")
    if not local_app_data:
        raise RuntimeError("LOCALAPPDATA is unavailable; run from the Windows desktop session.")

    source_dir = os.path.join(local_app_data, "Microsoft", "Edge", "User Data")
    local_state_path = os.path.join(source_dir, "Local State")
    profile_name = "Default"
    try:
        with open(local_state_path, "r", encoding="utf-8") as state_file:
            profile_name = json.load(state_file).get("profile", {}).get("last_used", "Default")
    except (OSError, ValueError, TypeError):
        pass

    automation_dir = os.path.join(local_app_data, "AZZAM_Edge_Automation_Profile")
    target_profile = os.path.join(automation_dir, profile_name)
    if not os.path.isfile(local_state_path):
        raise RuntimeError("Original Edge Local State file was not found.")
    source_profile = os.path.join(source_dir, profile_name)
    if not os.path.isdir(source_profile):
        raise RuntimeError("Last-used Edge profile folder was not found: " + profile_name)

    # Refresh the isolated copy from the user's current Edge profile each run.
    # The original Edge profile is never modified.
    if os.path.isdir(automation_dir):
        shutil.rmtree(automation_dir, ignore_errors=True)
    os.makedirs(automation_dir, exist_ok=True)
    ignored = shutil.ignore_patterns(
        "Cache", "Code Cache", "GPUCache", "GrShaderCache", "ShaderCache",
        "Crashpad", "BrowserMetrics", "SingletonLock", "SingletonCookie",
        "SingletonSocket", "LOCK", "lockfile"
    )
    shutil.copy2(local_state_path, os.path.join(automation_dir, "Local State"))
    shutil.copytree(source_profile, target_profile, ignore=ignored)
    print("تم تحديث نسخة العمل من ملف Edge الحالي.")
    print("ملف Edge الأصلي لم يتم تعديله.")

    edge_path = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
    if not os.path.isfile(edge_path):
        edge_path = r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"
    if not os.path.isfile(edge_path):
        raise RuntimeError("Microsoft Edge executable was not found.")

    debug_url = "http://127.0.0.1:9223/json/version"
    EDGE_PROCESS = subprocess.Popen([
            edge_path,
            "--remote-debugging-address=127.0.0.1",
            "--remote-debugging-port=9223",
            "--user-data-dir=" + automation_dir,
            "--profile-directory=" + profile_name,
            "--no-first-run",
            "--no-default-browser-check",
            "--app=" + URL,
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    browser = None
    last_error = None
    for _ in range(30):
        try:
            browser = playwright.chromium.connect_over_cdp("http://127.0.0.1:9223", timeout=3000)
            break
        except Exception as exc:
            last_error = exc
            time.sleep(1)
    if browser is None:
        raise RuntimeError("Could not connect to Edge CDP on port 9222: " + str(last_error))

    if not browser.contexts:
        raise RuntimeError("Edge CDP connected but no browser context was found.")
    context = browser.contexts[0]
    pages = context.pages
    page = next((p for p in pages if "investing.com" in (p.url or "").lower()), None)
    if page is None:
        page = pages[0] if pages else context.new_page()
        page.goto(URL, wait_until="domcontentloaded", timeout=60000)
    return context, page, profile_name, browser


def fetch_and_send(page, token):
    try:
        if "investing.com" not in (page.url or "").lower():
            page.goto(URL, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(9000)
        else:
            page.wait_for_timeout(1500)
        result = page.evaluate(EXTRACT_JS)
    except Exception as exc:
        print("تعذر قراءة تقويم Investing.com:", str(exc))
        return False

    events = result.get("events", [])
    print("عنوان الصفحة:", result.get("title", ""))
    print("عدد صفوف الصفحة:", result.get("rowCount", 0))
    print("صفوف تبدو كأحداث:", result.get("candidateRows", 0))
    print("أحداث مؤرخة ومصنفة:", len(events))
    print("صفوف تأثيرها غير معروف:", result.get("unknownImpact", 0))
    print("حالة لا توجد أحداث:", result.get("emptyState", False))
    print("تم العثور على جدول التقويم:", result.get("calendarHeader", False))

    riyadh = ZoneInfo("Asia/Riyadh")
    normalized_events = []
    parsed_times = []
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
                "time": dt.astimezone(timezone.utc).isoformat(),
            })
    except Exception as exc:
        print("تعذر التحقق من تواريخ الأحداث:", str(exc))
        print("حماية الأخبار لم تتغير.")
        return False

    now_riyadh = datetime.now(riyadh)
    if not events:
        # Accept zero events only when Investing.com explicitly renders its
        # no-events message and the economic-calendar header is present.
        if not (result.get("emptyState") and result.get("calendarHeader")
                and result.get("url", "").startswith(URL)):
            print("لم تُرسل بيانات: لا يوجد دليل كافٍ على أن التقويم حمّل حالة صفر أخبار.")
            print("حماية الأخبار في AZZAM_AUTO تبقى fail-closed.")
            return False
        coverage_start = datetime.combine(now_riyadh.date(), datetime.min.time(), tzinfo=riyadh)
        coverage_end = coverage_start + timedelta(days=1)
        print("تم التحقق من رسالة التقويم الرسمية: لا توجد أحداث لليوم.")
    else:
        if result.get("unknownImpact", 0) > 0:
            print("لم تُرسل بيانات: توجد أحداث لم يمكن تصنيف تأثيرها.")
            print("حماية الأخبار في AZZAM_AUTO تبقى fail-closed.")
            return False
        # Coverage is bounded by the actual dates returned by the calendar rows.
        first_day = min(x.date() for x in parsed_times)
        last_day = max(x.date() for x in parsed_times)
        coverage_start = datetime.combine(first_day, datetime.min.time(), tzinfo=riyadh)
        coverage_end = datetime.combine(last_day + timedelta(days=1), datetime.min.time(), tzinfo=riyadh)
        if not (coverage_start <= now_riyadh <= coverage_end):
            print("لم تُرسل البيانات: التواريخ المستخرجة لا تثبت تغطية الوقت الحالي.")
            print("نطاق الأحداث:", coverage_start.isoformat(), "إلى", coverage_end.isoformat())
            print("حماية الأخبار لم تتغير.")
            return False

    payload = {
        "source": "investing.com",
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "coverage_start": coverage_start.isoformat(),
        "coverage_end": coverage_end.isoformat(),
        "events": normalized_events,
    }
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = Request(ENDPOINT, data=data, headers={
        "Content-Type": "application/json",
        "Authorization": "Bearer " + token,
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
    global EDGE_PROCESS
    base = os.path.dirname(os.path.abspath(__file__))
    stop_file = os.path.join(base, '.azzam_reader.stop')
    pid_file = os.path.join(base, '.azzam_reader.pid')
    print('AZZAM ECONOMIC CALENDAR — قارئ Investing.com')
    token = getpass.getpass('Enter BRIDGE_TOKEN (NOT your Investing.com password; input is hidden): ').strip()
    if not token: return 2
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print('Playwright غير مثبت.'); return 2
    with open(pid_file, 'w', encoding='ascii') as pf: pf.write(str(os.getpid()))
    browser = None
    try:
        with sync_playwright() as p:
            while not os.path.exists(stop_file):
                try:
                    context, page, profile_name, browser = open_investing_page(p)
                    print('تم تشغيل Edge المعزول. ملف العمل:', profile_name)
                    while not os.path.exists(stop_file):
                        print('\\n[' + datetime.now().astimezone().isoformat(timespec='seconds') + '] فحص التقويم...')
                        fetch_and_send(page, token)
                        for _ in range(300):
                            if os.path.exists(stop_file): break
                            time.sleep(1)
                except KeyboardInterrupt: break
                except Exception as exc:
                    print('تعطل القارئ أو Edge؛ إعادة المحاولة تلقائياً:', str(exc))
                    for _ in range(15):
                        if os.path.exists(stop_file): break
                        time.sleep(1)
                finally:
                    try:
                        if browser: browser.close()
                    except Exception: pass
                    browser = None
                    if EDGE_PROCESS is not None:
                        try:
                            if EDGE_PROCESS.poll() is None:
                                EDGE_PROCESS.terminate()
                                try: EDGE_PROCESS.wait(timeout=8)
                                except Exception: EDGE_PROCESS.kill()
                        except Exception: pass
                        EDGE_PROCESS = None
        print('تم إيقاف قارئ التقويم.'); return 0
    finally:
        try:
            if browser: browser.close()
        except Exception: pass
        if EDGE_PROCESS is not None:
            try:
                if EDGE_PROCESS.poll() is None: EDGE_PROCESS.terminate()
            except Exception: pass
            EDGE_PROCESS = None
        try: os.remove(pid_file)
        except OSError: pass

if __name__ == '__main__':
    sys.exit(main())
