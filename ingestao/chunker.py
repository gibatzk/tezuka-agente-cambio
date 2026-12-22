"""
Pipeline: PDF â†’ linhas classificadas â†’ limpeza â†’ parser de dispositivos â†’ chunks.
Cada linha Ã© a junÃ§Ã£o dos spans de uma mesma linha PyMuPDF; status da linha = revogado
se â‰¥ 50% dos caracteres forem de spans vermelhos.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import pymupdf as fitz

from ingestao.detector import classify_span

# ---------------------------------------------------------------------------
# PadrÃµes de ruÃ­do
# ---------------------------------------------------------------------------
_RE_RODAPE = re.compile(
    r"\d{2}/\d{2}/\d{4},\s+\d{2}:\d{2}"
    r"|Exibe\s+Normativo"
    r"|https?://\S+"
    r"|\b\d{1,3}/48\b",
    re.IGNORECASE,
)
_RE_URL_FRAG = re.compile(r"<https?://[^>]*>|tipo=Resolu%C3%A7[^\s]*")

# ---------------------------------------------------------------------------
# PadrÃµes de dispositivos legais
# ---------------------------------------------------------------------------
_RE_TITULO   = re.compile(r"^TÃTULO\s+([IVXLCDM]+)\b", re.IGNORECASE)
_RE_CAPITULO = re.compile(r"^CAPÃTULO\s+([IVXLCDM]+)\b", re.IGNORECASE)
_RE_SECAO    = re.compile(r"^SeÃ§Ã£o\s+([IVXLCDM]+)\b", re.IGNORECASE)
_RE_ART      = re.compile(r"^Art\.\s*(\d+[-A-Za-z]*)[ÂºoÂ°]?\s*[\.\s]", re.IGNORECASE)
_RE_ANEXO    = re.compile(r"^Anexo\s+([IVXLCDM]+)\b", re.IGNORECASE)

_RE_NOTA_ALT = re.compile(
    r"\((?:RedaÃ§Ã£o\s+dada|IncluÃ­d[oa]|Revogad[oa]|DenominaÃ§Ã£o\s+alterada|"
    r"CapÃ­tulo\s+[IVXLCDM]+\s+incluÃ­d[oa])"
    r"[^)]*a\s+partir\s+de\s+(\d+[Â°Âº]?/\d+/\d{4})[^)]*"
    r"ResoluÃ§Ã£o\s+BCB\s+nÂº\s+(\d+)[^)]*\)",
    re.IGNORECASE | re.DOTALL,
)

_MAX_WORDS = 350


# ---------------------------------------------------------------------------
# Tipos
# ---------------------------------------------------------------------------
@dataclass
class Line:
    text: str
    status: str   # 'vigente' | 'revogado'
    page: int


@dataclass
class Chunk:
    id: str
    texto: str
    contexto: str
    artigo: str
    dispositivos: list[str]
    tipo: str          # 'artigo' | 'anexo'
    anexo: str | None
    pagina_inicio: int
    pagina_fim: int
    status: str        # sempre 'vigente' (revogados ficam em revogados.json)
    alteracoes: list[dict] = field(default_factory=list)


# ---------------------------------------------------------------------------
# ExtraÃ§Ã£o de linhas do PDF
# ---------------------------------------------------------------------------
def extrair_spans(pdf_path: str) -> list[Line]:
    """MantÃ©m compatibilidade de assinatura; retorna linhas (nÃ£o spans individuais)."""
    return extrair_linhas(pdf_path)


def extrair_linhas(pdf_path: str) -> list[Line]:
    """
    LÃª o PDF e retorna uma Line por linha PyMuPDF.
    Status da linha: 'revogado' se â‰¥50% dos chars forem de spans vermelhos.
    """
    linhas: list[Line] = []
    doc = fitz.open(pdf_path)
    try:
        for page_num, page in enumerate(doc, start=1):
            drawings = page.get_drawings()
            blocks = page.get_text("dict")["blocks"]
            for block in blocks:
                for line in block.get("lines", []):
                    spans = line.get("spans", [])
                    if not spans:
                        continue

                    texto_total = ""
                    chars_revogados = 0

                    for span in spans:
                        t = span.get("text", "")
                        status_span = classify_span(span, drawings)
                        texto_total += t
                        if status_span == "revogado":
                            chars_revogados += len(t)

                    texto_total = texto_total.strip()
                    if not texto_total:
                        continue

                    # Linha revogada se â‰¥50% dos chars nÃ£o-espaÃ§o forem vermelhos
                    chars_ns = len(texto_total.replace(" ", ""))
                    prop = chars_revogados / max(chars_ns, 1)
                    status_linha = "revogado" if prop >= 0.5 else "vigente"

                    linhas.append(Line(text=texto_total, status=status_linha, page=page_num))
    finally:
        doc.close()
    return linhas


# ---------------------------------------------------------------------------
# Limpeza
# ---------------------------------------------------------------------------
def _limpar(texto: str) -> str:
    t = _RE_RODAPE.sub("", texto)
    t = _RE_URL_FRAG.sub("", t)
    return t.strip()


# ---------------------------------------------------------------------------
# Hierarquia
# ---------------------------------------------------------------------------
class _Hierarquia:
    def __init__(self):
        self.titulo = ""
        self.capitulo = ""
        self.secao = ""

    def atualizar(self, linha: str):
        if _RE_TITULO.match(linha):
            self.titulo = linha.strip()
            self.capitulo = self.secao = ""
        elif _RE_CAPITULO.match(linha):
            self.capitulo = linha.strip()
            self.secao = ""
        elif _RE_SECAO.match(linha):
            self.secao = linha.strip()

    def contexto(self, artigo: str) -> str:
        partes = ["Res. BCB 277"]
        if self.titulo:
            partes.append(self.titulo)
        if self.capitulo:
            partes.append(self.capitulo)
        if self.secao:
            partes.append(self.secao)
        partes.append(f"Art. {artigo}")
        return " | ".join(partes)


# ---------------------------------------------------------------------------
# Chunking
# ---------------------------------------------------------------------------
def _notas(texto: str) -> list[dict]:
    return [
        {"tipo": m.group(0).lstrip("(").split(",")[0].strip(),
         "vigencia_desde": m.group(1),
         "norma_alteradora": f"Res. BCB {m.group(2)}"}
        for m in _RE_NOTA_ALT.finditer(texto)
    ]


def _slug(s: str) -> str:
    return re.sub(r"[^a-zA-Z0-9]", "", s).lower()


def _word_count(t: str) -> int:
    return len(t.split())


def gerar_chunks(linhas: list[Line]) -> tuple[list[Chunk], list[dict]]:
    """Converte linhas em (chunks_vigentes, revogados)."""
    hier = _Hierarquia()
    chunks: list[Chunk] = []
    revogados: list[dict] = []

    # Estado do artigo corrente
    art_num: str | None = None
    art_linhas_v: list[Line] = []
    art_linhas_r: list[Line] = []

    # Estado do anexo corrente
    anx_nome: str | None = None
    anx_linhas: list[str] = []
    anx_pgs: list[int] = []
    em_anexo = False

    def fechar_artigo():
        nonlocal art_num, art_linhas_v, art_linhas_r
        if art_num is None:
            return
        texto_v = " ".join(_limpar(l.text) for l in art_linhas_v)
        texto_v = texto_v.strip()
        all_lines = art_linhas_v + art_linhas_r
        pgs = [l.page for l in all_lines] or [0]
        p_ini, p_fim = min(pgs), max(pgs)
        ctx = hier.contexto(art_num)
        notas = _notas(texto_v)
        base = f"art-{_slug(art_num)}"

        if texto_v:
            if _word_count(texto_v) > _MAX_WORDS:
                # Divide por parÃ¡grafo, repetindo o caput
                partes = re.split(r"\s+(?=Â§\s*\d|ParÃ¡grafo\s+Ãºnico)", texto_v)
                caput = partes[0]
                for i, par in enumerate(partes):
                    texto_chunk = par if i == 0 else f"{caput} {par}"
                    chunks.append(Chunk(
                        id=f"{base}-p{i}", texto=texto_chunk.strip(), contexto=ctx,
                        artigo=art_num, dispositivos=[art_num, f"Â§{i}"],
                        tipo="artigo", anexo=None,
                        pagina_inicio=p_ini, pagina_fim=p_fim,
                        status="vigente", alteracoes=notas,
                    ))
            else:
                chunks.append(Chunk(
                    id=base, texto=texto_v, contexto=ctx,
                    artigo=art_num, dispositivos=[art_num],
                    tipo="artigo", anexo=None,
                    pagina_inicio=p_ini, pagina_fim=p_fim,
                    status="vigente", alteracoes=notas,
                ))

        for l in art_linhas_r:
            t = _limpar(l.text)
            if t:
                revogados.append({
                    "artigo": art_num, "texto": t, "pagina": l.page,
                    "substituido_por": art_num,
                    "nota_alteracao": notas[0] if notas else None,
                })

        art_num = None
        art_linhas_v.clear()
        art_linhas_r.clear()

    def fechar_anexo():
        nonlocal anx_nome, anx_linhas, anx_pgs
        if anx_nome is None or not anx_linhas:
            return
        texto = "\n".join(anx_linhas)
        chunks.append(Chunk(
            id=f"anexo-{_slug(anx_nome)}",
            texto=texto,
            contexto=f"Res. BCB 277 | {anx_nome}",
            artigo="", dispositivos=[anx_nome],
            tipo="anexo", anexo=anx_nome,
            pagina_inicio=min(anx_pgs), pagina_fim=max(anx_pgs),
            status="vigente",
        ))
        anx_nome = None
        anx_linhas.clear()
        anx_pgs.clear()

    for linha in linhas:
        texto = _limpar(linha.text)
        if not texto:
            continue

        hier.atualizar(texto)

        # Detectar Anexo
        m_anx = _RE_ANEXO.match(texto)
        if m_anx:
            fechar_artigo()
            fechar_anexo()
            em_anexo = True
            anx_nome = texto.strip()
            anx_pgs = [linha.page]
            continue

        if em_anexo:
            if linha.status == "vigente":
                anx_linhas.append(texto)
                anx_pgs.append(linha.page)
            continue

        # Detectar artigo
        m_art = _RE_ART.match(texto)
        if m_art:
            fechar_artigo()
            art_num = m_art.group(1)
            if linha.status == "vigente":
                art_linhas_v.append(linha)
            else:
                art_linhas_r.append(linha)
            continue

        if art_num is not None:
            if linha.status == "vigente":
                art_linhas_v.append(linha)
            else:
                art_linhas_r.append(linha)

    fechar_artigo()
    fechar_anexo()
    return chunks, revogados

