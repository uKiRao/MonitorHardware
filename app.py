import ctypes
import queue
import sys
import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import messagebox

import customtkinter as ctk
import psutil
import pystray
from HardwareMonitor.Util import OpenComputer
from PIL import Image

import atualizador
import tema
from aba_temperaturas import AbaTemperaturas
from historico import INTERVALO, AbaHistorico
from inicio import AbaInicio
from jogos import AbaJogos
from placa import LeitorDaGpu
from processos import LeitorDeProcessos
from sobreposicao import Sobreposicao
from temperaturas import Temperaturas

VERSAO = "1.5.0"
ICONE = Path(__file__).parent / "icone.ico"
NO_EXE = getattr(sys, "frozen", False)

# ----- Não deixar abrir o app duas vezes -----
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.CreateMutexW.restype = ctypes.c_void_p
trava = kernel32.CreateMutexW(None, False, "MonitorHardware_uKiRao")
if ctypes.get_last_error() == 183:
    aviso_inicial = tk.Tk()
    aviso_inicial.withdraw()
    messagebox.showinfo("Monitor de Hardware", "O app já está aberto. Procure o ícone roxo perto do relógio.")
    sys.exit()

# ----- Leitura do PC -----
sensores = OpenComputer(cpu=True, gpu=True)


def memoria_da_placa(peca):
    maior = 0
    for sensor in peca.Sensors:
        if sensor.Name in ["GPU Memory Total", "D3D Dedicated Memory Total"]:
            maior = max(maior, sensor.Value or 0)
    return maior


def achar_cpu():
    for peca in sensores.Hardware:
        if str(peca.HardwareType) == "Cpu":
            return peca
    return None


def achar_gpu():
    placas = []
    for peca in sensores.Hardware:
        if str(peca.HardwareType).startswith("Gpu"):
            placas.append(peca)
    return max(placas, key=memoria_da_placa, default=None)


def nome_da_peca(peca):
    if peca is None:
        return "Não encontrado"
    return peca.Name


cpu = achar_cpu()
gpu = achar_gpu()
temperaturas = Temperaturas(sensores, nome_da_peca(gpu))

# ----- Janela -----
ctk.set_appearance_mode("dark")
janela = ctk.CTk(fg_color=tema.FUNDO)
janela.title("Monitor de Hardware")
escala = ctk.ScalingTracker.get_window_scaling(janela)
altura = min(660, int((janela.winfo_screenheight() - 90) / escala))  # cabe também em telas pequenas
janela.geometry(f"1000x{altura}")
janela.minsize(1000, min(600, altura))
janela.iconbitmap(ICONE)

menu = ctk.CTkFrame(janela, width=208, corner_radius=0, fg_color=tema.LATERAL)
menu.pack(side="left", fill="y")
menu.pack_propagate(False)

marca = tema.vazio(menu)
marca.pack(fill="x", padx=16, pady=(20, 18))
ctk.CTkLabel(marca, text="", image=ctk.CTkImage(Image.open(ICONE).convert("RGBA").resize((96, 96), Image.LANCZOS), size=(34, 34))).pack(side="left")
tema.texto(marca, "Monitor de\nHardware", 14, True, justify="left", height=36).pack(side="left", padx=10)

conteudo = ctk.CTkFrame(janela, corner_radius=0, fg_color=tema.FUNDO)
conteudo.pack(side="left", fill="both", expand=True)

titulo = tema.texto(conteudo, "Início", 26, True, height=36)
titulo.pack(anchor="w", padx=26, pady=(22, 14))

# ----- Recados de outras partes do app -----
# O ícone e o download rodam separados da janela, então deixam aqui o que ela deve fazer.
recados = queue.Queue()

# ----- Trocar de aba -----
abas = {}  # nome: (tela, botão do menu, marca roxa, ícone, o que fazer ao abrir)
aba_aberta = None


def abrir(nome):
    global aba_aberta
    if aba_aberta is not None:
        tela, botao, marca_roxa, icone_do_botao, _ = abas[aba_aberta]
        tela.pack_forget()
        botao.configure(fg_color="transparent", text_color=tema.CINZA, image=tema.icone(icone_do_botao, 18, tema.CINZA), font=tema.letra(14))
        marca_roxa.configure(fg_color=tema.LATERAL)
    aba_aberta = nome
    tela, botao, marca_roxa, icone_do_botao, ao_abrir = abas[nome]
    titulo.configure(text=nome)
    tela.pack(fill="both", expand=True, padx=26)
    botao.configure(fg_color=tema.ROXO_SUAVE, text_color=tema.TEXTO, image=tema.icone(icone_do_botao, 18, tema.ROXO_CLARO), font=tema.letra(14, True))
    marca_roxa.configure(fg_color=tema.ROXO)
    janela.update_idletasks()
    if ao_abrir is not None:
        ao_abrir()


def criar_aba(nome, icone_do_botao, ao_abrir=None):
    """Cria a tela e o botão dela no menu."""
    linha = tema.vazio(menu)
    linha.pack(fill="x", pady=2)
    marca_roxa = ctk.CTkFrame(linha, width=4, height=24, corner_radius=2, fg_color=tema.LATERAL)
    marca_roxa.pack(side="left", padx=(0, 8))
    botao = ctk.CTkButton(linha, text="  " + nome, command=lambda: abrir(nome), image=tema.icone(icone_do_botao, 18, tema.CINZA), anchor="w", height=42, corner_radius=10, font=tema.letra(14), fg_color="transparent", hover_color="#1c1c26", text_color=tema.CINZA)
    botao.pack(side="left", fill="x", expand=True, padx=(0, 12))
    abas[nome] = (tema.vazio(conteudo), botao, marca_roxa, icone_do_botao, ao_abrir)
    return abas[nome][0]


aba_inicio = criar_aba("Início", "inicio", lambda: inicio.atualizar())
aba_temperaturas = criar_aba("Temperaturas", "temperatura", lambda: escolhas.atualizar())
aba_historico = criar_aba("Histórico", "historico", lambda: historico.desenhar())
aba_sobreposicao = criar_aba("Sobreposição", "sobreposicao")
aba_jogos = criar_aba("Jogos", "jogos", lambda: jogos.ao_abrir())
aba_desempenho = criar_aba("Desempenho", "desempenho")


def abrir_temperaturas():
    abrir("Temperaturas")


def copiar_diagnostico():
    texto = f"Versão: {VERSAO}\nCPU: {nome_da_peca(cpu)}\nGPU: {nome_da_peca(gpu)}\n"
    for peca in sensores.Hardware:
        for sensor in peca.Sensors:
            if str(sensor.SensorType) == "Temperature":
                texto += f"{peca.Name} | {sensor.Name} | {sensor.Value}\n"
    janela.clipboard_clear()
    janela.clipboard_append(texto)
    inicio.botao_diagnostico.configure(text="Copiado!")
    janela.after(2000, lambda: inicio.botao_diagnostico.configure(text="Copiar diagnóstico"))


# ----- Leitura dos programas -----
leitor = LeitorDeProcessos()
leitor.ler()  # a primeira leitura só serve de ponto de partida
leitor_gpu = LeitorDaGpu()
leitor_gpu.ler(leitor.nomes)
psutil.cpu_percent()

# ----- O que tem em cada aba -----
historico = AbaHistorico(aba_historico, temperaturas)
pecas = [("Processador", nome_da_peca(cpu)), ("Placa de vídeo", nome_da_peca(gpu)), ("Memória RAM", "")]
inicio = AbaInicio(aba_inicio, temperaturas, historico, pecas, abrir_temperaturas, lambda: webbrowser.open("https://pawnio.eu/"), copiar_diagnostico)
sobreposicao = Sobreposicao(janela, aba_sobreposicao, temperaturas, abrir_temperaturas)
escolhas = AbaTemperaturas(aba_temperaturas, temperaturas, sobreposicao.espiar_escolha)
jogos = AbaJogos(aba_jogos, recados, nome_da_peca(cpu), nome_da_peca(gpu))

em_breve = tema.cartao(aba_desempenho)
em_breve.pack(fill="x")
ctk.CTkLabel(em_breve, text="", image=tema.icone("desempenho", 44, tema.ROXO_CLARO)).pack(pady=(44, 10))
tema.texto(em_breve, "Em breve", 20, True).pack()
tema.texto(em_breve, "Perfis de desempenho", 14, cor=tema.CINZA).pack(pady=(2, 44))

tema.texto(menu, f"Versão {VERSAO}\nSensores por\nLibreHardwareMonitor", 11, cor="#8b8b99", justify="left").pack(side="bottom", anchor="w", padx=18, pady=14)


# ----- Atualizar os números -----
def atualizar():
    sensores.Update()
    temperaturas.atualizar()
    memoria = psutil.virtual_memory()
    programas_cpu = leitor.ler()
    programas_gpu = leitor_gpu.ler(leitor.nomes)
    uso_cpu = psutil.cpu_percent()
    historico.guardar(uso_cpu, leitor_gpu.uso_total, programas_cpu, programas_gpu)
    sobreposicao.atualizar(memoria.percent)
    if aba_inicio.winfo_viewable():
        inicio.mostrar_uso([uso_cpu, leitor_gpu.uso_total, memoria.percent], f"{memoria.used / 1024**3:.1f} de {memoria.total / 1024**3:.1f} GB")
        inicio.atualizar()
    if aba_temperaturas.winfo_viewable():
        escolhas.atualizar()
    janela.after(INTERVALO * 1000, atualizar)


# ----- Ler os recados -----
def ler_recados():
    while not recados.empty():
        funcao = recados.get()
        funcao()
    janela.after(200, ler_recados)


# ----- Segundo plano -----
icone = None


def fechar_de_vez():
    if icone is not None:
        icone.stop()
    janela.destroy()


def voltar():
    global icone
    if icone is not None:
        icone.stop()
        icone = None
    janela.deiconify()
    janela.lift()


def ir_para_segundo_plano():
    global icone
    opcoes = pystray.Menu(
        pystray.MenuItem("Abrir", lambda: recados.put(voltar), default=True),
        pystray.MenuItem("Fechar", lambda: recados.put(fechar_de_vez)),
    )
    icone = pystray.Icon("MonitorHardware", Image.open(ICONE), "Monitor de Hardware", opcoes)
    icone.run_detached()
    janela.withdraw()


pergunta = None


def perguntar_ao_fechar():
    global pergunta
    if pergunta is not None and pergunta.winfo_exists():
        pergunta.lift()
        return
    pergunta = ctk.CTkToplevel(janela, fg_color=tema.FUNDO)
    pergunta.title("Fechar o app?")
    pergunta.iconbitmap(ICONE)
    pergunta.resizable(False, False)
    x = janela.winfo_rootx() + janela.winfo_width() // 2 - 210
    y = janela.winfo_rooty() + janela.winfo_height() // 2 - 95
    pergunta.geometry(f"420x190+{x}+{y}")
    pergunta.transient(janela)

    def responder(funcao):
        pergunta.destroy()
        funcao()

    tema.texto(pergunta, "Deseja realmente fechar?", 18, True).pack(anchor="w", padx=22, pady=(20, 4))
    tema.texto(pergunta, "Em segundo plano, a sobreposição continua ativa e o app fica perto do relógio.", 13, cor=tema.CINZA, wraplength=370, justify="left").pack(anchor="w", padx=22)
    linha = tema.vazio(pergunta)
    linha.pack(side="bottom", fill="x", padx=22, pady=20)
    tema.botao(linha, "Deixar em segundo plano", lambda: responder(ir_para_segundo_plano), True).pack(side="left")
    tema.botao(linha, "Fechar", lambda: responder(fechar_de_vez), width=90).pack(side="right")
    tema.pintar_barra_do_titulo(pergunta, tema.FUNDO)
    pergunta.after(100, pergunta.grab_set)


janela.protocol("WM_DELETE_WINDOW", perguntar_ao_fechar)

# ----- Atualização pelo GitHub -----
botao_atualizar = tema.botao(menu, "", None, True, "baixar", height=40)


def oferecer(dados):
    botao_atualizar.configure(text=f"Atualizar para {dados['versao']}", state="normal", command=lambda: comecar_atualizacao(dados))
    botao_atualizar.pack(side="bottom", fill="x", padx=12, pady=5)


def procurar_atualizacao():
    try:
        dados = atualizador.procurar(VERSAO)
    except Exception:
        return  # sem internet ou GitHub fora do ar: o app segue normal
    if dados is not None:
        recados.put(lambda: oferecer(dados))


def mostrar_progresso(porcento):
    recados.put(lambda: botao_atualizar.configure(text=f"Baixando {porcento}%"))


def terminar_atualizacao(novo):
    try:
        atualizador.trocar(novo)
    except OSError:
        falhou()
        return
    kernel32.CloseHandle(ctypes.c_void_p(trava))
    atualizador.abrir_de_novo()
    fechar_de_vez()


def falhou():
    botao_atualizar.configure(text="Falhou, tentar de novo", state="normal")


def baixar_atualizacao(dados):
    try:
        novo = atualizador.baixar(dados, mostrar_progresso)
    except Exception:
        recados.put(falhou)
        return
    recados.put(lambda: terminar_atualizacao(novo))


def comecar_atualizacao(dados):
    botao_atualizar.configure(text="Baixando...", state="disabled")
    threading.Thread(target=baixar_atualizacao, args=(dados,), daemon=True).start()


if NO_EXE:
    janela.after(5000, atualizador.limpar)
    threading.Thread(target=procurar_atualizacao, daemon=True).start()

abrir("Início")
atualizar()
ler_recados()
janela.after(50, lambda: tema.pintar_barra_do_titulo(janela, tema.LATERAL))
janela.mainloop()