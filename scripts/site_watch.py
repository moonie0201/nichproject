#!/usr/bin/env python3
"""investiqs.net daily regression watch (replaces the cloud routine "investiqs 일일 수익화 점검",
disabled 2026-12-07: it ran on a 2026-09-01 copy of GitHub main and could not push).

Checks, all live over HTTPS:
  1. /          -> 301 to /ko/          (200 + noindex here would be a fatal regression)
  2. /ko/sitemap.xml: every <loc> answers 200
  3. /robots.txt and /llms.txt answer 200
  4. /ko/tools/dividend-calculator/ answers 200 and renders the iq-ticker selector

Writes one dated entry at the top of survey/daily-log.md (not committed) and sends
ops-event `investiqs-watch` ok/fail, which reaches Telegram. Cron: 07:00 KST.
"""

import concurrent.futures as cf
import re
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

SITE = "https://investiqs.net"
LOG = Path(__file__).resolve().parent.parent / "survey" / "daily-log.md"
UA = {"User-Agent": "investiqs-site-watch/1 (+owner monitoring)"}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def fetch(url, follow=True, tries=3):
    """(status, location, body) — retries network errors and 5xx twice."""
    opener = urllib.request.build_opener() if follow else urllib.request.build_opener(NoRedirect)
    for i in range(tries):
        try:
            with opener.open(urllib.request.Request(url, headers=UA), timeout=30) as r:
                return r.status, r.headers.get("Location"), r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code < 500 or i == tries - 1:
                return e.code, e.headers.get("Location"), ""
        except (urllib.error.URLError, TimeoutError) as e:
            if i == tries - 1:
                return 0, None, str(e)


def checks():
    problems, notes = [], []
    st, loc, _ = fetch(SITE + "/", follow=False)
    if st not in (301, 308) or not (loc or "").rstrip("/").endswith("/ko"):
        problems.append(f"루트: {st} → {loc} (301 → /ko/ 아님)")
    else:
        notes.append(f"루트 {st}→/ko/")

    st, _, xml = fetch(SITE + "/ko/sitemap.xml")
    urls = re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", xml) if st == 200 else []
    if not urls:
        problems.append(f"sitemap: {st}, URL 0개")
    else:
        with cf.ThreadPoolExecutor(4) as ex:
            bad = [(u, s) for u, (s, _, _) in zip(urls, ex.map(lambda u: fetch(u)[:1] + (None, None), urls)) if s != 200]
        if bad:
            problems.append(f"sitemap {len(urls)}개 중 {len(bad)}개 비정상: " + ", ".join(f"{u} {s}" for u, s in bad[:5]))
        else:
            notes.append(f"sitemap {len(urls)}개 전수 200")

    for path in ("/robots.txt", "/llms.txt"):
        st = fetch(SITE + path)[0]
        (notes if st == 200 else problems).append(f"{path} {st}")

    st, _, html = fetch(SITE + "/ko/tools/dividend-calculator/")
    if st != 200 or "iq-ticker" not in html:
        problems.append(f"배당 계산기: {st}, iq-ticker {'있음' if 'iq-ticker' in html else '없음'}")
    else:
        notes.append("배당 계산기 200 + iq-ticker")
    return problems, notes


def write_log(problems, notes):
    today = datetime.now(timezone(timedelta(hours=9))).strftime("%Y-%m-%d")
    body = "정상 — " + ", ".join(notes) if not problems else "**회귀 발견**\n" + "\n".join(f"- {p}" for p in problems)
    entry = f"## {today} (로컬 site_watch)\n\n- 회귀 감시: {body}\n"
    text = LOG.read_text() if LOG.exists() else "# 일일 로그\n"
    head, _, rest = text.partition("\n\n")
    if f"## {today} (로컬 site_watch)" not in text:
        LOG.write_text(f"{head}\n\n{entry}\n{rest}")
    return entry


def main():
    problems, notes = checks()
    print(write_log(problems, notes))
    ops = Path.home() / ".local/bin/ops-event"
    status, msg = ("fail", "; ".join(problems)[:280]) if problems else ("ok", "; ".join(notes)[:280])
    subprocess.run([str(ops), "investiqs-watch", status, msg], check=False)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
