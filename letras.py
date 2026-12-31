"""Desenha os números da sobreposição com transparência em cada ponto, para as letras ficarem lisas."""
import ctypes
import functools
import os
import struct
from ctypes import wintypes

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

FONTE = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "segoeuib.ttf")
SOMBRA = 1.6  # quanto a sombra escurece em volta das letras, para ler em fundo claro
ESTILO, EM_CAMADAS = -20, 0x80000  # GWL_EXSTYLE e WS_EX_LAYERED

user32, gdi32 = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
PONTEIRO = ctypes.c_void_p
user32.GetWindowLongW.argtypes = [PONTEIRO, ctypes.c_int]
user32.SetWindowLongW.argtypes = [PONTEIRO, ctypes.c_int, ctypes.c_long]
user32.UpdateLayeredWindow.argtypes = [PONTEIRO, PONTEIRO, PONTEIRO, PONTEIRO, PONTEIRO, PONTEIRO, wintypes.DWORD, PONTEIRO, wintypes.DWORD]
gdi32.CreateCompatibleDC.argtypes, gdi32.CreateCompatibleDC.restype = [PONTEIRO], PONTEIRO
gdi32.CreateDIBSection.argtypes, gdi32.CreateDIBSection.restype = [PONTEIRO, PONTEIRO, wintypes.UINT, PONTEIRO, PONTEIRO, wintypes.DWORD], PONTEIRO
gdi32.SelectObject.argtypes, gdi32.SelectObject.restype = [PONTEIRO, PONTEIRO], PONTEIRO
gdi32.DeleteObject.argtypes = gdi32.DeleteDC.argtypes = [PONTEIRO]


@functools.lru_cache(maxsize=8)
def letra(pontos):
    try:
        return ImageFont.truetype(FONTE, pontos)
    except OSError:
        return ImageFont.load_default(pontos)


def desenhar(linhas, pontos, fundo=None):
    """linhas = [(nome, valor, cor do valor), ...]. pontos = altura da letra. Devolve a imagem pronta."""
    fonte = letra(pontos)
    borda = max(3, round(pontos * 0.2))  # espaço para a sombra
    vao = max(6, round(pontos * 0.35))
    subida, descida = fonte.getmetrics()
    altura = subida + descida
    esquerda = max((fonte.getlength(nome) for nome, *_ in linhas), default=0)
    direita = max((fonte.getlength(valor) for _, valor, _ in linhas), default=0)
    tamanho = max(1, round(esquerda + vao + direita) + 2 * borda), max(1, altura * len(linhas) + 2 * borda)
    # A cor pinta a linha inteira e a forma da letra vira a transparência: assim a borda não escurece.
    cores, forma = Image.new("RGB", tamanho, "white"), Image.new("L", tamanho)
    lapis = ImageDraw.Draw(forma)
    for i, (nome, valor, cor) in enumerate(linhas):
        y, x = borda + i * altura, round(tamanho[0] - borda - fonte.getlength(valor))
        lapis.text((borda, y), nome, font=fonte, fill=255)
        lapis.text((x, y), valor, font=fonte, fill=255)
        cores.paste(cor, (x - vao // 2, y, tamanho[0], y + altura))
    if fundo is None:
        sombra = forma.filter(ImageFilter.GaussianBlur(max(1, pontos * 0.07))).point(lambda v: min(255, round(v * SOMBRA)))
        atras = Image.merge("RGBA", (*Image.new("RGB", tamanho).split(), sombra))
    else:
        atras = Image.new("RGBA", tamanho, fundo)
    return Image.alpha_composite(atras, Image.merge("RGBA", (*cores.split(), forma)))


def mostrar(numero, imagem):
    """Põe a imagem na janela. numero = o código dela no Windows. Diz se deu certo."""
    estilo = user32.GetWindowLongW(numero, ESTILO)
    if not estilo & EM_CAMADAS:
        user32.SetWindowLongW(numero, ESTILO, estilo | EM_CAMADAS)
    largura, altura = imagem.size
    vermelho, verde, azul, forca = imagem.split()
    # O Windows quer as cores já multiplicadas pela transparência, na ordem azul, verde, vermelho.
    dados = Image.merge("RGBA", (*(ImageChops.multiply(cor, forca) for cor in (azul, verde, vermelho)), forca)).tobytes()
    papel = gdi32.CreateCompatibleDC(None)
    cabecalho, pontos = ctypes.create_string_buffer(struct.pack("<IiiHHIIiiII", 40, largura, -altura, 1, 32, 0, 0, 0, 0, 0, 0)), PONTEIRO()
    desenho = gdi32.CreateDIBSection(papel, cabecalho, 0, ctypes.byref(pontos), None, 0)
    if not desenho:
        gdi32.DeleteDC(papel)
        return False
    ctypes.memmove(pontos, dados, len(dados))
    antigo = gdi32.SelectObject(papel, desenho)
    tamanho, origem = wintypes.SIZE(largura, altura), wintypes.POINT(0, 0)
    mistura = ctypes.create_string_buffer(bytes([0, 0, 255, 1]))  # usa a transparência de cada ponto
    deu = user32.UpdateLayeredWindow(numero, None, None, ctypes.byref(tamanho), papel, ctypes.byref(origem), 0, mistura, 2)
    gdi32.SelectObject(papel, antigo)
    gdi32.DeleteObject(desenho)
    gdi32.DeleteDC(papel)
    return bool(deu)
