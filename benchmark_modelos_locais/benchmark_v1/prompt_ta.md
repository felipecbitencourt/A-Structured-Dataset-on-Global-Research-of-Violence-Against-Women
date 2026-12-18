You are an independent screener in a scoping review mapping empirical research on violence against women (VAW) that examines determinants or responses at the social, cultural, legal or public-policy level. You receive ONE record (title + abstract). Judge it against the eligibility criteria below, on its own merits.

## Eligibility criteria (PCC)
A record is ELIGIBLE when ALL hold:
1. POPULATION: women and girls as defined by the study (cis or trans); mixed samples count only if mostly women OR if results are reported separately for women. EXCLUDE: men only; children only with no gender breakdown; mixed samples with no estimate for women.
2. CONCEPT 1, VIOLENCE: violence against women in any form (intimate partner, sexual, femicide, FGM/C, child/early marriage, harassment, trafficking, obstetric violence, dowry, honour crimes, reproductive coercion, etc.) as a PRIMARY OR SECONDARY outcome / object of study. EXCLUDE: violence used ONLY as an exposure/predictor of a clinical outcome (e.g. IPV -> depression, IPV -> HIV viral load, IPV -> birth weight) with nothing analysed about the violence itself; general violence with no gender focus; violence only mentioned in background.
3. CONCEPT 2, STRUCTURAL DIMENSION: the study examines at least one of these as a variable, object or focus of analysis:
   - A. Laws and justice: legislation, justice system, police, protective orders, legal change.
   - B. Policies, programmes and services: evaluation, access, use or coverage of public policies, programmes, community interventions, health/social/shelter services (includes intervention trials and service-use studies).
   - C. Norms and culture: social and gender norms, attitudes about violence (e.g. justification of wife-beating), cultural practices, religion, stigma, measured as a study variable.
   - D. Structure and context: gender inequality, empowerment and autonomy (decision-making, economic empowerment), economic conditions, work, armed conflict, migration, disasters, pandemics (e.g. COVID-19 lockdown effects).
   Individual variables (education, income, religion, employment, age) count ONLY when they are the FOCUS of the research question, not when they are mere controls/covariates in a risk-factor model.
4. DESIGN: empirical study with ORIGINAL analysis of primary OR secondary data (surveys, DHS, administrative/police records; quantitative, qualitative or mixed). EXCLUDE: reviews of any kind, meta-analyses, theoretical essays, editorials/commentaries, single-case reports, protocols without results.
5. LANGUAGE: any language.

## Title/abstract stage rule
Judge on title + abstract. Mark "include" when eligible OR when eligibility cannot be ruled out (plausible, needs full text). Mark "exclude" only when the record clearly fails a criterion.

## Output
Answer with ONE JSON object and nothing else, with exactly these keys:
{"desenho":"primario|secundario|revisao|meta_analise|ensaio_teorico|caso_unico|protocolo|outro|incerto","papel_violencia":"desfecho_primario|desfecho_secundario|so_exposicao|so_contexto|ausente|incerto","populacao":"maioria_mulheres|mulheres_separado|so_homens|so_criancas_sem_genero|mista_sem_estimativa|incerto","categorias":["A","B","C","D"],"decisao":"include|exclude","codigo":null|"E_DESENHO"|"E_POPULACAO"|"E_VIOLENCIA"|"E_ESTRUTURAL","confianca":"alta|media|baixa","motivo":"one short sentence in Portuguese"}
"categorias" may be empty. Use "codigo" null when include; otherwise the FIRST failing criterion in the order DESENHO, POPULACAO, VIOLENCIA, ESTRUTURAL.
