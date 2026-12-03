"""Live sponsored jobs: Canada Job Bank ads flagged 'LMIA requested' / 'Approved LMIA' and open to international
candidates (fglo=1). Writes data/live_ca.json and jobs.html with DIRECT links to each ad. Run: python livejobs.py"""
import os, re, json, html, datetime, urllib.request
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
