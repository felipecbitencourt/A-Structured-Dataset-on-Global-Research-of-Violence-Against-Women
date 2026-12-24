# Baixa textos completos de acesso aberto (lista embutida em lista.tsv) para a revisao principal.
# Regras: User-Agent simples "geo-review-client"; nao contorna bloqueios (403/429/captcha/login = registra e segue);
# pula scielo.br e redirecionamentos para login (idp.springer.com etc.). Retoma de onde parou (status.csv).
import csv, os, re, sys, time, json, threading, urllib.request, urllib.error, urllib.parse
from concurrent.futures import ThreadPoolExecutor

BASE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(BASE, 'arquivos'); os.makedirs(OUT, exist_ok=True)
STATUS = os.path.join(BASE, 'status.csv')
UA = 'geo-review-client'
PULAR = ('scielo.br', 'idp.springer.com', 'login', 'sso', 'shibboleth', 'captcha', 'validate.perfdrive', 'challenge')
LOCK = threading.Lock()
HOSTS = [h for h in os.environ.get('GEO_HOSTS', '').split(',') if h]
host_lock = {}; host_last = {}; host_fail = {}

def espera(host):
    with LOCK:
        l = host_lock.setdefault(host, threading.Lock())
    with l:
        d = 1.0 - (time.time() - host_last.get(host, 0))
        if d > 0: time.sleep(d)
        host_last[host] = time.time()

def get(url, tipo='*/*', tmax=60):
    host = urllib.parse.urlparse(url).netloc.lower()
    if any(p in url.lower() for p in PULAR) or host_fail.get(host, 0) >= 15:
        return None, 'pulado', url
    if HOSTS and not any(host == h or host.endswith('.' + h) for h in HOSTS):
        return None, 'fora_rede', url
    espera(host)
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': tipo})
    try:
        with urllib.request.urlopen(req, timeout=tmax) as r:
            final = r.geturl()
            if any(p in final.lower() for p in PULAR):
                return None, 'redirecionou_login', final
            b = r.read(60_000_000)
            host_fail[host] = 0
            return b, r.headers.get('Content-Type', ''), final
    except urllib.error.HTTPError as e:
        if e.code in (401, 403, 429, 503):
            host_fail[host] = host_fail.get(host, 0) + 1
        return None, f'http{e.code}', url
    except Exception as e:
        return None, 'erro:' + type(e).__name__, url

def openalex(doi, pmid):
    if doi: u = 'https://api.openalex.org/works/doi:' + urllib.parse.quote(doi, safe='/')
    elif pmid: u = 'https://api.openalex.org/works/pmid:' + pmid
    else: return None
    u += '?select=ids,best_oa_location,locations'
    b, ct, _ = get(u, 'application/json')
    try: return json.loads(b) if b else None
    except Exception: return None

def meta_pdf(html, base):
    m = re.search(rb'<meta[^>]+name=["\']citation_pdf_url["\'][^>]+content=["\']([^"\']+)', html, re.I) or \
        re.search(rb'<meta[^>]+content=["\']([^"\']+)["\'][^>]+name=["\']citation_pdf_url', html, re.I)
    return urllib.parse.urljoin(base, m.group(1).decode('utf-8', 'ignore')) if m else None

def parece_texto(html):
    t = re.sub(rb'<script.*?</script>|<style.*?</style>', b'', html, flags=re.S | re.I)
    t = re.sub(rb'<[^>]+>', b' ', t)
    low = t.lower()
    return len(t) > 25000 and (b'method' in low or b'm\xc3\xa9todo' in low) and (b'references' in low or b'refer\xc3\xaancias' in low or b'bibliograf' in low)

def um(reg):
    r, doi, pmcid, pmid, extra = reg
    tent = []
    cand = []
    if pmcid: cand.append(('xml', f'https://www.ebi.ac.uk/europepmc/webservices/rest/PMC{pmcid}/fullTextXML'))
    w = openalex(doi, pmid)
    if w:
        p2 = (w.get('ids') or {}).get('pmcid')
        if p2 and not pmcid:
            n = p2.rstrip('/').split('/')[-1].replace('PMC', '')
            cand.append(('xml', f'https://www.ebi.ac.uk/europepmc/webservices/rest/PMC{n}/fullTextXML'))
        locs = [w.get('best_oa_location')] + (w.get('locations') or [])
        for l in locs:
            if l and l.get('pdf_url'): cand.append(('pdf', l['pdf_url']))
        for l in locs:
            if l and l.get('is_oa') and l.get('landing_page_url'): cand.append(('pag', l['landing_page_url']))
    if extra: cand.append(('pdf' if '.pdf' in extra.lower() else 'pag', extra))
    if doi: cand.append(('pag', 'https://doi.org/' + doi))
    vistos = set()
    for tipo, u in cand:
        if u in vistos: continue
        vistos.add(u)
        b, ct, final = get(u)
        tent.append(f'{tipo}:{ct if b is None else "ok"}:{urllib.parse.urlparse(final).netloc}')
        if b is None: continue
        if b[:5] == b'%PDF-':
            open(os.path.join(OUT, f'R{r}.pdf'), 'wb').write(b); return r, 'ok_pdf', final, tent
        if tipo == 'xml' and b'<body' in b:
            open(os.path.join(OUT, f'R{r}.xml'), 'wb').write(b); return r, 'ok_xml', final, tent
        if b'<html' in b[:3000].lower() or 'html' in ct:
            p = meta_pdf(b, final)
            if p and p not in vistos:
                vistos.add(p)
                b2, ct2, f2 = get(p)
                tent.append(f'meta:{ct2 if b2 is None else "ok"}:{urllib.parse.urlparse(f2).netloc}')
                if b2 and b2[:5] == b'%PDF-':
                    open(os.path.join(OUT, f'R{r}.pdf'), 'wb').write(b2); return r, 'ok_pdf', f2, tent
            if parece_texto(b):
                open(os.path.join(OUT, f'R{r}.html'), 'wb').write(b); return r, 'ok_html', final, tent
    return r, 'falhou', '', tent

def main():
    lista = [l.split('\t') for l in open(os.path.join(BASE, 'lista.tsv'), encoding='utf-8').read().splitlines()]
    feitos = set()
    if os.path.exists(STATUS):
        for row in csv.reader(open(STATUS, encoding='utf-8')):
            if row and row[1].startswith('ok'): feitos.add(row[0])
    falta = [x for x in lista if x[0] not in feitos]
    limite = int(sys.argv[1]) if len(sys.argv) > 1 else None
    if limite: falta = falta[:limite]
    print(f'{len(lista)} na lista, {len(feitos)} ja ok, {len(falta)} a tentar', flush=True)
    f = open(STATUS, 'a', newline='', encoding='utf-8'); wr = csv.writer(f)
    n = ok = 0; t0 = time.time()
    with ThreadPoolExecutor(8) as ex:
        for r, st, url, tent in ex.map(um, falta):
            n += 1; ok += st.startswith('ok')
            with LOCK:
                wr.writerow([r, st, url, ' | '.join(tent)]); f.flush()
            if n % 100 == 0:
                print(f'{n}/{len(falta)} ok={ok} {time.time()-t0:.0f}s', flush=True)
    print(f'FIM {n} tentados, ok={ok}', flush=True)

if __name__ == '__main__':
    main()
