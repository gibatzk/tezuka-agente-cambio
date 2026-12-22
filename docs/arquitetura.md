# Arquitetura

## 1. Visão geral (consulta online + ingestão offline)

```mermaid
flowchart TB
    subgraph Canal["Canais"]
        U[Usuário Compliance/Tesouraria]
        HTML[web/index.html — interface local<br/>chama Lambda via fetch + x-secret]
        CLI[CLI / FastAPI local]
    end

    subgraph AWS["AWS (us-east-2 Lambda · us-east-1 S3)"]
        FURL[Lambda Function URL<br/>x-secret header]
        subgraph LBD["Lambda Python — núcleo do agente"]
            AG["Agente Strands<br/>Claude Haiku (Bedrock), temp 0<br/>Guardrails: escopo · ≤8 tools/turno · abstenção · anti-injection"]
            MEM["Memória curto prazo<br/>SlidingWindow 20 msgs + session_id"]
            T1[T01 listar_moedas]
            T2[T02 cotacao_na_data]
            T3[T03 diferenca_cotacao<br/>2× T02]
            T5[T05 converter_valor<br/>Decimal, usa T02]
            T4[T04 consultar_normativo]
            CLIENT["Cliente BrasilAPI<br/>normalização · timeout · retry/backoff · erro estruturado"]
            RET["Retriever híbrido<br/>atalho art./anexo · BM25 + denso (RRF) · top-5<br/>filtro status=vigente · limiar de abstenção"]
            IDX[("Índice em arquivo<br/>chunks.json · embeddings.npy<br/>revogados.json")]
        end
        SESS[("/tmp/sessions<br/>sessão em arquivo<br/>(container da Lambda)")]
        BR[Amazon Bedrock<br/>Claude Haiku · Titan Embeddings V2]
        CW[CloudWatch Logs<br/>tools · tokens · latência]
    end

    API[BrasilAPI /cambio/v1]

    U --> HTML --> FURL --> AG
    U --> CLI --> AG
    AG <--> MEM
    MEM <--> SESS
    AG --> T1 & T2 & T3 & T5 & T4
    T1 & T2 --> CLIENT --> API
    T3 --> T2
    T5 --> T2
    T4 --> RET --> IDX
    RET -. embedding da pergunta .-> BR
    AG <-. LLM .-> BR
    AG -. logs/traces .-> CW
```

## 2. Ingestão (script separado — local ou Lambda disparada por evento S3)

```mermaid
flowchart LR
    PDF[Normativo_BC.pdf] --> EX["Extração por span<br/>PyMuPDF: texto, cor, bbox<br/>+ linhas horizontais"]
    EX --> DT{"Detector de tachado<br/>cor vermelha (primário)<br/>+ traço (confirmação)"}
    DT -->|vigente| CL[Limpeza<br/>rodapé, URLs, tokens quebrados]
    DT -->|revogado| CLR[Limpeza]
    CL --> PS["Parser de dispositivos<br/>Título > Cap. > Art. > § > inciso > alínea<br/>+ notas de alteração (vigência, norma)"]
    CLR --> PS
    PS --> CHV["Chunks vigentes<br/>1 por artigo (split por §)<br/>anexos: linhas Finalidade — Código"]
    PS --> CHR["Revogados por dispositivo<br/>ligados ao substituto"]
    CHV --> EMB[Titan Embeddings V2<br/>só texto vigente]
    EMB --> OUT[("data/index/ (local) ou S3 index/v{N}/<br/>chunks.json · embeddings.npy<br/>manifest.json")]
    CHR --> OUT2[("revogados.json")]
    OUT --> LT["S3 index/latest.json<br/>(troca atômica após validação)"]
```

## 3. Sequência — pergunta combinada com memória

```mermaid
sequenceDiagram
    actor U as Usuário
    participant A as Agente (Strands)
    participant N as T04 consultar_normativo
    participant C as T05 converter_valor
    participant B as BrasilAPI
    U->>A: "Qual o limite de transferência unilateral no eFX? Converta US$ 10.000 em reais pela cotação de 15/10/2025"
    A->>N: pergunta="limite transferência unilateral eFX"
    N-->>A: Art. 49, II — US$ 10.000 (p. 9, vigente)
    A->>C: valor=10000, USD→BRL, data=2025-10-15
    C->>B: GET /cotacao/USD/2025-10-15
    B-->>C: PTAX venda 5,4464
    C-->>A: R$ 54.464,00 (data_efetiva 2025-10-15)
    A-->>U: Resposta + citação (art. 49, II, p. 9) + valor + data/boletim
    U->>A: "E em relação ao euro?"
    Note over A: memória (janela) traz valor, data e contexto
    A->>C: valor=10000, EUR→BRL, data=2025-10-15
    C->>B: GET /cotacao/EUR/2025-10-15
    C-->>A: resultado
    A-->>U: Resposta sem o usuário repetir o contexto
```

## 4. Ambientes

| | Local | AWS (demonstração) |
|---|---|---|
| Entrada | CLI / FastAPI | web/index.html → Function URL |
| Agente | mesmo código | mesmo código (Lambda us-east-2) |
| Sessões | `.sessions/` (arquivo) | `/tmp/sessions` (arquivo, container Lambda) |
| Índice | `data/index/` no repo | S3 `index/latest/`, gerado pela Lambda de ingestão |
| Atualizar a norma | rodar `python -m ingestao.ingest` | subir o PDF em `s3://bucket/normativos/` |
| LLM/Embeddings | Bedrock (credencial local) | Bedrock (role da Lambda) |

> **Nota sessões:** `SESSION_BACKEND=file` simplifica o deploy do demo (sem cross-region S3).
> O código suporta `SESSION_BACKEND=s3` via `S3SessionManager` — basta trocar a env var.
