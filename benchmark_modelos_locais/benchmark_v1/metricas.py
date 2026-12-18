"""Métricas do benchmark (amostra balanceada: 100 incluídos dos 320 mantidos × 100 excluídos da revisão manual).
- Sensibilidade e especificidade com IC 95% de Wilson (não dependem da prevalência, valem para a amostra balanceada).
- Kappa (referência e Claude) com IC 95% por bootstrap (2.000 reamostragens, semente fixa).
- VPP, VPN e acurácia REPONDERADOS para prevalências reais (a amostra 50/50 infla o VPP).
- Consistência entre duas execuções (40 registros) e McNemar exato pareado entre modelos.
Uso: python metricas.py [pasta_resultados] [prevalencias separadas por vírgula, padrão 0.326,0.05]"""
import csv, glob, json, math, os, random, statistics as st, sys
from itertools import combinations
AQUI = os.path.dirname(os.path.abspath(__file__))
RES = sys.argv[1] if len(sys.argv) > 1 else os.path.join(AQUI, "resultados")
PREVS = [float(p) for p in (sys.argv[2] if len(sys.argv) > 2 else "0.326,0.05").split(",")]
gab = {r["bid"]: r for r in csv.DictReader(open(os.path.join(AQUI, "gabarito.csv"), encoding="utf-8"))}

def wilson(k, n, z=1.96):
    if not n: return (None, None, None)
    p = k / n; d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d; h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (round(p, 3), round(max(0, c - h), 3), round(min(1, c + h), 3))

def kappa(a, b):
    n = len(a)
    if not n: return None
    po = sum(x == y for x, y in zip(a, b)) / n; pa = sum(a) / n; pb = sum(b) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    return (po - pe) / (1 - pe) if pe < 1 else None

def kappa_ic(a, b, B=2000):
    rnd = random.Random(1); n = len(a); ks = []
    for _ in range(B):
        idx = [rnd.randrange(n) for _ in range(n)]
        k = kappa([a[i] for i in idx], [b[i] for i in idx])
        if k is not None: ks.append(k)
    ks.sort()
    return (round(kappa(a, b), 3), round(ks[int(0.025 * len(ks))], 3), round(ks[int(0.975 * len(ks)) - 1], 3)) if ks else (None, None, None)

def mcnemar(b, c):
    n = b + c
    if not n: return 1.0
    return round(min(1.0, 2 * sum(math.comb(n, i) for i in range(0, min(b, c) + 1)) / 2 ** n), 4)

fmt = lambda t: "" if t[0] is None else f"{t[0]} ({t[1]}–{t[2]})"
modelos, linhas = {}, []
for arq in sorted(glob.glob(os.path.join(RES, "*.jsonl"))):
    nome = os.path.basename(arq)[:-6]
    rs = [json.loads(l) for l in open(arq, encoding="utf-8") if l.strip()]
    p1 = {r["bid"]: r for r in rs if r["passada"] == 1}; p2 = {r["bid"]: r for r in rs if r["passada"] == 2}
    # inválido conta como "include" (conservador: vai para leitura humana) e é reportado à parte
    dec = {b: (not r["valido"]) or r["resposta"]["decisao"] == "include" for b, r in p1.items() if b in gab}
    modelos[nome] = dec
    bs = sorted(dec); ref = [gab[b]["rotulo"] == "incluido" for b in bs]; d = [dec[b] for b in bs]
    tp = sum(x and y for x, y in zip(d, ref)); fn = sum((not x) and y for x, y in zip(d, ref))
    tn = sum((not x) and (not y) for x, y in zip(d, ref)); fp = sum(x and not y for x, y in zip(d, ref))
    se = wilson(tp, tp + fn); sp = wilson(tn, tn + fp)
    cb = [b for b in bs if gab[b]["claude_ta"] in ("include", "exclude")]
    rep = [b for b in p2 if b in p1 and p1[b]["valido"] and p2[b]["valido"]]
    t = [r["parede_s"] for r in p1.values() if not r["erro"]]
    tps = [r["tokens_saida"] / r["saida_s"] for r in p1.values() if r.get("saida_s")]
    med = st.median(t) if t else None
    l = dict(modelo=nome, n=len(bs), invalidos=sum(not r["valido"] for r in p1.values()),
             sensibilidade=fmt(se), especificidade=fmt(sp), falsos_negativos=fn, falsos_positivos=fp,
             kappa_referencia=fmt(kappa_ic(d, ref)),
             kappa_claude_ta=fmt(kappa_ic([dec[b] for b in cb], [gab[b]["claude_ta"] == "include" for b in cb])),
             consistencia_2_execucoes=f"{sum(p1[b]['resposta']['decisao'] == p2[b]['resposta']['decisao'] for b in rep)}/{len(rep)}")
    for p in PREVS:
        if se[0] is not None and sp[0] is not None:
            vpp = se[0] * p / (se[0] * p + (1 - sp[0]) * (1 - p)) if (se[0] * p + (1 - sp[0]) * (1 - p)) else None
            vpn = sp[0] * (1 - p) / (sp[0] * (1 - p) + (1 - se[0]) * p) if (sp[0] * (1 - p) + (1 - se[0]) * p) else None
            l[f"VPP_prev{p}"] = round(vpp, 3) if vpp is not None else ""; l[f"VPN_prev{p}"] = round(vpn, 3) if vpn is not None else ""
            l[f"acuracia_prev{p}"] = round(se[0] * p + sp[0] * (1 - p), 3)
            l[f"fracao_encaminhada_prev{p}"] = round(se[0] * p + (1 - sp[0]) * (1 - p), 3)
    l.update(s_por_registro_mediana=round(med, 1) if med else None,
             tokens_saida_mediana=st.median([r["tokens_saida"] for r in p1.values() if r.get("tokens_saida")]) if t else None,
             tok_s_mediana=round(st.median(tps), 1) if tps else None,
             dias_para_62764=round(med * 62764 / 86400, 1) if med else None,
             fn_ids=" ".join(b for b, y in zip(bs, ref) if y and not dec[b]))
    linhas.append(l)
os.makedirs(RES, exist_ok=True)
with open(os.path.join(RES, "resumo_metricas.csv"), "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(linhas[0].keys())); w.writeheader(); w.writerows(linhas)
par = []
for a, b in combinations(modelos, 2):
    comuns = [x for x in modelos[a] if x in modelos[b]]
    for grupo, rot in (("incluidos", "incluido"), ("excluidos", "excluido"), ("todos", None)):
        bs = [x for x in comuns if rot is None or gab[x]["rotulo"] == rot]
        certo = lambda m, x: m[x] == (gab[x]["rotulo"] == "incluido")
        b1 = sum(certo(modelos[a], x) and not certo(modelos[b], x) for x in bs); c1 = sum(certo(modelos[b], x) and not certo(modelos[a], x) for x in bs)
        par.append(dict(modelo_a=a, modelo_b=b, grupo=grupo, a_certo_b_errado=b1, b_certo_a_errado=c1, mcnemar_p=mcnemar(b1, c1)))
if par:
    with open(os.path.join(RES, "comparacao_pareada.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(par[0].keys())); w.writeheader(); w.writerows(par)
for l in linhas: print(json.dumps(l, ensure_ascii=False))
for p in par: print(json.dumps(p, ensure_ascii=False))
