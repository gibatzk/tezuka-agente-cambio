"""Detector de spans revogados (cor vermelha + traço horizontal confirmando)."""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import fitz  # PyMuPDF


def _is_red(color_int: int) -> bool:
    """Cor 0xRRGGBB: vermelho se R>200, G<80, B<80."""
    r = (color_int >> 16) & 0xFF
    g = (color_int >> 8) & 0xFF
    b = color_int & 0xFF
    return r > 200 and g < 80 and b < 80


def _is_black_or_link(color_int: int) -> bool:
    """Preto ou azul de link (0x0563c1 ≈ R<30, G<120, B>150)."""
    r = (color_int >> 16) & 0xFF
    g = (color_int >> 8) & 0xFF
    b = color_int & 0xFF
    if r < 30 and g < 30 and b < 30:
        return True
    if r < 30 and g < 120 and b > 150:
        return True
    return False


def _has_strikethrough(span_bbox: tuple, drawings: list[dict]) -> bool:
    """
    Verifica se há uma linha horizontal atravessando a metade vertical do span.
    Só usado como CONFIRMAÇÃO quando a cor não for vermelha nem preta/azul.
    """
    x0, y0, x1, y1 = span_bbox
    mid_y = (y0 + y1) / 2
    for path in drawings:
        for item in path.get("items", []):
            if item[0] != "l":
                continue
            (px0, py0), (px1, py1) = item[1], item[2]
            if abs(py0 - py1) > 2:
                continue  # não é horizontal
            line_y = (py0 + py1) / 2
            if not (y0 - 1 < line_y < y1 + 1):
                continue
            # Linha passa horizontalmente pelo span?
            lx0, lx1 = min(px0, px1), max(px0, px1)
            overlap = min(x1, lx1) - max(x0, lx0)
            if overlap > (x1 - x0) * 0.4:
                return True
    return False


def classify_span(span: dict, drawings: list[dict]) -> str:
    """
    Retorna 'revogado' se o span deve ser tratado como texto revogado,
    'normal' caso contrário.

    Regra:
    - Cor vermelha → revogado (primário, alta precisão)
    - Cor preta/azul-link → normal (nunca revogar)
    - Outra cor + traço → revogado (edge case)
    """
    color = span.get("color", 0)
    if _is_red(color):
        return "revogado"
    if _is_black_or_link(color):
        return "normal"
    # Cor desconhecida: usa traço como desempate
    if _has_strikethrough(span["bbox"], drawings):
        return "revogado"
    return "normal"
