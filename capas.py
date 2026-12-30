"""Baixa as capas dos jogos e deixa todas no mesmo tamanho."""
import io
import urllib.request

from PIL import Image, ImageDraw, ImageFont, ImageOps

NA_LISTA = (92, 35)
NO_RESULTADO = (167, 78)
ROXO = "#4c2a94"
LIMITE = 8_000_000  # bytes

guardadas = {}  # capas já baixadas, para não baixar de novo


def arredondar(imagem):
    mascara = Image.new("L", imagem.size, 0)
    ImageDraw.Draw(mascara).rounded_rectangle((0, 0, imagem.width - 1, imagem.height - 1), radius=imagem.height // 8, fill=255)
    imagem.putalpha(mascara)
    return imagem


def encaixar(imagem, tamanho):
    if imagem.width < imagem.height * 1.3:
        # Logo quadrado: aparece inteiro, com a cor do canto dele preenchendo os lados.
        return ImageOps.pad(imagem, tamanho, color=imagem.getpixel((2, 2)))
    # Capa larga: corta mais embaixo do que em cima, porque o nome costuma ficar no alto.
    return ImageOps.fit(imagem, tamanho, centering=(0.5, 0.2))


def baixar(endereco, tamanho):
    """Devolve a capa recortada, ou None se não der para baixar. O dobro do tamanho deixa nítido em telas 4K."""
    if (endereco, tamanho) in guardadas:
        return guardadas[endereco, tamanho]
    try:
        pedido = urllib.request.Request(endereco, headers={"User-Agent": "MonitorHardware"})
        with urllib.request.urlopen(pedido, timeout=15) as resposta:
            dados = resposta.read(LIMITE)
        imagem = Image.open(io.BytesIO(dados)).convert("RGB")
        imagem = arredondar(encaixar(imagem, (tamanho[0] * 2, tamanho[1] * 2)))
    except Exception:
        return None
    if len(guardadas) > 300:
        guardadas.clear()
    guardadas[endereco, tamanho] = imagem
    return imagem


def com_inicial(nome, tamanho):
    """Um quadro roxo com a primeira letra, para enquanto baixa ou quando não há capa."""
    largura, altura = tamanho[0] * 2, tamanho[1] * 2
    imagem = Image.new("RGB", (largura, altura), ROXO)
    letra = ImageFont.load_default(size=altura * 0.55)
    ImageDraw.Draw(imagem).text((largura / 2, altura / 2), nome[:1].upper(), fill="white", font=letra, anchor="mm")
    return arredondar(imagem)
