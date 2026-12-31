"""O gráfico de linhas usado em Desligamentos e em Partidas."""
from PIL import ImageTk

import desenhos
import tema
from historico import FONTE, GRADE


def desenhar(q, pontos, series, menor, maior, passo, unidade, comeco, fim):
    """pontos = [(posição de 0 a 1, valor, valor...), ...] e series = [(nome, cor), ...], uma para cada valor."""
    largura, altura = q.winfo_width(), q.winfo_height()
    esquerda, direita, cima, baixo = 34, largura - 8, 22, altura - 20
    if direita - esquerda < 50 or not pontos:
        return
    q.delete("all")

    def y_de(valor):
        return baixo - (valor - menor) * (baixo - cima) / (maior - menor)

    for valor in range(menor, maior + 1, passo):
        q.create_line(esquerda, y_de(valor), direita, y_de(valor), fill=GRADE)
        q.create_text(esquerda - 6, y_de(valor), text=f"{valor}{unidade}", anchor="e", fill=tema.CINZA, font=FONTE)
    linhas = []
    for coluna, (_, cor) in enumerate(series, 1):
        trechos = [[]]
        for ponto in pontos:
            if ponto[coluna] is None:
                trechos.append([])
            else:
                trechos[-1].append((ponto[0] * (direita - esquerda), y_de(ponto[coluna])))
        linhas.append((cor, trechos))
    q.imagem = ImageTk.PhotoImage(desenhos.linhas((direita - esquerda + 2, baixo), linhas[::-1], 60), master=q)
    q.create_image(esquerda, 0, image=q.imagem, anchor="nw")
    x = esquerda
    for nome, cor in series:
        q.create_line(x, 8, x + 14, 8, fill=cor, width=3)
        x = q.bbox(q.create_text(x + 20, 8, text=nome, anchor="w", fill=tema.TEXTO, font=FONTE))[2] + 16
    q.create_text(esquerda, baixo + 6, text=comeco, anchor="nw", fill=tema.CINZA, font=FONTE)
    q.create_text(direita, baixo + 6, text=fim, anchor="ne", fill=tema.CINZA, font=FONTE)


def limites_de_temperatura(valores):
    return min([30] + [int(v // 10) * 10 for v in valores]), max([90] + [int(v // 10) * 10 + 10 for v in valores])
