"""VT seat watch: alerts when a watched CRN goes from full -> open in the public timetable
(open-only search). Runs locally (Task Scheduler) and on GitHub Actions. Notifies via ntfy push,
Gmail (local only), optional CallMeBot WhatsApp. Config via env vars."""
import os, sys, json, time, urllib.request, urllib.parse, pathlib, datetime

TERM = os.getenv("VT_TERM", "202701")
# crn: (subject, number, note, open_now). Sections open right now start as "open",
# so they only alert if they fill up and then reopen.
WATCH = {
    "17163": ("ISE", "2014", "MW 10:10 Savage. Swap 17162 -> 17163.", False),
    "17747": ("MATH", "2114", "TR 12:30-1:45. Swap 17715 -> 17747.", False),
    "17719": ("MATH", "2114", "MWF 2:30 PAM 3001. Swap 17715 -> 17719.", True),
    "22787": ("MATH", "2114", "MWF 2:30 PAM 1003. Swap 17715 -> 22787.", True),
}
TOPIC = os.getenv("NTFY_TOPIC", "")
EMAIL = os.getenv("ALERT_EMAIL", "")
WA_PHONE, WA_KEY = os.getenv("WA_PHONE", ""), os.getenv("WA_KEY", "")
STATE = pathlib.Path(os.getenv("STATE_DIR", pathlib.Path(__file__).parent)) / "state.json"

def open_page(subj, num):
    data = urllib.parse.urlencode({
        "CAMPUS": "0", "TERMYEAR": TERM, "CORE_CODE": "AR%", "subj_code": subj, "SCHDTYPE": "%",
        "CRSE_NUMBER": num, "crn": "", "open_only": "on", "disp_comments_in": "N",
        "sess_code": "%", "BTN_PRESSED": "FIND class sections", "inst_name": ""}).encode()
    html = urllib.request.urlopen("https://selfservice.banner.vt.edu/ssb/HZSKVTSC.P_ProcRequest",
                                  data, timeout=30).read().decode("utf-8", "ignore")
    if subj not in html:  # page changed / error -> don't silently say "full"
        raise RuntimeError("unexpected timetable response")
    return html

def notify(msg, title="VT seat OPEN"):
    if TOPIC:
        h = {"Title": title, "Priority": "urgent", "Tags": "rotating_light",
             "Click": "https://banweb.banner.vt.edu/ssb/prod/twbkwbis.P_WWWLogin"}
        urllib.request.urlopen(urllib.request.Request(f"https://ntfy.sh/{TOPIC}", msg.encode(), h), timeout=20)
    if EMAIL and os.getenv("GMAIL_SCRIPTS"):  # local only: Gmail API via Hermes OAuth token
        sys.path.insert(0, os.getenv("GMAIL_SCRIPTS"))
        import base64; from email.mime.text import MIMEText; from google_api import build_service
        m = MIMEText(msg); m["to"] = EMAIL; m["subject"] = title
        build_service("gmail", "v1").users().messages().send(userId="me",
            body={"raw": base64.urlsafe_b64encode(m.as_bytes()).decode()}).execute()
    if WA_PHONE and WA_KEY:
        q = urllib.parse.urlencode({"phone": WA_PHONE, "text": msg, "apikey": WA_KEY})
        urllib.request.urlopen(f"https://api.callmebot.com/whatsapp.php?{q}", timeout=20)

def check():
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    pages = {}
    for crn, (subj, num, note, open_now) in WATCH.items():
        if (subj, num) not in pages: pages[(subj, num)] = open_page(subj, num)
        now = crn in pages[(subj, num)]
        if now and not state.get(crn, open_now):
            notify(f"{subj} {num} CRN {crn} has an OPEN seat. {note} Register in Hokie SPA now.",
                   f"VT seat OPEN: {subj} {num} {crn}")
        state[crn] = now
    STATE.write_text(json.dumps(state))
    print(datetime.datetime.now().isoformat(timespec="seconds"),
          " ".join(f"{c}={'open' if v else 'full'}" for c, v in state.items()), flush=True)

if __name__ == "__main__":
    if "--test" in sys.argv:
        notify("TEST: VT seat watch is working. Watching " + ", ".join(WATCH), "TEST - ignore")
        print("test sent"); sys.exit()
    loop_min = int(os.getenv("LOOP_MINUTES", "0"))  # >0: keep checking every 60s for this long
    if not loop_min:
        check(); sys.exit()
    end = time.time() + loop_min * 60
    while time.time() < end:
        try: check()
        except Exception as e: print("error:", e, flush=True)
        time.sleep(60)
