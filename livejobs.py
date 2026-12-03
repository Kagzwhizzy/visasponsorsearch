"""Live sponsored jobs: Canada Job Bank ads flagged 'LMIA requested' / 'Approved LMIA' and open to international
candidates (fglo=1). Writes data/live_ca.json and jobs.html with DIRECT links to each ad. Run: python livejobs.py"""
import os, re, json, html, datetime, urllib.request, urllib.parse
HERE = os.path.dirname(os.path.abspath(__file__))
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0"}
MAX_AGE = 45  # days
today = datetime.date.today()


def get(u):
    return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60).read().decode("utf-8", "replace")


def clean(s):
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s or ""))).strip()


jobs = {}
for flag, label in (("101020", "Approved LMIA"), ("101010", "LMIA requested")):
    for p in range(1, 15):
        try:
            t = get("https://www.jobbank.gc.ca/jobsearch/jobsearch?sort=D&fglo=1&fskl=%s&page=%d" % (flag, p))
        except Exception as e:
            print("page fail", flag, p, e); break
        arts = re.findall(r'(?s)<article[^>]*id="article-(\d+)"(.*?)</article>', t)
        if not arts: break
        old = 0
        for jid, b in arts:
            f = lambda c: clean((re.search(r'(?s)<span class="%s">(.*?)</span>' % c, b) if c == "noctitle" else re.search(r'(?s)<li class="%s">(.*?)</li>' % c, b) or [None, ""])[1] if (re.search(r'(?s)<span class="%s">(.*?)</span>' % c, b) if c == "noctitle" else re.search(r'(?s)<li class="%s">(.*?)</li>' % c, b)) else "")
            try:
                d = datetime.datetime.strptime(f("date"), "%B %d, %Y").date()
            except ValueError:
                d = today
            if (today - d).days > MAX_AGE:
                old += 1; continue
            if jid in jobs: continue
            jobs[jid] = {"id": jid, "title": f("noctitle").capitalize(), "employer": f("business"),
                         "place": f("location").replace("Location", "").strip(), "salary": f("salary").replace("Salary", "").strip(),
                         "date": d.isoformat(), "lmia": label,
                         "url": "https://www.jobbank.gc.ca/jobsearch/jobposting/%s?source=searchresults" % jid}
        if old == len(arts): break

rows = sorted(jobs.values(), key=lambda j: j["date"], reverse=True)
os.makedirs(os.path.join(HERE, "data"), exist_ok=True)
json.dump(rows, open(os.path.join(HERE, "data", "live_ca.json"), "w", encoding="utf-8"), ensure_ascii=False)

e = html.escape
css = open(os.path.join(HERE, "index.html"), encoding="utf-8").read().split("<style>")[1].split("</style>")[0]
trs = "".join(
    '<tr><td><b>%s</b><br><span style="color:#5a6577">%s</span></td><td>%s</td><td>%s</td><td><span class="tag">%s</span><br><span style="font-size:12px;color:#5a6577">%s</span></td>'
    '<td><a class="ap" href="%s" target="_blank" rel="nofollow noopener">Apply &rarr;</a></td></tr>'
    % (e(j["title"]), e(j["employer"]), e(j["place"]), e(j["salary"]), e(j["lmia"]), e(j["date"]), e(j["url"])) for j in rows)
page = ('<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>Canada jobs with LMIA (visa sponsorship) – live list, updated daily | Visa Sponsor Search</title>'
        '<meta name="description" content="%d live Canadian job ads where the employer has requested or received an LMIA to hire foreign workers. Direct links to each official Job Bank ad. Updated %s.">'
        '<link rel="canonical" href="https://visasponsorsearch.com/jobs.html"><style>%s .ap{background:#1d7a46;color:#fff;padding:7px 12px;border-radius:7px;text-decoration:none;font-weight:700;white-space:nowrap}</style></head><body>'
        '<header><h1>Live Canada jobs with visa sponsorship (LMIA)</h1><p>%d current job ads on the official Job Bank where the employer has requested or received an LMIA to hire foreign workers – updated %s</p></header>'
        '<div class="box"><p style="font-size:14px"><a href="index.html">&larr; Sponsor search</a> · <a href="cv.html"><b>Build your CV</b></a></p>'
        '<p style="font-size:14px;background:#fff8e6;border:1px solid #f0dca8;border-radius:8px;padding:10px">Each <b>Apply</b> button opens the employer\'s official ad on Job Bank (Government of Canada), where you will find how to apply (email, website or in person). '
        '"LMIA requested" means the employer has applied for permission to hire a foreign worker; "Approved LMIA" means it was granted. Ads close fast – apply early. Never pay anyone for a job or an LMIA.</p>'
        '<div class="signup"></div><div class="ad"></div>'
        '<table><thead><tr><th>Job / employer</th><th>Location</th><th>Salary</th><th>LMIA / posted</th><th></th></tr></thead><tbody>%s</tbody></table></div>'
        '<footer>Source: Job Bank, Government of Canada (jobbank.gc.ca). We are not the employer or a recruitment agency and never charge for jobs.</footer>'
        '<script src="site.js" defer></script></body></html>') % (len(rows), today.isoformat(), css, len(rows), today.isoformat(), trs)
open(os.path.join(HERE, "jobs.html"), "w", encoding="utf-8").write(page)
print("live Canada LMIA jobs:", len(rows), "approved:", sum(j["lmia"] == "Approved LMIA" for j in rows))


# ---------------- UK & USA live jobs via Adzuna (only employers on the official sponsor lists) ----------------
AID, AKEY = os.environ.get("ADZUNA_APP_ID", ""), os.environ.get("ADZUNA_APP_KEY", "")
import gzip as _gz


def _norm(n):
    n = re.sub(r"[^a-z0-9 ]", " ", (n or "").lower())
    n = re.sub(r"\b(limited|ltd|inc|llc|llp|plc|corp|corporation|co|company|group|uk|the|lp)\b", " ", n)
    return re.sub(r"\s+", " ", n).strip()


def _sponsors(country):
    d = json.load(open(os.path.join(HERE, "data", country.lower() + ".json"), encoding="utf-8"))
    return {_norm(r[0]) for r in d["r"] if len(_norm(r[0])) >= 4}


QUERIES = ["care assistant", "support worker", "healthcare assistant", "nurse", "chef", "cook", "kitchen", "housekeeping", "hotel",
           "warehouse", "driver", "welder", "electrician", "carpenter", "mechanic", "farm", "butcher", "cleaner", "senior care", "software engineer"]
if AID and AKEY:
    for cc, country, minjobs in (("gb", "UK", 0), ("us", "USA", 0)):
        try:
            spons = _sponsors(country)
        except Exception as e:
            print("no sponsor data", country, e); continue
        found = {}
        for q in QUERIES:
            for pg in (1, 2):
                u = "https://api.adzuna.com/v1/api/jobs/%s/search/%d?app_id=%s&app_key=%s&results_per_page=50&max_days_old=21&what=%s&content-type=application/json" % (
                    cc, pg, AID, AKEY, urllib.parse.quote(q))
                try:
                    res = json.loads(get(u)).get("results", [])
                except Exception as e:
                    print("adzuna fail", cc, q, e); break
                for j in res:
                    emp = (j.get("company") or {}).get("display_name", "")
                    if _norm(emp) not in spons: continue
                    jid = str(j.get("id"))
                    sal = ""
                    if j.get("salary_min"):
                        sal = ("£" if cc == "gb" else "$") + "{:,.0f}".format(j["salary_min"]) + ((" – {:,.0f}".format(j["salary_max"])) if j.get("salary_max") and j["salary_max"] != j["salary_min"] else "")
                    found[jid] = {"id": jid, "title": clean(j.get("title")), "employer": emp, "place": (j.get("location") or {}).get("display_name", ""),
                                  "salary": sal, "date": (j.get("created") or "")[:10], "lmia": "Licensed sponsor" if cc == "gb" else "H-1B sponsor",
                                  "url": j.get("redirect_url")}
                if len(res) < 50: break
        rows2 = sorted(found.values(), key=lambda x: x["date"], reverse=True)[:400]
        json.dump(rows2, open(os.path.join(HERE, "data", "live_%s.json" % cc), "w", encoding="utf-8"), ensure_ascii=False)
        print("live", country, "jobs from sponsors:", len(rows2))
else:
    print("Adzuna keys not set - UK/USA live jobs skipped")
