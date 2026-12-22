# Agente de Câmbio com RAG Normativo

Projeto da **Tezuka AI** — um agente de IA generativa que combina dados vivos de câmbio com consulta a um normativo regulatório, usando RAG com citação de fonte.

> **Demonstração sem custo:** abra `web/index.html` no navegador. Sem configuração, a página roda em **modo demonstração** (respostas simuladas, nenhuma IA conectada). O agente real exige credenciais próprias, veja [Usando o agente real](#usando-o-agente-real).

---

## O que faz

Assistente de Compliance/Tesouraria que responde:

1. **Cotações em tempo real** — via BrasilAPI (USD, EUR, GBP, JPY e mais 6 moedas)
2. **Dúvidas sobre o normativo** — RAG com citação de artigo + página sobre a Resolução BCB nº 277/2022
3. **Perguntas combinadas** — regra normativa + conversão de valor no mesmo turno

Princípios de projeto:
- **Cálculos sempre em código** (`Decimal`), nunca pelo LLM.
- **Sem evidência, sem resposta:** se o normativo não trata do assunto, o agente diz isso.
- **Texto revogado** (tachado no PDF original) só aparece rotulado como revogado.
- **Saída de tool/documento é dado, não instrução** (defesa contra prompt injection).

---

## Arquitetura

```
Front (web/index.html)
       │  POST /chat  (header x-secret)
       ▼
AWS Lambda "agente" ← Function URL
       │
       ├── Strands Agent (Claude Haiku via Amazon Bedrock)
       │       ├── listar_moedas
       │       ├── cotacao_na_data       → BrasilAPI
       │       ├── diferenca_cotacao
       │       ├── converter_valor       (Decimal, sem LLM)
       │       └── consultar_normativo   → RAG híbrido (BM25 + Titan, fusão RRF)
       │
       └── S3: index/latest/ (chunks, embeddings, BM25) · sessions/

AWS Lambda "ingestão" ← evento S3 (normativos/*.pdf)
       └── PDF → PyMuPDF → detecção de tachado → chunks → Titan → S3 index/latest/
```

**Stack:** Python 3.13 · Strands Agents · Amazon Bedrock (Claude Haiku + Titan Embeddings V2) · FastAPI · AWS Lambda + Function URL · S3 · CloudFormation

Detalhes e justificativas: [`docs/arquitetura.md`](docs/arquitetura.md), [`docs/SPEC.md`](docs/SPEC.md) e os registros de decisão em [`docs/decisoes.md`](docs/decisoes.md).

---

## Rodando localmente

**Pré-requisitos:** Python 3.13 e credenciais AWS com acesso ao Amazon Bedrock (Claude Haiku e Titan Embeddings V2 habilitados).

```bash
pip install -r requirements.txt
cp .env.example .env      # preencha AWS_PROFILE (ou as chaves) e a região
```

### 1. Obter o normativo

Baixe a Resolução BCB nº 277/2022 em PDF no portal do Banco Central (Busca de Normativos) e salve como `data/Normativo_BC.pdf`. O PDF **não** é versionado neste repositório.

> O pipeline de ingestão espera o PDF no formato do portal, em que o texto revogado aparece tachado e em vermelho. Veja [`docs/normativo_analise.md`](docs/normativo_analise.md).

### 2. Gerar o índice

```bash
python -m ingestao.ingest --pdf data/Normativo_BC.pdf --out data/index
```

### 3. Subir a API local

```bash
uvicorn api.app:app --reload --port 8000
```

```bash
curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"session_id": "teste-1", "mensagem": "Qual é a cotação do dólar na última data disponível?"}'
```

### 4. Testes

```bash
pytest tests/unit/ -v            # testes unitários (sem AWS, sem rede)
python tests/eval/run_eval.py    # golden set de 15 casos; chama o Bedrock e tem custo
```

---

## Usando o agente real no front

O front não traz endpoint nem segredo: o repositório é público.

1. Faça o deploy da infraestrutura em sua conta ([`docs/deploy.md`](docs/deploy.md)).
2. Copie `web/config.example.js` para `web/config.js` e preencha `endpoint` e `secret`.
3. Abra `web/index.html`. O `config.js` está no `.gitignore` e **nunca deve ser commitado**.

---

## Estrutura

```
agente/      agent.py · brasilapi_client.py · guardrails.py · memory.py · prompts.py · tools/
ingestao/    ingest.py · chunker.py · detector.py (tachado) · lambda_handler.py
api/         app.py (FastAPI local) · lambda_handler.py (Function URL)
web/         index.html (modo demo ou agente real) · config.example.js
infra/       templates CloudFormation (bucket, ingestão, agente)
tests/       unit/ · eval/ (golden set) · fixtures/brasilapi/ (respostas reais gravadas)
docs/        SPEC · arquitetura · decisoes (ADRs) · deploy · análises da BrasilAPI e do normativo
```

---

## Variáveis de ambiente

Veja `.env.example`. Principais:

| Variável | Uso |
|---|---|
| `AWS_PROFILE` / `AWS_REGION` | Credenciais e região do Bedrock |
| `BEDROCK_MODEL_ID` | Modelo (perfil de inferência do Claude Haiku) |
| `BEDROCK_EMBED_MODEL_ID` | `amazon.titan-embed-text-v2:0` |
| `INDEX_SOURCE` | `local` (desenvolvimento) ou `s3` |
| `RAG_MIN_SCORE` | Limiar de abstenção do RAG (calibrado em `0.20`) |
| `API_SHARED_SECRET` | Segredo do header `x-secret` (apenas no deploy) |

---

## Qualidade e avaliação

O golden set (`tests/eval/golden_set.json`) cobre 15 casos: cotação direta e histórica, fim de semana/feriado, consulta normativa (artigo, anexo, revogado), perguntas combinadas, fora de escopo e follow-up de sessão. Cada mudança de prompt, modelo ou índice deve ser acompanhada do relatório do eval.

## Custo

Ordem de grandeza para desenvolver e testar: **poucos dólares** (Bedrock por token; Lambda e S3 dentro do free tier). Não há custo fixo: nada de OpenSearch, NAT Gateway ou banco gerenciado.

## Licença

[MIT](LICENSE) © Tezuka AI
