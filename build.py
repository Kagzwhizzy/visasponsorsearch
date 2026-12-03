"""Visa Sponsor Search - prototype builder. Downloads UK sponsor register + uses Canada LMIA xlsx files,
writes data.json and index.html into this folder. Run: python build.py"""
import os, re, csv, io, json, glob, urllib.request
import openpyxl
HERE = os.path.dirname(os.path.abspath(__file__))
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0"}
get = lambda u: urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=120).read()
rows = []

# UK register of licensed sponsors (workers)
page = get("https://www.gov.uk/government/publications/register-of-licensed-sponsors-workers").decode("utf-8", "replace")
csv_url = re.search(r'href="(https://assets\.publishing\.service\.gov\.uk/[^"]+\.csv)"', page).group(1)
data = get(csv_url).decode("utf-8-sig", "replace")
for r in csv.DictReader(io.StringIO(data)):
    name = (r.get("Organisation Name") or "").strip()
    if name:
        rows.append(["UK", name, (r.get("Town/City") or "").strip().title(), (r.get("Route") or "").strip(), (r.get("Type & Rating") or "").strip()])
uk = len(rows)

# Canada LMIA positive employers (quarterly xlsx already downloaded by the job kit)
seen = set()
for f in sorted(glob.glob(os.path.join(HERE, "lmia", "*.xlsx")), reverse=True):
    q = re.search(r"(20\d\d)[-_ ]?q(\d)", os.path.basename(f), re.I)
    tag = "%s Q%s" % q.groups() if q else os.path.basename(f)[:20]
    ws = openpyxl.load_workbook(f, read_only=True).active
    hdr = None
    for r in ws.iter_rows(values_only=True):
        cells = [str(c or "").strip() for c in r]
        if hdr is None:
            if "employer" in [c.lower() for c in cells]:
                hdr = [c.lower() for c in cells]
            continue
        def col(word):
            for i, h in enumerate(hdr):
                if word in h and i < len(cells):
                    return cells[i]
            return ""
        name = col("employer")
        if not name or name.lower().startswith("employer"):
            continue
        occ = re.sub(r"^\d+-", "", col("occupation"))
        key = (name.lower(), occ.lower())
        if key in seen:
            continue
        seen.add(key)
        rows.append(["Canada", name, (col("address").split(",")[0].strip().title() + ", " + col("province").strip()).strip(", "), occ, "LMIA approved " + tag])

# USA: USCIS H-1B Employer Data Hub (approved H-1B petitions by employer)
NAICS = {"11":"Agriculture","21":"Mining, oil & gas","22":"Utilities","23":"Construction","31":"Manufacturing","32":"Manufacturing","33":"Manufacturing","42":"Wholesale trade","44":"Retail","45":"Retail","48":"Transport & logistics","49":"Transport & logistics","51":"Information & IT","52":"Finance & insurance","53":"Real estate","54":"Professional, scientific & technical","55":"Management of companies","56":"Admin & support services","61":"Education","62":"Health care & social assistance","71":"Arts & recreation","72":"Hotels & food services","81":"Other services","92":"Public administration"}
try:
    page = get("https://www.uscis.gov/tools/reports-and-studies/h-1b-employer-data-hub/h-1b-employer-data-hub-files").decode("utf-8", "replace")
    files = sorted(set(re.findall(r'/sites/default/files/document/data/h1b_datahubexport-(20\d\d)\.csv', page)))
    fy = files[-1]
    data = get("https://www.uscis.gov/sites/default/files/document/data/h1b_datahubexport-%s.csv" % fy).decode("utf-8-sig", "replace")
    os.makedirs(os.path.join(HERE, "usdata"), exist_ok=True)
except Exception as e:
    fy, data = None, None
    print("USCIS download failed:", e)
if not data:
    loc = sorted(glob.glob(os.path.join(HERE, "usdata", "h1b_datahubexport-*.csv")))
    if loc:
        fy = re.search(r"(20\d\d)", os.path.basename(loc[-1])).group(1)
        data = open(loc[-1], encoding="utf-8-sig", errors="replace").read()
        print("USA: using local file", os.path.basename(loc[-1]))
if data:
    agg = {}
    for r in csv.DictReader(io.StringIO(data)):
        name = (r.get("Employer") or "").strip()
        appr = int(r.get("Initial Approval") or 0) + int(r.get("Continuing Approval") or 0)
        if not name or appr <= 0: continue
        town = ("%s, %s" % ((r.get("City") or "").strip().title(), (r.get("State") or "").strip())).strip(", ")
        k = (name.upper(), town)
        if k not in agg: agg[k] = [name.title() if name.isupper() else name, town, NAICS.get(str(r.get("NAICS") or "")[:2], "Other"), 0]
        agg[k][3] += appr
    for n, t, ind, a in agg.values():
        rows.append(["USA", n, t, "H-1B – " + ind, "H-1B approved FY%s (%d)" % (fy, a)])
    print("USA", len(agg))

import html, collections, datetime, gzip
SITE = "https://visasponsorsearch.com"
TODAY = datetime.date.today().isoformat()

# merge duplicates: one row per (country, employer, town); routes/jobs and statuses joined
m = collections.OrderedDict()
for c, n, t, j, s in rows:
    k = (c, n.lower(), t.lower())
    if k not in m:
        m[k] = [c, n, t, [], []]
    if j and j not in m[k][3]: m[k][3].append(j)
    if s and s not in m[k][4]: m[k][4].append(s)
rows = [[c, n, t, "; ".join(j[:6]), s[0] if c == "UK" else (s[0] + (" +%d more" % (len(s) - 1) if len(s) > 1 else ""))] for c, n, t, j, s in m.values()]

# compact per-country search files: dictionaries for town/job/status, rows = [name, ti, ji, si]
os.makedirs(os.path.join(HERE, "data"), exist_ok=True)
for country in ("UK", "Canada", "USA"):
    sub = [r for r in rows if r[0] == country]
    T, J, S = {}, {}, {}
    ix = lambda d, v: d.setdefault(v, len(d))
    packed = [[r[1], ix(T, r[2]), ix(J, r[3]), ix(S, r[4])] for r in sub]
    out = {"t": list(T), "j": list(J), "s": list(S), "r": packed}
    raw = json.dumps(out, ensure_ascii=False, separators=(",", ":")).encode()
    open(os.path.join(HERE, "data", country.lower() + ".json"), "wb").write(raw)
    print(country, len(sub), "rows", round(len(raw) / 1e6, 1), "MB raw,", round(len(gzip.compress(raw)) / 1e6, 1), "MB gzipped")
if os.path.exists(os.path.join(HERE, "data.json")): os.remove(os.path.join(HERE, "data.json"))

# static city pages for Google (cities with 15+ sponsors)
def slug(s): return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:60]
CSS = open(os.path.join(HERE, "index.html"), encoding="utf-8").read().split("<style>")[1].split("</style>")[0]
pages = []
for country in ("UK", "Canada", "USA"):
    by = collections.defaultdict(list)
    for r in rows:
        if r[0] == country and r[2]: by[r[2]].append(r)
    for town, rs in by.items():
        if len(rs) < 15: continue
        path = "%s/%s.html" % (country.lower(), slug(town)); pages.append((path, country, town, len(rs)))
        os.makedirs(os.path.join(HERE, country.lower()), exist_ok=True)
        e = html.escape
        title = "%d employers in %s that sponsor work visas (%s, %s)" % (len(rs), town, country, TODAY[:4])
        import urllib.parse as _up
        def jl(r):
            n = re.sub(r"\b(limited|ltd|inc|llc|corp|corporation|plc|lp|llp)\.?$", "", r[1], flags=re.I).strip(); t = r[2].split(",")[0]; q = _up.quote
            L = [("Indeed", "https://uk.indeed.com/jobs?q=%s&l=%s" % (q(n), q(t))), ("Find a job", "https://findajob.dwp.gov.uk/search?q=" + q(n))] if country == "UK" else \
                [("Job Bank", "https://www.jobbank.gc.ca/jobsearch/jobsearch?searchstring=" + q(n)), ("Indeed", "https://ca.indeed.com/jobs?q=%s&l=%s" % (q(n), q(t)))] if country == "Canada" else \
                [("Indeed", "https://www.indeed.com/jobs?q=%s&l=%s" % (q(n), q(t))), ("LinkedIn", "https://www.linkedin.com/jobs/search/?keywords=" + q(n))]
            L.append(("Careers page", "https://www.google.com/search?q=" + q('"%s" %s careers jobs' % (n, t))))
            return " · ".join('<a href="%s" target="_blank" rel="nofollow noopener">%s</a>' % (e(u), a) for a, u in L)
        trs = "".join("<tr><td>%s</td><td>%s</td><td>%s</td><td style=\"font-size:12.5px;white-space:nowrap\">%s</td></tr>" % (e(r[1]), e(r[3]), e(r[4]), jl(r)) for r in sorted(rs, key=lambda r: r[1].lower()))
        open(os.path.join(HERE, path), "w", encoding="utf-8").write(
            '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>%s</title><meta name="description" content="Full list of %d employers in %s allowed to sponsor foreign workers, from official %s government data. Updated %s.">'
            '<link rel="canonical" href="%s/%s"><style>%s</style></head><body><header><h1>Visa sponsors in %s</h1><p>%d employers, official %s data, updated %s</p></header>'
            '<div class="box"><p><a href="../index.html">&larr; Search all employers</a></p><div class="signup"></div><div class="ad"></div><table><thead><tr><th>Employer</th><th>Route / Jobs</th><th>Status</th><th>Search their jobs</th></tr></thead><tbody>%s</tbody></table></div>'
            '<footer>Being on this list means the employer is licensed or recently approved to hire foreign workers; it is not a job offer or proof they are hiring now; the links search job sites for their current openings. We never charge for jobs or visas. <a href="../cv.html">Build your CV for these jobs</a>.</footer><script src="../site.js" defer></script></body></html>'
            % (e(title), len(rs), e(town), country, TODAY, SITE, path, CSS, e(town), len(rs), country, TODAY, trs))

# city directory page + sitemap
links = "".join('<li><a href="%s">%s</a> (%d)</li>' % (p, html.escape(t), n) for p, c, t, n in sorted(pages, key=lambda x: (x[1], -x[3])))
open(os.path.join(HERE, "cities.html"), "w", encoding="utf-8").write(
    '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Visa sponsors by city – UK, Canada and USA</title>'
    '<style>%s ul{columns:3;font-size:14px}</style></head><body><header><h1>Visa sponsors by city</h1></header><div class="box"><p><a href="index.html">&larr; Search</a></p><ul>%s</ul></div><script src="site.js" defer></script></body></html>' % (CSS, links))
urls = ["index.html", "jobs.html", "cv.html", "cities.html"] + [p for p, *_ in pages]
open(os.path.join(HERE, "sitemap.xml"), "w").write('<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + "".join("<url><loc>%s/%s</loc><lastmod>%s</lastmod></url>" % (SITE, u, TODAY) for u in urls) + "</urlset>")
print("city pages:", len(pages), "total rows after merge:", len(rows))



