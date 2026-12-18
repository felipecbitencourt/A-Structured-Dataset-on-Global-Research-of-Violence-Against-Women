# Benchmark inicial de modelos locais (Ollama), 18/12/2026

Amostra (pedido de felipe, ampliada para 200): 200 registros com resumo, semente 20261218.
- 100 sorteados dos 320 mantidos na revisão dos 580 com os critérios novos (revisao_580/revisao_580_final.csv, situacao = mantem) → rotulo "incluido".
- 100 sorteados dos excluídos da revisão manual que a releitura com os critérios novos confirmou (revisao_excluidos/situacao_final_excluidos.csv, grupo_final = excluido, 2014 em diante, com resumo) → rotulo "excluido" (85 excluídos em título/resumo, 15 em texto completo).
- 40 deles (20 + 20) rodam duas vezes para medir consistência.
- gabarito.csv traz o rótulo e a decisão do Claude em título/resumo (claude_ta). O arquivo que vai para o modelo (amostra_entrada.jsonl) não tem rótulo.

Arquivos: prompt_ta.md (mesmos critérios do Claude, etapa título/resumo), benchmark_ollama.py (só biblioteca padrão), metricas.py.

Como rodar no PC (na pasta deste arquivo):
1. python benchmark_ollama.py --listar
2. python benchmark_ollama.py --modelos "gpt-oss:20b=low" --limite 3   (teste rápido)
3. python benchmark_ollama.py --modelos "gpt-oss:20b=low,gpt-oss:20b=medium,gpt-oss:120b=low"   (mais rápido primeiro, 120b por último)
4. python metricas.py

Configuração fixa: temperatura 0, seed 42, num_ctx 8192, um registro por chamada, saída em JSON com esquema. Cada chamada guarda tempo, tokens de entrada e saída, tamanho do raciocínio e a resposta. maquina.json guarda versão do Ollama, GPU e RAM; cada modelo tem um .meta.json com digest e quanto ficou na GPU. Retoma de onde parou se for interrompido.

Ressalvas: os 50 incluídos já passaram pelo Claude (título/resumo e texto completo) e os 50 excluídos foram confirmados por releitura do Claude, então a referência não é independente do Claude. A sensibilidade aqui é contra a inclusão final, que é mais exigente que a etapa de título/resumo.

## Métricas a reportar (ponto estatístico)
- A amostra é balanceada (50% incluídos), então sensibilidade e especificidade valem direto: IC 95% de Wilson. Com 100 incluídos, uma sensibilidade observada de 0,95 tem IC ~0,89–0,98; com 50 seria ~0,84–0,98.
- VPP, VPN, acurácia e fração encaminhada dependem da prevalência: o metricas.py reponderá para 0,326 (referência 2014+, 828/2.540) e 0,05 (ordem de grandeza esperada na busca nova de ~62 mil). Não reportar a acurácia crua da amostra 50/50.
- Kappa (contra a referência e contra o Claude) com IC por bootstrap; lembrar que o kappa também depende da prevalência, então ele serve para comparar modelos na mesma amostra, não para comparar com estudos de outras prevalências.
- Comparação entre modelos: McNemar exato pareado (mesmos registros), separado em incluídos e excluídos.
- Inválido (JSON quebrado) conta como "include" (vai para leitura humana) e é reportado à parte.
