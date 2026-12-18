"""Benchmark de modelos locais (Ollama) como segundo revisor na triagem de título/resumo.
Só usa a biblioteca padrão do Python. Um registro por chamada. Retoma de onde parou.

Uso:
  python benchmark_ollama.py --listar
  python benchmark_ollama.py --modelos "gpt-oss:20b=low,gemma4:26b,gpt-oss:120b=low"

Cada modelo pode ter um modo de raciocínio depois de "=":
  low | medium | high  (gpt-oss)      on | off  (Qwen, Gemma e outros)      sem "=": padrão do modelo
"""
import argparse, json, os, platform, re, subprocess, sys, time, urllib.request
from datetime import datetime, timezone

AQUI = os.path.dirname(os.path.abspath(__file__))
HOST = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
if not HOST.startswith("http"):
    HOST = "http://" + HOST

SCHEMA = {
    "type": "object",
    "properties": {
        "desenho": {"type": "string", "enum": ["primario", "secundario", "revisao", "meta_analise", "ensaio_teorico", "caso_unico", "protocolo", "outro", "incerto"]},
        "papel_violencia": {"type": "string", "enum": ["desfecho_primario", "desfecho_secundario", "so_exposicao", "so_contexto", "ausente", "incerto"]},
        "populacao": {"type": "string", "enum": ["maioria_mulheres", "mulheres_separado", "so_homens", "so_criancas_sem_genero", "mista_sem_estimativa", "incerto"]},
        "categorias": {"type": "array", "items": {"type": "string", "enum": ["A", "B", "C", "D"]}},
        "decisao": {"type": "string", "enum": ["include", "exclude"]},
        "codigo": {"type": ["string", "null"], "enum": ["E_DESENHO", "E_POPULACAO", "E_VIOLENCIA", "E_ESTRUTURAL", None]},
        "confianca": {"type": "string", "enum": ["alta", "media", "baixa"]},
        "motivo": {"type": "string"},
    },
    "required": ["desenho", "papel_violencia", "populacao", "categorias", "decisao", "codigo", "confianca", "motivo"],
}


def api(caminho, dados=None, timeout=1800):
    req = urllib.request.Request(HOST + caminho, data=None if dados is None else json.dumps(dados).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="GET" if dados is None else "POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def cmd(args):
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=30).stdout.strip()
    except Exception as e:
        return f"indisponivel: {e}"


def maquina():
    info = dict(quando=datetime.now(timezone.utc).isoformat(), so=platform.platform(), python=sys.version.split()[0],
                cpu=os.environ.get("PROCESSOR_IDENTIFIER", platform.processor()), host_ollama=HOST)
    try:
        info["ollama_versao"] = api("/api/version")["version"]
    except Exception as e:
        info["ollama_versao"] = f"erro: {e}"
    info["gpu"] = cmd(["nvidia-smi", "--query-gpu=name,memory.total,driver_version,pcie.link.gen.current,pcie.link.width.current", "--format=csv,noheader"])
    if os.name == "nt":
        info["ram"] = cmd(["powershell", "-NoProfile", "-Command",
                           "Get-CimInstance Win32_PhysicalMemory | Select-Object Capacity,Speed,ConfiguredClockSpeed,PartNumber | ConvertTo-Json -Compress"])
    return info


def instalados():
    return {m["name"]: m for m in api("/api/tags").get("models", [])}


def parse_modelo(spec):
    nome, _, modo = spec.strip().partition("=")
    return nome.strip(), (modo.strip() or None)


def think_param(modo):
    if modo is None:
        return None
    if modo in ("low", "medium", "high"):
        return modo
    return {"on": True, "off": False}[modo]


def extrair_json(txt):
    try:
        return json.loads(txt)
    except Exception:
        m = re.search(r"\{.*\}", txt or "", re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except Exception:
                return None
    return None


def valido(d):
    return isinstance(d, dict) and d.get("decisao") in ("include", "exclude")


def mensagem(reg):
    return (f"Title: {reg['titulo']}\nYear: {reg.get('ano','')}\nJournal: {reg.get('revista','')}\n\nAbstract: {reg['resumo']}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--listar", action="store_true", help="mostra os modelos instalados e a máquina, e sai")
    ap.add_argument("--modelos", default="")
    ap.add_argument("--amostra", default=os.path.join(AQUI, "amostra_entrada.jsonl"))
    ap.add_argument("--prompt", default=os.path.join(AQUI, "prompt_ta.md"))
    ap.add_argument("--saida", default=os.path.join(AQUI, "resultados"))
    ap.add_argument("--num_ctx", type=int, default=8192)
    ap.add_argument("--num_predict", type=int, default=6144)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--limite", type=int, default=0, help="só os N primeiros registros (teste rápido)")
    ap.add_argument("--sem_repeticao", action="store_true")
    a = ap.parse_args()

    os.makedirs(a.saida, exist_ok=True)
    maq = maquina()
    inst = instalados()
    if a.listar or not a.modelos:
        print(json.dumps(maq, ensure_ascii=False, indent=1))
        for n, m in inst.items():
            d = m.get("details", {})
            print(f"{n:40s} {m.get('size',0)/1e9:6.1f} GB  {d.get('parameter_size','')} {d.get('quantization_level','')}  {m.get('digest','')[:12]}")
        return
    with open(os.path.join(a.saida, "maquina.json"), "w", encoding="utf-8") as f:
        json.dump(maq, f, ensure_ascii=False, indent=1)

    sistema = open(a.prompt, encoding="utf-8").read()
    regs = [json.loads(l) for l in open(a.amostra, encoding="utf-8") if l.strip()]
    if a.limite:
        regs = regs[: a.limite]
    tarefas = [(r, 1) for r in regs] + ([] if a.sem_repeticao else [(r, 2) for r in regs if r.get("repetir")])

    for spec in [s for s in a.modelos.split(",") if s.strip()]:
        nome, modo = parse_modelo(spec)
        if nome not in inst:
            print(f"[pulado] {nome} não está instalado")
            continue
        rotulo = f"{nome}={modo}" if modo else nome
        arq = os.path.join(a.saida, re.sub(r"[^A-Za-z0-9._=-]", "_", rotulo) + ".jsonl")
        feitos = set()
        if os.path.exists(arq):
            for l in open(arq, encoding="utf-8"):
                try:
                    d = json.loads(l); feitos.add((d["bid"], d["passada"]))
                except Exception:
                    pass
        meta = dict(modelo=nome, modo=modo, digest=inst[nome].get("digest"), tamanho_gb=round(inst[nome].get("size", 0) / 1e9, 2),
                    detalhes=inst[nome].get("details"), num_ctx=a.num_ctx, num_predict=a.num_predict, seed=a.seed, temperatura=0)
        print(f"\n=== {rotulo}  ({len(tarefas) - len(feitos)} chamadas a fazer)")
        t0 = time.time()
        r0 = api("/api/generate", {"model": nome, "prompt": "", "keep_alive": "60m",
                                   "options": {"num_ctx": a.num_ctx}})  # carrega o modelo
        meta["carga_s"] = round(time.time() - t0, 1)
        try:
            meta["ps"] = [p for p in api("/api/ps").get("models", []) if p.get("name") == nome]
        except Exception:
            pass
        with open(arq.replace(".jsonl", ".meta.json"), "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=1)
        print(f"carregado em {meta['carga_s']} s; na GPU: {[(p.get('size_vram',0)/1e9, p.get('size',0)/1e9) for p in meta.get('ps',[])]} GB (vram, total)")

        with open(arq, "a", encoding="utf-8") as fo:
            for i, (reg, passada) in enumerate(tarefas, 1):
                if (reg["bid"], passada) in feitos:
                    continue
                corpo = {"model": nome, "stream": False, "keep_alive": "60m", "format": SCHEMA,
                         "messages": [{"role": "system", "content": sistema}, {"role": "user", "content": mensagem(reg)}],
                         "options": {"temperature": 0, "seed": a.seed, "num_ctx": a.num_ctx, "num_predict": a.num_predict}}
                tp = think_param(modo)
                if tp is not None:
                    corpo["think"] = tp
                t = time.time(); erro = None; r = {}
                try:
                    r = api("/api/chat", corpo)
                except Exception as e:
                    erro = str(e)
                parede = time.time() - t
                msg = r.get("message", {}) if r else {}
                d = extrair_json(msg.get("content", ""))
                linha = dict(bid=reg["bid"], passada=passada, modelo=nome, modo=modo, parede_s=round(parede, 2),
                             valido=valido(d), resposta=d if valido(d) else None, bruto=None if valido(d) else (msg.get("content") or "")[:2000],
                             pensamento_chars=len(msg.get("thinking") or ""), erro=erro,
                             tokens_entrada=r.get("prompt_eval_count"), tokens_saida=r.get("eval_count"),
                             entrada_s=(r.get("prompt_eval_duration") or 0) / 1e9, saida_s=(r.get("eval_duration") or 0) / 1e9,
                             carga_s=(r.get("load_duration") or 0) / 1e9, total_s=(r.get("total_duration") or 0) / 1e9,
                             fim=r.get("done_reason"))
                fo.write(json.dumps(linha, ensure_ascii=False) + "\n"); fo.flush()
                tps = (linha["tokens_saida"] or 0) / linha["saida_s"] if linha["saida_s"] else 0
                print(f"{i:3d}/{len(tarefas)} {reg['bid']} p{passada} {('-' if not d else d.get('decisao','?')):8s} {parede:6.1f}s  saída {linha['tokens_saida']} tok  {tps:5.1f} tok/s  {'ERRO '+erro if erro else ''}")
        api("/api/generate", {"model": nome, "prompt": "", "keep_alive": 0})  # libera a memória antes do próximo


if __name__ == "__main__":
    main()
