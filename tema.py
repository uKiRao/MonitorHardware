"""O visual do app em um lugar só: cores, letras, ícones e peças de tela."""
import ctypes
import functools
import os

import customtkinter as ctk
from PIL import Image, ImageDraw, ImageFont

import animacoes

FUNDO = "#131318"
LATERAL = "#0d0d11"
CARTAO = "#1d1d25"
CARTAO_ALTO = "#2a2a35"  # botões e campos em cima de um cartão
BORDA = "#2b2b37"
TEXTO = "#f4f4f7"
CINZA = "#a5a5b4"
ROXO = "#7c3aed"
ROXO_ESCURO = "#6d28d9"
ROXO_CLARO = "#c4b5fd"
ROXO_SUAVE = "#2a1d4a"
VERDE, AMARELO, VERMELHO = "#4ade80", "#fbbf24", "#f87171"

# Ícones que já vêm no Windows (fonte Segoe MDL2 Assets)
ICONES = {
    "inicio": "E80F", "temperatura": "E9CA", "historico": "E81C", "sobreposicao": "E7F4", "jogos": "E7FC", "desempenho": "EC4A",
    "discos": "EDA2", "cpu": "E950", "gpu": "E964", "ram": "E81E", "cores": "E790", "pesquisar": "E721", "voltar": "E72B", "site": "E8A7",
    "baixar": "E896", "copiar": "E8C8", "aviso": "E7BA", "mover": "E7C2", "pico": "E945", "desfazer": "E72C", "verificar": "E895",
    "devagar": "EC48", "quedas": "E7E8", "partidas": "E9D2", "gravar": "E7C8", "parar": "E71A", "apagar": "E74D", "travamentos": "E9D9", "guias": "E82D", "video": "E714", "medio": "EC49", "programas": "E71D", "ajustes": "E713",
}
FONTE_DE_ICONES = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "segmdl2.ttf")


def letra(tamanho, forte=False):
    return ("Segoe UI Semibold" if forte else "Segoe UI", tamanho)


@functools.lru_cache(maxsize=None)
def icone(nome, tamanho=18, cor=TEXTO):
    lado = tamanho * 3  # desenha maior e reduz, para ficar liso
    desenho = Image.new("RGBA", (lado, lado), cor + "00")
    try:
        fonte = ImageFont.truetype(FONTE_DE_ICONES, lado)
        ImageDraw.Draw(desenho).text((lado / 2, lado / 2), chr(int(ICONES[nome], 16)), font=fonte, fill=cor, anchor="mm")
    except OSError:
        pass  # sem a fonte, o botão fica só com o texto
    return ctk.CTkImage(desenho, size=(tamanho, tamanho))


# ----- Peças de tela -----
def cartao(dono, **opcoes):
    return ctk.CTkFrame(dono, **({"fg_color": CARTAO, "corner_radius": 14, "border_width": 1, "border_color": BORDA} | opcoes))


def vazio(dono, **opcoes):
    """Um espaço transparente, só para organizar o que vai dentro."""
    return ctk.CTkFrame(dono, fg_color="transparent", **opcoes)


def texto(dono, conteudo="", tamanho=13, forte=False, cor=TEXTO, **opcoes):
    return ctk.CTkLabel(dono, text=conteudo, font=letra(tamanho, forte), text_color=cor, **({"height": tamanho + 8} | opcoes))


def titulo(dono, conteudo, nome_do_icone=None):
    """Título de um cartão, com ícone roxo do lado."""
    imagem = icone(nome_do_icone, 18, ROXO_CLARO) if nome_do_icone else None
    return texto(dono, ("  " if imagem else "") + conteudo, 15, True, image=imagem, compound="left", height=24)


def botao(dono, conteudo, comando, principal=False, nome_do_icone=None, **opcoes):
    imagem = icone(nome_do_icone, 15) if nome_do_icone else None
    cores = {"fg_color": ROXO, "hover_color": ROXO_ESCURO} if principal else {"fg_color": CARTAO_ALTO, "hover_color": ROXO_ESCURO}
    padrao = {"height": 34, "corner_radius": 9, "font": letra(13), "text_color": TEXTO, "image": imagem} | cores
    return animacoes.Botao(dono, text=conteudo, command=comando, **(padrao | opcoes))


def chave(dono, conteudo, comando):
    return animacoes.Chave(dono, text=conteudo, command=comando, font=letra(14), text_color=TEXTO, progress_color=ROXO, fg_color="#454553", button_color="white", button_hover_color="white")


def barra(dono, menor, maior, comando, **opcoes):
    padrao = {"number_of_steps": maior - menor, "progress_color": ROXO, "button_color": "white", "button_hover_color": ROXO_CLARO, "fg_color": "#454553", "height": 18}
    return ctk.CTkSlider(dono, from_=menor, to=maior, command=comando, **(padrao | opcoes))


def rolagem(dono, **opcoes):
    """Uma área que rola com a rodinha do mouse, sem mostrar a barra."""
    area = ctk.CTkScrollableFrame(dono, **({"fg_color": "transparent", "corner_radius": 0} | opcoes))
    area._scrollbar.grid_remove()  # a biblioteca não tem opção para esconder
    area._parent_canvas.configure(yscrollincrement=3)  # cada passo da rodinha anda 60 pontos em vez de 20
    return area


def perguntar(janela, icone_da_janela, pergunta, detalhe, sim, fazer):
    """Janelinha de confirmação, com um botão que faz e outro que cancela."""
    aviso = ctk.CTkToplevel(janela, fg_color=FUNDO)
    aviso.title("Confirmar")
    aviso.iconbitmap(icone_da_janela)
    aviso.resizable(False, False)
    x = janela.winfo_rootx() + janela.winfo_width() // 2 - 210
    y = janela.winfo_rooty() + janela.winfo_height() // 2 - 85
    aviso.geometry(f"420x170+{x}+{y}")
    aviso.transient(janela)

    def responder():
        aviso.destroy()
        fazer()

    texto(aviso, pergunta, 17, True, wraplength=376, justify="left").pack(anchor="w", padx=22, pady=(20, 4))
    texto(aviso, detalhe, 13, cor=CINZA, wraplength=376, justify="left").pack(anchor="w", padx=22)
    linha = vazio(aviso)
    linha.pack(side="bottom", fill="x", padx=22, pady=20)
    botao(linha, sim, responder, True).pack(side="left")
    botao(linha, "Cancelar", aviso.destroy, width=90).pack(side="right")
    pintar_barra_do_titulo(aviso, FUNDO)
    animacoes.surgir(aviso)
    aviso.after(100, aviso.grab_set)
    return aviso


def guardar_desenho(tela):
    """Faz o Windows guardar o desenho dessa parte, assim ela volta a aparecer já pronta."""
    user32 = ctypes.windll.user32
    numero = ctypes.c_void_p(tela.winfo_id())
    user32.SetWindowLongW(numero, -20, user32.GetWindowLongW(numero, -20) | 0x80000)  # WS_EX_LAYERED
    opacidade(tela, 1)


def opacidade(tela, parte):
    """De 0 (invisível) a 1. Só serve para o que passou por guardar_desenho."""
    ctypes.windll.user32.SetLayeredWindowAttributes(ctypes.c_void_p(tela.winfo_id()), 0, round(255 * parte), 2)


def pintar_barra_do_titulo(janela, cor):
    """No Windows 11, a barra de cima fica da cor do app. No 10, nada muda."""
    vermelho, verde, azul = (int(cor[i:i + 2], 16) for i in (1, 3, 5))
    valor = ctypes.c_int(vermelho | verde << 8 | azul << 16)
    numero = ctypes.windll.user32.GetAncestor(janela.winfo_id(), 2)
    ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(numero), 35, ctypes.byref(valor), 4)
