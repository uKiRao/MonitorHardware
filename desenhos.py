"""Desenhos lisos feitos com o Pillow, porque os do tkinter ficam serrilhados."""
import math

from PIL import Image, ImageChops, ImageDraw

VEZES = 3  # desenha maior e reduz no fim


def anel(porcento, cor, fundo, tamanho, grossura=9):
    """Um medidor em forma de anel, de 0 a 100."""
    lado, g = tamanho * VEZES * 2, grossura * VEZES * 2
    imagem = Image.new("RGBA", (lado, lado), cor + "00")
    lapis = ImageDraw.Draw(imagem)
    caixa = (0, 0, lado - 1, lado - 1)
    inicio, volta = 135, 270  # a abertura fica embaixo

    def arco(ate, tinta):
        lapis.arc(caixa, inicio, ate, fill=tinta, width=g)
        for angulo in (inicio, ate):  # pontas redondas
            raio = lado / 2 - g / 2
            x, y = lado / 2 + raio * math.cos(math.radians(angulo)), lado / 2 + raio * math.sin(math.radians(angulo))
            lapis.ellipse((x - g / 2, y - g / 2, x + g / 2, y + g / 2), fill=tinta)

    arco(inicio + volta, fundo)
    if porcento and porcento >= 1:
        arco(inicio + volta * min(porcento, 100) / 100, cor)
    return imagem.resize((tamanho * 2, tamanho * 2), Image.LANCZOS)


def linhas(tamanho, series, forca=70, grossura=2, vezes=2):
    """Linhas com um degradê embaixo. series = [(cor, [trecho, ...]), ...] e trecho = [(x, y), ...]."""
    largura, altura = tamanho
    grande = (largura * vezes, altura * vezes)
    imagem = Image.new("RGBA", grande, (0, 0, 0, 0))
    degrade = Image.linear_gradient("L").resize(grande).point(lambda v: (255 - v) * forca // 255)
    for cor, trechos in series:
        for trecho in trechos:
            if len(trecho) < 2:
                continue
            pontos = [(x * vezes, y * vezes) for x, y in trecho]
            area = Image.new("L", grande, 0)
            ImageDraw.Draw(area).polygon([(pontos[0][0], grande[1]), *pontos, (pontos[-1][0], grande[1])], fill=255)
            camada = Image.new("RGBA", grande, cor + "ff")
            camada.putalpha(ImageChops.multiply(area, degrade))
            imagem.alpha_composite(camada)
    lapis = ImageDraw.Draw(imagem)
    for cor, trechos in series:
        for trecho in trechos:
            if len(trecho) >= 2:
                lapis.line([(x * vezes, y * vezes) for x, y in trecho], fill=cor, width=round(grossura * vezes), joint="curve")
    return imagem.resize((largura, altura), Image.LANCZOS)

