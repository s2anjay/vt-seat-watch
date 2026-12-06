"""VT seat watch: alerts when a CRN shows up in the public timetable's open-only search.
Runs locally (Task Scheduler) and on GitHub Actions. Notifies via ntfy push (+ ntfy email),
optional CallMeBot WhatsApp. Config via env vars."""
import os, sys, json, urllib.request, urllib.parse, pathlib, datetime

CRN = os.getenv("CRN", "17163")
SUBJ, NUM, TERM = os.getenv("VT_SUBJ", "ISE"), os.getenv("VT_NUM", "2014"), os.getenv("VT_TERM", "202701")
TOPIC = os.getenv("NTFY_TOPIC", "")
EMAIL = os.getenv("ALERT_EMAIL", "")
WA_PHONE, WA_KEY = os.getenv("WA_PHONE", ""), os.getenv("WA_KEY", "")
STATE = pathlib.Path(os.getenv("STATE_DIR", pathlib.Path(__file__).parent)) / f"alerted_{CRN}.flag"
MSG = f"{SUBJ} {NUM} CRN {CRN} has an OPEN seat. Register in Hokie SPA now (swap 17162 -> 17163)."

def is_open():
    data = urllib.parse.urlencode({
        "CAMPUS": "0", "TERMYEAR": TERM, "CORE_CODE": "AR%", "subj_code": SUBJ, "SCHDTYPE": "%",
        "CRSE_NUMBER": NUM, "crn": "", "open_only": "on", "disp_comments_in": "N",
        "sess_code": "%", "BTN_PRESSED": "FIND class sections", "inst_name": ""}).encode()
    html = urllib.request.urlopen("https://selfservice.banner.vt.edu/ssb/HZSKVTSC.P_ProcRequest",
                                  data, timeout=30).read().decode("utf-8", "ignore")
    if SUBJ not in html:  # page changed / error -> don't silently say "full"
        raise RuntimeError("unexpected timetable response")
    return CRN in html

def notify():
    if TOPIC:
        h = {"Title": "TEST - ignore" if MSG.startswith("TEST") else "VT seat OPEN", "Priority": "urgent", "Tags": "rotating_light",
             "Click": "https://banweb.banner.vt.edu/ssb/prod/twbkwbis.P_WWWLogin"}
        urllib.request.urlopen(urllib.request.Request(f"https://ntfy.sh/{TOPIC}", MSG.encode(), h), timeout=20)
    if EMAIL and os.getenv("GMAIL_SCRIPTS"):  # local only: Gmail API via Hermes OAuth token
        sys.path.insert(0, os.getenv("GMAIL_SCRIPTS"))
        import base64; from email.mime.text import MIMEText; from google_api import build_service
        m = MIMEText(MSG); m["to"] = EMAIL; m["subject"] = "VT seat OPEN: " + CRN
        build_service("gmail", "v1").users().messages().send(userId="me",
            body={"raw": base64.urlsafe_b64encode(m.as_bytes()).decode()}).execute()
    if WA_PHONE and WA_KEY:
        q = urllib.parse.urlencode({"phone": WA_PHONE, "text": MSG, "apikey": WA_KEY})
        urllib.request.urlopen(f"https://api.callmebot.com/whatsapp.php?{q}", timeout=20)

if __name__ == "__main__":
    if "--test" in sys.argv:
        MSG = "TEST: VT seat watch is working. " + MSG; notify(); print("test sent"); sys.exit()
    def check():
        op = is_open()
        print(datetime.datetime.now().isoformat(timespec="seconds"), "open=", op, flush=True)
        if op and not STATE.exists():
            notify(); STATE.touch()
        elif not op and STATE.exists():
            STATE.unlink()
    loop_min = int(os.getenv("LOOP_MINUTES", "0"))  # >0: keep checking every 60s for this long
    if not loop_min:
        check(); sys.exit()
    import time
    end = time.time() + loop_min * 60
    while time.time() < end:
        try: check()
        except Exception as e: print("error:", e, flush=True)
        time.sleep(60)
