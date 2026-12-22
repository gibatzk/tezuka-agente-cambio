# Análise do Normativo_BC.pdf (insumo para a ingestão)

Documento: **Resolução BCB nº 277, de 31/12/2022** — regulamenta a Lei 14.286/2021 (mercado de câmbio).
"Versão vigente, atualizada em 9/10/2026", impressa do site do BCB em 03/11/2026. 48 páginas, PDF gerado
pelo Chrome (Skia), texto nativo (sem OCR).

## 1. Estrutura
- **Títulos I a X** (inclui **VIII-A — Ativos virtuais**, incluído pela Res. BCB 521/2025), capítulos, artigos
  (`Art. 1º`, `Art. 12.`, `Art. 56-B.`, `Art. 76-C.`), parágrafos (`§ 1º`, `Parágrafo único.`), incisos (`I -`), alíneas (`a)`).
- Págs. 1–27: articulado. Págs. 27–48: **Anexos I a X** — majoritariamente **tabelas** "Finalidade × Código"
  (ex.: Anexo III: Viagem internacional = 32999). O extrator lineariza a tabela em linhas alternadas descrição/código.

## 2. Texto tachado (revogado) — evidência
Medição com PyMuPDF (`get_text("dict")` + `get_drawings()`):

| Cor do span | Caracteres | Observação |
|---|---|---|
| `0x000000` preto | 147.459 | texto vigente |
| `0xff0000` vermelho | 30.415 | **redação revogada** |
| `0x0563c1` azul | 3.206 | links/notas de alteração ("Redação dada, a partir de...") — é texto vigente |

- **962 de 962** spans vermelhos são cortados por uma linha horizontal (traço) → cor vermelha é um detector confiável.
- 43 spans **pretos** aparecem "cortados" pela heurística de linha — são **sublinhados de hiperlink** (falso positivo). Conclusão: **cor = sinal primário**, traço = confirmação; nunca usar só o traço.
- Distribuição de linhas vermelhas por página: concentrada no articulado (págs. 1–26) e no **Anexo IV antigo inteiramente revogado** (págs. 29–34), seguido do Anexo IV novo.

Padrão textual típico:
```
[VERMELHO] IV - as contas em moeda estrangeira mantidas no Brasil; e
[PRETO]    IV - as contas em moeda estrangeira mantidas no Brasil; (Redação dada, a partir de 2/2/2026, pela Resolução BCB nº 521, de 10/11/2025.)
```
Variações: `(Incluído, a partir de ...)`, `(Revogado, a partir de ...)` (inciso que hoje só diz "Revogado" — texto
**preto**, deve ser indexado como vigente-revogado: "III - (Revogado...)"), `(Denominação alterada ...)`, `(Capítulo III incluído ...)`.

Datas de vigência das alterações encontradas: 1º/11/2023 (Res. 337), 2/9/2024 (Res. 401), 2/2/2026 (Res. 521),
4/5/2026, 1º/10/2026 (Res. 561). Todas já vigentes em nov/2026 → não é preciso controle de vigência por data
(fica como melhoria opcional; o metadado `vigencia_desde` será guardado).

## 3. Ruído a limpar
- Rodapé/cabeçalho de impressão em toda página: `03/11/2026, 13:29`, `Exibe Normativo`, URL do BCB, `N/48`.
- URLs `<https://www.bcb.gov.br/...>` e `tipo=Resolu%C3%A7...` quebradas em linhas.
- Notas de alteração com uma palavra por linha (justificação do HTML) → reunir tokens.
- Artigos que atravessam páginas → chunk precisa guardar **faixa de páginas** (`pagina_inicio`, `pagina_fim`).

## 4. Casos de ouro para testes (tachado e conteúdo)
| Pergunta | Resposta vigente | Armadilha revogada |
|---|---|---|
| Para que serve o Anexo III / até quanto vale? (art. 4º, I, p. 1) | Finalidade de operação de **até US$ 50.000** ou equivalente | Redação antiga tinha "**exceto operação... vinculada a operação de capital estrangeiro**" — não pode aparecer como vigente |
| O que o eFX viabiliza na aquisição por pagamento digital? (art. 49, I, b, p. 9) | Se **não** houver integração a plataforma de e-commerce, limitada a **US$ 10.000** | Antiga: só "integrada a plataforma de comércio eletrônico", sem limite |
| Saque via eFX (art. 49, IV) | "saque no país ou no exterior; e" + inciso V (investimentos, limite US$ 10.000) incluído em 1º/10/2026 | Inciso IV antigo terminava a lista |
| Anexo IX ainda é usado para classificar o cliente? (art. 5º, III) | **Revogado** a partir de 1º/11/2023 | Texto antigo descreve o uso do Anexo IX |
| Abrangência do mercado de câmbio (art. 1º) | Inclui inciso **VI — serviços de ativos virtuais** (desde 2/2/2026) | Inciso V antigo terminava em "ouro-instrumento cambial." |
| Limite para entrada/saída de espécie (art. 12, p. 2) | Acima de **US$ 10.000** só via instituição autorizada com banco | — |
| VET (art. 18) | Obrigatório informar previamente em operações de até **US$ 100.000** | — |
| Limite operacional diário de agência de turismo (art. 83, III, p. 24) | **US$ 200.000** | — |
| Código "Viagem internacional" no Anexo III | **32999** | — |
| Fora do normativo: "Qual a alíquota de IOF no câmbio?" | Abstenção: o normativo não define IOF | — |

## 5. Decisões de ingestão derivadas
1. Extrair com PyMuPDF por span; status = `revogado` se cor ≈ vermelho (R>200,G<80,B<80) **e/ou** traço sobreposto confirmando.
2. Remover ruído (regex de rodapé, URLs) antes do chunking.
3. Parser de dispositivos (Título > Capítulo > Seção > Art. > § > inciso > alínea) para montar hierarquia e citação.
4. **Chunk por artigo** (texto vigente), com prefixo de contexto `Res. BCB 277 | Título V | Art. 49`; artigo longo (> ~350 palavras) é quebrado por parágrafo repetindo o caput como cabeçalho.
5. Anexos: chunk por anexo/seção da tabela, linhas reconstruídas como `Finalidade — Código`.
6. Revogados em coleção separada (`revogados.json`), ligados ao dispositivo vigente que os substituiu + nota de alteração. **Não recebem embedding.**
