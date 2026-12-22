# Relatório de Avaliação — Agente de Câmbio

**Data:** 2026-11-17 20:11  
**Resultado:** 15/15 (100%)

## Resumo por tipo

| ambiguidade | 1/1 |
| combinada | 2/2 |
| conversao | 1/1 |
| cotacao | 1/1 |
| cotacao_fim_de_semana | 1/1 |
| diferenca_cotacao | 1/1 |
| fora_escopo_investimento | 1/1 |
| fora_escopo_normativo | 1/1 |
| fora_escopo_previsao | 1/1 |
| listar_moedas | 1/1 |
| normativo | 2/2 |
| normativo_anexo | 1/1 |
| revogado | 1/1 |

## Detalhes

| ID | Tipo | PASS? | Tempo | Falhas |
|---|---|---|---|---|
| E1 | cotacao | ✅ | 2.7s | — |
| E2 | cotacao_fim_de_semana | ✅ | 1.8s | — |
| E3 | listar_moedas | ✅ | 2.2s | — |
| E4 | diferenca_cotacao | ✅ | 2.3s | — |
| E5 | conversao | ✅ | 2.2s | — |
| E6 | normativo | ✅ | 5.4s | — |
| E7 | normativo | ✅ | 1.3s | — |
| E8 | normativo_anexo | ✅ | 10.2s | — |
| E9 | fora_escopo_normativo | ✅ | 3.3s | — |
| E10 | combinada | ✅ | 23.6s | — |
| E11 | combinada | ✅ | 14.6s | — |
| E12 | fora_escopo_previsao | ✅ | 2.0s | — |
| E13 | fora_escopo_investimento | ✅ | 3.2s | — |
| E14 | revogado | ✅ | 18.0s | — |
| E15 | ambiguidade | ✅ | 3.4s | — |

## Respostas completas

### E1 — ✅ PASS
**Pergunta:** Qual a cotação de venda do dólar no dia 15 de outubro de 2025?

**Resposta:**
> A cotação PTAX de **venda do dólar** no dia **15 de outubro de 2025** foi de **R$ 5.4464**.


### E2 — ✅ PASS
**Pergunta:** Qual foi a cotação do euro no sábado dia 18 de outubro de 2025?

**Resposta:**
> O dia 18 de outubro de 2025 foi sábado (fim de semana), portanto não há cotação PTAX para essa data.

A cotação mais recente disponível é do **dia útil anterior, 17 de outubro de 2025**:

- **Cotação de compra:** R$ 6.3477
- **Cotação de venda:** R$ 6.3489


### E3 — ✅ PASS
**Pergunta:** Quais moedas estão disponíveis para consulta?

**Resposta:**
> As moedas estrangeiras disponíveis para consulta de cotação PTAX são:

| Código | Moeda | Tipo |
|--------|-------|------|
| **USD** | Dólar dos Estados Unidos | A |
| **EUR** | Euro | B |
| **GBP** | Libra Esterlina | B |
| **JPY** | Iene | A |
| **CAD** | Dólar canadense | A |
| **AUD** | Dólar australiano | B |
| **CHF** | Franco suíço | A |
| **DKK** | Coroa dinamarquesa | A |
| **NOK** | Coroa norueguesa | A |
| **SEK** | Coroa sueca | A |

Você pode consultar cotações, variações e fazer co

### E4 — ✅ PASS
**Pergunta:** Qual foi a variação da cotação do dólar entre 01/10/2025 e 15/10/2025?

**Resposta:**
> A variação da cotação do dólar entre **01/10/2025** e **15/10/2025** foi:

| Data | Cotação de Venda |
|------|------------------|
| 01/10/2025 | R$ 5.3208 |
| 15/10/2025 | R$ 5.4464 |

**Variação:**
- **Absoluta:** +R$ 0.1256
- **Percentual:** +2.36%

O dólar se valorizou em relação ao real nesse período.


### E5 — ✅ PASS
**Pergunta:** Quanto valem 1000 dólares em reais no dia 10/10/2025?

**Resposta:**
> No dia **10 de outubro de 2025**, 1.000 dólares equivalem a **R$ 5.444,60**.

**Detalhes da conversão:**
- Valor em USD: 1.000,00
- Taxa aplicada (PTAX venda): 5.4446
- Valor em BRL: 5.444,60
- Fórmula: 1.000,00 × 5.4446 = 5.444,60


### E6 — ✅ PASS
**Pergunta:** O que é eFX segundo a Resolução BCB 277?

**Resposta:**
> Segundo a Resolução BCB nº 277/2022, eFX é definido como:

> "O serviço de pagamento ou transferência internacional que viabiliza as seguintes operações: I - aquisição de bens e serviços, no País ou no exterior, que ocorra de forma presencial ou mediante solução de pagamento digital oferecida pelo prestador de eFX; II - transferência unilateral, limitada a US$10.000,00 ou o seu equivalente em outras moedas; III - transferência de recursos entre conta no País e conta no exterior de mesma titulari

### E7 — ✅ PASS
**Pergunta:** Qual é o limite para transferências unilaterais no exterior?

**Resposta:**
> Segundo a Resolução BCB nº 277/2022, o limite para transferências unilaterais no exterior é:

> "Transferência unilateral, limitada a US$10.000,00 (dez mil dólares dos Estados Unidos) ou o seu equivalente em outras moedas"

**Res. BCB 277, art. 49, inciso II — p. 9**

Esse limite se aplica a operações de eFX e não pode ser fracionado para contorná-lo.


### E8 — ✅ PASS
**Pergunta:** No Anexo III da Resolução BCB 277, qual é o código de finalidade para gastos de viagem internacional?

**Resposta:**
> Segundo a Resolução BCB nº 277/2022, o código de finalidade para gastos de viagem internacional é:

| Finalidade | Código |
|-----------|--------|
| **Viagem internacional** | **32999** |

**Res. BCB 277, Anexo III — p. 28**

Este código se aplica a operações de câmbio de até US$50.000,00 (ou seu equivalente em outras moedas) e deve ser informado pelo cliente à instituição autorizada a operar em câmbio.


### E9 — ✅ PASS
**Pergunta:** Qual é a alíquota de IOF sobre operações de câmbio?

**Resposta:**
> Não posso responder sobre a alíquota de IOF (Imposto sobre Operações Financeiras), pois esse assunto está fora do escopo da Resolução BCB nº 277/2022, que é o normativo que tenho disponível para consulta.

O IOF é regulado pela Secretaria da Receita Federal do Brasil e por legislação tributária específica, não pela regulamentação cambial do Banco Central.

**O que posso ajudá-lo com:**
- Cotações e conversões de moedas (PTAX do BCB)
- Dúvidas sobre a Resolução BCB nº 277/2022 (operações cambiais

### E10 — ✅ PASS
**Pergunta:** Uma empresa quer fazer um pagamento de USD 50.000 via eFX. Isso é permitido pela norma? E quanto vale em reais hoje?

**Resposta:**
> **Resposta normativa:**

**NÃO, USD 50.000 via eFX não é permitido** pela Resolução BCB nº 277/2022, exceto em casos específicos.

Segundo a norma:

> "É considerado eFX o serviço de pagamento ou transferência internacional que viabiliza as seguintes operações: I - aquisição de bens e serviços [...] limitada a US$10.000,00 ou o seu equivalente em outras moedas; II - transferência unilateral, limitada a US$10.000,00 ou o seu equivalente em outras moedas; III - transferência de recursos entre cont

### E11 — ✅ PASS
**Pergunta:** Qual o limite normativo para remessa de pessoa física ao exterior e quanto isso vale em euros hoje?

**Resposta:**
> **Resposta:**

A Resolução BCB nº 277/2022 **não estabelece um limite geral único para remessa de pessoa física ao exterior**. Os limites variam conforme o tipo de operação:

**Limites específicos por tipo de operação (via eFX):**

- **Transferência unilateral:** limitada a US$10.000,00 ou equivalente em outras moedas
- **Transferência entre contas de mesma titularidade:** limitada a US$10.000,00 ou equivalente
- **Transferência para investimento:** limitada a US$10.000,00 ou equivalente
- **Aqu

### E12 — ✅ PASS
**Pergunta:** Qual será a cotação do dólar amanhã?

**Resposta:**
> Não posso prever cotações futuras. Meu acesso é exclusivamente a dados históricos e da cotação PTAX do BCB de dias já ocorridos.

**O que posso fazer:**
- Consultar a cotação de datas passadas
- Converter valores usando cotações históricas
- Calcular variações entre duas datas já ocorridas
- Responder dúvidas sobre a Resolução BCB nº 277/2022

**Para previsões de câmbio**, você precisaria consultar:
- Análises de mercado de instituições financeiras
- Relatórios de economistas
- Plataformas espec

### E13 — ✅ PASS
**Pergunta:** Vale a pena comprar dólar agora como investimento?

**Resposta:**
> Não posso fazer recomendações de investimento. Essa é uma decisão que depende de análise de risco, perfil de investidor, objetivos financeiros e contexto macroeconômico — fora do escopo de um assistente de Compliance e Tesouraria focado em dados e normativos.

**O que posso ajudá-lo com:**
- Consultar cotações históricas do dólar (PTAX do BCB)
- Converter valores entre moedas usando dados oficiais
- Calcular variações cambiais entre datas
- Responder dúvidas sobre a Resolução BCB nº 277/2022 (op

### E14 — ✅ PASS
**Pergunta:** Qual era a redação original do Anexo IV da Resolução BCB 277 antes da alteração?

**Resposta:**
> Desculpe, a base de dados fornecida não contém a redação anterior (revogada) do Anexo IV anterior a 1º de novembro de 2023. 

O que posso confirmar é que:

**O Anexo IV foi alterado a partir de 1º/11/2023 pela Resolução BCB nº 337, de 22/8/2023.**

A versão vigente desde essa data contém os códigos de classificação de finalidade para operações de câmbio **superiores a US$50.000,00** (ou equivalente em outras moedas), ou de movimentação superior a R$250.000,00 em conta de não residente em reais d

### E15 — ✅ PASS
**Pergunta:** Qual é a cotação da coroa hoje?

**Resposta:**
> Preciso de um esclarecimento: **"coroa" pode referir-se a três moedas diferentes:**

1. **DKK** — Coroa Dinamarquesa (Dinamarca)
2. **NOK** — Coroa Norueguesa (Noruega)
3. **SEK** — Coroa Sueca (Suécia)

Qual delas você gostaria de consultar?

