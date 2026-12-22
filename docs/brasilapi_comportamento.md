# BrasilAPI Câmbio — comportamento real e regras definidas

Testes executados em **17/11/2026** contra `https://brasilapi.com.br/api/cambio/v1`.
Respostas brutas salvas em `tests/fixtures/brasilapi/` (viram mocks dos testes automatizados).

## 1. Observações

| # | Chamada | Resultado observado | Fixture |
|---|---------|--------------------|---------|
| 1 | `GET /moedas` | 200, 10 moedas: AUD, CAD, CHF, DKK, EUR, GBP, JPY, NOK, SEK, USD. Campos `simbolo`, `nome`, `tipo_moeda` (A/B). ~0,2 s | `moedas.json` |
| 2 | `GET /cotacao/USD/2025-10-15` | 200. 5 boletins: ABERTURA, 3× INTERMEDIÁRIO, FECHAMENTO PTAX (compra 5,4458 / venda 5,4464). ~0,8 s | `usd_2025-10-15_ok.json` |
| 3 | `GET /cotacao/usd/2025-10-15` | **400** `INVALID_CURRENCY_VALUE` — API é case-sensitive | `err_moeda_minuscula_400.json` |
| 4 | `GET /cotacao/BRL/...` | **400** `INVALID_CURRENCY_VALUE` — real não é moeda consultável | `err_moeda_invalida_400.json` |
| 5 | `GET /cotacao/USD/2025-10-18` (sábado) | **200**, mas `"data": "2025-10-17"` e boletins de sexta. **Dado retornado ≠ pedido**, sem aviso | `usd_2025-10-18_sabado_retorna_sexta.json` |
| 6 | `GET /cotacao/USD/2026-01-01` (feriado) | **200** com `"data": "2025-12-31"` (só ABERTURA + PTAX nesse dia) | `usd_2026-01-01_feriado_retorna_3112.json` |
| 7 | `GET /cotacao/USD/<hoje>` | **400** `NO_TODAY_DATE` ("política de cache") | `err_data_hoje_400.json` |
| 8 | `GET /cotacao/USD/2030-01-01` | **400** `NO_FUTURE_DATE` | `err_data_futura_400.json` |
| 9 | `GET /cotacao/USD/1984-01-02` | **400** `NO_DATA_AVAILABLE` "Dados a partir do dia 1984-11-28" | `err_antes_1984-11-28_400.json` |
| 10 | `GET /cotacao/USD/15-10-2025` | **400** `DATE_FORMAT_INCORRECT_PATTERN` | `err_formato_data_400.json` |
| 11 | `GET /cotacao/USD/2025-02-30` | **400** `INVALID_DAY_VALUE` | `err_dia_invalido_400.json` |
| 12 | `GET /cotacao/JPY/2025-10-15` | `cotacao_compra` 0,03599 — **BRL por 1 iene**; `paridade_compra` 151,64 (iene por USD) | `jpy_2025-10-15_ok.json` |
| 13 | `GET /cotacao/EUR/2025-10-15` | `paridade` 1,16 (USD por EUR, moeda tipo B); `cotacao` 6,34 BRL/EUR | `eur_2025-10-15_ok.json` |
| 14 | `GET /cotacao/USD/1990-01-02` | 200, valores 11,52 — **padrão monetário da época**, não é BRL | — |

Latência típica 0,1–1,7 s. Erros sempre JSON `{message, type, name}`.

## 2. Regras definidas para as tools

**Normalização (antes de chamar a API)**
- `moeda`: `strip().upper()`; aliases PT → símbolo (`dólar`/`dolar`/`US$` → USD, `euro`/`€` → EUR, `libra` → GBP, `iene` → JPY, `franco suíço` → CHF ...). "dólar" sozinho = USD; "dólar australiano/canadense" → AUD/CAD.
- Validar contra a lista de `/moedas` (cache em memória com TTL 24h; fallback para lista estática se a API cair).
- `BRL` → erro estruturado `MOEDA_BASE`: "Real é a moeda de referência; informe a moeda estrangeira".
- `data`: aceita `YYYY-MM-DD`, `DD/MM/YYYY`, `DD-MM-YYYY`, `DD/MM/YY`. Datas relativas ("ontem", "sexta passada") são resolvidas pelo LLM com a data atual injetada no system prompt — a tool só aceita data absoluta.

**Validação local (evita chamada inútil e dá mensagem melhor)**
- data > hoje → `DATA_FUTURA`; data == hoje → `DATA_HOJE_INDISPONIVEL` (sugerir último dia útil);
  data < 1984-11-28 → `SEM_DADOS_HISTORICOS`; data inválida → `DATA_INVALIDA`.
- Datas antes de 01/07/1994 → aviso `moeda_pre_real` no resultado (valores não estão em BRL).

**Interpretação da resposta**
- Boletim padrão = **FECHAMENTO PTAX** (taxa oficial de referência). Se ausente, usar o último boletim do dia e marcar `boletim_usado` + aviso.
- Sempre devolver `data_solicitada` e `data_efetiva` (campo `data` da resposta). Se diferentes → `data_ajustada: true` + `motivo: "dia sem cotação (fim de semana/feriado); usado o dia útil anterior"`. O agente **deve** mencionar isso.
- `cotacao_compra/venda` = BRL por 1 unidade; não multiplicar por paridade.

**Conversão (`converter_valor`)**
- Moeda estrangeira → BRL: usa **PTAX venda** por padrão (convenção conservadora para liquidação/obrigações) e informa também o valor com PTAX compra. Parâmetro opcional `taxa: compra|venda`.
- BRL → moeda estrangeira: divide pela PTAX venda.
- Moeda A → moeda B (ex.: EUR → USD, para checar limites "em US$ ou equivalente"): cruzamento via BRL (`valor × cotA / cotB`), ambas PTAX da mesma data efetiva — alinhado ao art. 17 (usar taxa do BCB mais recente para a data do evento).
- `Decimal`, arredondamento `ROUND_HALF_EVEN`: taxas com 4–6 casas como vêm; valores monetários com 2 casas.

**Diferença (`diferenca_cotacao`)**
- 2 chamadas à tool 02 (em paralelo). Variação absoluta e percentual sobre PTAX venda (compra também retornada).
- Se `data_inicial > data_final` → trocar e avisar. Se as duas datas efetivas forem iguais (ex.: sábado e domingo) → avisar variação zero por ajuste de data.

**Resiliência**
- Timeout: connect 3 s / read 8 s. Retry: até 3 tentativas, backoff exponencial com jitter (0,5 s, 1 s, 2 s) **só para timeout, erro de conexão, 429 e 5xx**. 4xx de validação não é repetido.
- Erro estruturado padrão: `{"ok": false, "erro": {"codigo", "mensagem", "retentavel", "detalhe_api"}}`. Sucesso: `{"ok": true, ...}`.
- O agente é instruído: se `ok=false`, relatar a falha e **não** estimar valores.
