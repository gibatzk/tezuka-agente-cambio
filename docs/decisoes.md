# Registro de Decisões de Arquitetura

## O que é um RDA (Registro de Decisão de Arquitetura)?

Um RDA documenta uma decisão técnica importante tomada durante o desenvolvimento do projeto.
Cada registro responde três perguntas:

- **O que foi escolhido?** — a decisão em si
- **Por que foi escolhido?** — a justificativa técnica
- **O que foi descartado e por quê?** — as alternativas consideradas e os motivos de rejeição

O objetivo é deixar claro o **processo de pensamento** por trás de cada escolha,
para que qualquer pessoa que leia o projeto entenda não só o que foi feito,
mas **por que** foi feito daquele jeito — e não de outro.

---

## RDA-01 — Agente em código (Python), front apenas como canal

**Escolha:** toda a lógica (agente, tools, RAG, memória) em Python;
o front só encaminha mensagens via HTTP para o backend.

**Por que:** o projeto precisa rodar de um clone limpo e ter testes automatizados —
impossível se a orquestração vivesse em uma plataforma low-code. Mantém versionamento,
testes e avaliação reprodutíveis.

**Descartado:** orquestração generativa de plataforma low-code chamando cada tool como ação
(framework de agente é caixa-preta; difícil controlar tachado, citação e limite de iterações).
---

## RDA-02 — Framework de agente: Strands Agents

**Escolha:** Strands Agents (framework open source da AWS).

**Por que:** loop de agente pronto e enxuto; ferramentas (tools) definidas com `@tool`
e schema gerado automaticamente a partir do código Python;
gerenciadores de conversa (janela deslizante) e de sessão (arquivo/S3) já incluídos;
OpenTelemetry nativo para observabilidade; integração direta com Bedrock e Lambda.

**Descartado:**
- **LangGraph** — mais poderoso, mas exige muito mais código de grafo/estado para um caso simples
- **LlamaIndex** — forte em RAG, mas o agente é mais complexo de configurar
- **OpenAI Agents SDK** — acoplado à OpenAI, fora do requisito AWS/Bedrock
- **Bedrock Agents gerenciado** — pouca transparência, lento para iterar, difícil rodar localmente

---

## RDA-03 — Modelo de linguagem: Claude Haiku via Amazon Bedrock

**Escolha:** Claude Haiku com temperatura 0 (respostas determinísticas).

**Por que:**
- **Custo:** ~US$ 0,01 por pergunta
- **Velocidade:** baixa latência (2–3 ciclos em poucos segundos)
- **Privacidade:** dados ficam na conta AWS, sem uso para treino pelo provedor
- **Qualidade:** tool calling confiável com múltiplas ferramentas e argumentos tipados em PT-BR

Sonnet foi usado apenas como **baseline de comparação** no eval para mostrar o trade-off qualidade × custo.

**Descartado:**
- **LLM local (Ollama)** — tool calling inferior em PT-BR e exigiria GPU ou download grande
- **GPT-4o-mini** — tecnicamente viável, mas adiciona um segundo provedor e uma segunda credencial

---

## RDA-04 — Busca no normativo: índice em arquivo + busca híbrida, sem banco vetorial gerenciado

**Escolha:** índice salvo em arquivos simples (`chunks.json` + `embeddings.npy` + `bm25.pkl`)
com busca combinando BM25 (palavras exatas) + embeddings semânticos, fundidos por RRF.

**Por que:**
- O normativo tem ~500 trechos (chunks) — uma busca por força bruta com NumPy leva menos de 5ms
- **BM25 captura o que embeddings erram** em texto jurídico: números ("US$ 10.000"),
  códigos de finalidade ("32999"), referências a artigos ("art. 49")
- Índice é reproduzível: a ingestão local gera `data/index/` a partir do PDF
- Custo zero (sem banco de dados externo)

**Embeddings:** Amazon Titan Text V2 (multilíngue, barato, mesma credencial do modelo).

**Descartado:**
- **OpenSearch Serverless** — custo fixo mensal independente de uso
- **Bedrock Knowledge Bases** — parser próprio não detecta cor/tachado → não distingue texto revogado
- **pgvector / Chroma / FAISS** — infraestrutura ou dependência extra sem ganho nesse volume
- **Reranker (Cohere)** — corpus pequeno e busca híbrida já resolveu 15/15 no eval; latência/custo sem ganho medido

---

## RDA-05 — Detecção de texto revogado: cor vermelha como sinal principal, traço como confirmação

**Escolha:** um trecho é marcado como revogado se o span PDF tiver cor vermelha (0xff0000).
O traço horizontal serve apenas como confirmação secundária.

**Evidência medida no PDF:**
- 962 de 962 spans vermelhos têm traço → cor vermelha é 100% confiável
- 43 spans pretos aparecem "com traço" mas são sublinhados de hiperlinks → falso positivo se usar só o traço

**Por que importa:** trechos revogados ficam **fora do índice de busca** para não contaminar respostas.
São armazenados separadamente e só aparecem quando o usuário pergunta explicitamente pelo histórico,
sempre rotulados como **[REVOGADO]**.

**Descartado:**
- **Visão multimodal (ler o PDF como imagem)** — caro, lento, sem ganho dado que a cor é 100% confiável
- **Usar só o traço** — 43 falsos positivos com links quebrariam trechos vigentes

---

## RDA-06 — Divisão em trechos (chunking): por dispositivo jurídico, não por tamanho fixo

**Escolha:** cada artigo vira um trecho. Artigos longos são divididos por parágrafo,
repetindo o caput como contexto. Anexos viram um trecho por tabela.

**Por que:** mantém a unidade jurídica citável — artigo, parágrafo, inciso, página.
A citação na resposta (`Res. BCB 277, art. 49 — p. 9`) só funciona se o trecho respeitar essa fronteira.

**Descartado:** divisão por número fixo de tokens com sobreposição (overlap)
— corta incisos no meio e quebra a referência ao artigo.

---

## RDA-07 — Ferramenta extra: `converter_valor` com cálculo em código

**Escolha:** criar uma ferramenta dedicada para converter valores entre moedas usando `Decimal` (precisão exata).

**Por que:** o projeto proíbe que o modelo de linguagem faça cálculos numéricos.
Sem essa ferramenta, o agente teria que estimar o resultado — o que é incorreto para um sistema financeiro.
A ferramenta busca a cotação PTAX e multiplica/divide em código Python, nunca pelo LLM.

---

## RDA-08 — Comportamento quando a data não tem cotação disponível

**Escolha:** a API retorna silenciosamente a cotação do dia útil anterior quando a data pedida
é fim de semana ou feriado. A ferramenta expõe os campos `data_solicitada`, `data_efetiva` e `data_ajustada`,
e o agente **sempre avisa o usuário** quando a data foi ajustada.

**Por que:** sem o aviso, o usuário pode achar que está recebendo a cotação do dia que pediu
quando na verdade está recebendo de um dia diferente — erro grave em contexto financeiro.

---

## RDA-09 — Memória: janela deslizante de 20 mensagens, sessão de 24 horas

**Escolha:** manter as últimas 20 mensagens na memória da conversa.
Sessão expira em 24 horas. Sem memória entre sessões diferentes.

**Por que:** suficiente para follow-ups naturais ("e o euro nessa mesma data?").
Sessões de Compliance são curtas. Sem memória entre sessões por privacidade.

**Descartado:** sumarização automática de mensagens antigas — complexidade desnecessária para o caso de uso.

---

## RDA-10 — Exposição do agente: Function URL, sem API Gateway

**Escolha:** Lambda com Function URL (URL direta para a função, sem intermediário).

**Por que:** o **API Gateway HTTP tem um limite fixo de 29 segundos de timeout**.
O eval mostrou que perguntas combinadas (normativo + cotação) chegam a 23,6 segundos.
Com cold start de Lambda (~1–3s), esse mesmo caso poderia facilmente ultrapassar 29s e falhar.
A Function URL permite até **15 minutos de timeout**, sem risco.
Custo zero adicional.

**Descartado:** API Gateway — timeout de 29s é incompatível com queries complexas medidas no eval.

---

## RDA-11 — Ingestão automática do normativo: segunda Lambda disparada por evento S3

**Escolha:** uma segunda Lambda (`ingestao-normativo`) é acionada automaticamente
quando um PDF é adicionado ou substituído na pasta `normativos/` do bucket S3.
Ela gera e publica o índice versionado sem necessidade de novo deploy do código.

**Por que:** a Resolução BCB 277 já teve emendas em 2023, 2025 e 2026.
Atualizar a norma precisa ser simples: equipe de Compliance sobe o PDF, índice é atualizado automaticamente.
O mesmo código roda localmente (`python -m ingestao.ingest`) para o zip funcionar sem AWS.

**Descartado:**
- **Ingestão manual + índice no pacote** — exige novo deploy a cada mudança da norma
- **Bedrock Knowledge Bases com sync de S3** — perde a detecção de texto tachado
- **Step Functions** — orquestração desnecessária para um único passo

---

## RDA-12 — Interface de demonstração: HTML estático com modo demo

**Escolha:** arquivo HTML standalone (`web/index.html`). Sem endpoint configurado, responde com
exemplos simulados (sem IA). Com `config.js` local, chama a Lambda via `fetch` com o cabeçalho `x-secret`.

**Por que:** zero infraestrutura extra, e o repositório público não expõe endpoint nem segredo —
o custo de IA só existe quando o dono da conta aponta o front para a própria Lambda.

**Descartado:**
- **Endpoint público no repositório** — qualquer pessoa gastaria o crédito do dono
- **S3 static website** — a conta AWS tem bloqueio de acesso público ativo no bucket;
  exigiria um segundo bucket ou CloudFront, sem ganho para a demo
---

## RDA-13 — Sessão em arquivo /tmp na Lambda (em vez de S3)

**Escolha:** `SESSION_BACKEND=file` com `SESSION_DIR=/tmp/sessions` na Lambda de produção.

**Por que:** o `S3SessionManager` do Strands 1.65.0 levantava erro de cross-region
(Lambda em us-east-2, bucket em us-east-1). Arquivo em `/tmp` resolve sem latência de S3
e é suficiente para a demo (sessão vive enquanto o container está ativo).

**Limitação conhecida:** a sessão se perde quando o container Lambda é reciclado.
Aceitável para demo; para produção, trocar para `SESSION_BACKEND=s3` com IAM configurado.

---

## RDA-14 — IAM: ARN do inference profile com Account ID explícito

**Descoberta em deploy:** a permissão `bedrock:InvokeModelWithResponseStream`
para perfis cross-region (prefixo `us.*`) exige o ARN **com** o Account ID,
não o ARN genérico sem ele.

**Correção:** a policy do CloudFormation lista explicitamente o ARN completo
(`arn:aws:bedrock:REGIÃO:CONTA:inference-profile/...`) mais os foundation models
nas 3 regiões do perfil (us-east-1, us-east-2, us-west-2).

**Por que importa:** a mensagem de erro `AccessDeniedException` retorna o ARN exato esperado —
ler o erro com atenção foi suficiente para identificar e corrigir o problema.
A documentação AWS é ambígua sobre esse ponto.

---

## Limitações conhecidas do projeto

- **Uma única norma:** perguntas sobre outras normas (IOF, Circulares do BCB) são recusadas educadamente.
- **Parser por regex:** layouts muito atípicos nos anexos podem gerar trechos imperfeitos.
- **Sem controle de vigência por data:** todas as emendas já estão vigentes em nov/2026;
  o metadado existe, mas a query "qual era a regra em 2024?" não é suportada no MVP.
- **Sem cache de cotações:** falha na BrasilAPI → agente informa indisponibilidade (sem fallback).
- **Cotações anteriores a 1994:** podem não estar em reais (aviso emitido, sem conversão histórica).

---

## Números do eval — base para as calibrações (17/11/2026)

- **top-k (trechos retornados):** 5 — corpus pequeno torna 3–8 equivalentes em qualidade
- **Limiar de abstenção (RAG_MIN_SCORE):** começou em 0,35 → calibrado para **0,20**
  após medir que Titan + texto jurídico PT-BR produz similaridade cosseno máxima de ~0,30 para queries válidas.
  Abaixo de 0,20 = genuinamente fora do escopo.
- **Resultado final:** golden set **15/15 (100%)** com Claude Haiku — 5 tipos de pergunta
  (cotação, normativo, combinada, fora-de-escopo, ambiguidade)

---

## O que faria com mais tempo

- Reranker (Cohere Rerank no Bedrock) se o eval mostrasse ganho acima de 95%
- Sumarização de memória para conversas longas
- Cache de cotações com DynamoDB + TTL
- Controle de vigência por data ("qual era a regra em 2024?")
- Extração de tabelas dos anexos com `find_tables` do PyMuPDF
- Tracing completo com AWS X-Ray
- CI rodando o eval a cada mudança de prompt
