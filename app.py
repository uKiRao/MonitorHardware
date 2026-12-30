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
from historico import INTERVALO, AbaHistorico
from jogos import AbaJogos
from placa import LeitorDaGpu
from processos import LeitorDeProcessos
from sobreposicao import Sobreposicao

VERSAO = "1.4.0"
ROXO = "#7c3aed"
ROXO_ESCURO = "#6d28d9"
CARTAO = "#26262e"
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

NOMES_CPU = ["CPU Package", "Core (Tctl/Tdie)", "Core (Tctl)", "Core (Tdie)", "Core Average"]
NOMES_GPU = ["GPU Core", "GPU Hot Spot"]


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


def ler_temperatura(peca, nomes):
    if peca is None:
        return None
    for nome in nomes:
        for sensor in peca.Sensors:
            if str(sensor.SensorType) == "Temperature" and sensor.Name == nome and sensor.Value:
                return sensor.Value
    return None


cpu = achar_cpu()
gpu = achar_gpu()
ram_gb = psutil.virtual_memory().total/1024**3

# ----- Janela -----
janela = ctk.CTk()
janela.title("Monitor de Hardware")
janela.geometry("900x550")
janela.iconbitmap(ICONE)

menu = ctk.CTkFrame(janela, width=180, corner_radius=0, fg_color="#111114")
menu.pack(side="left", fill="y")
menu.pack_propagate(False)

conteudo = ctk.CTkFrame(janela, corner_radius=0, fg_color="#1b1b20")
conteudo.pack(side="left", fill="both", expand=True)

titulo = ctk.CTkLabel(conteudo, text="Início", font=("Segoe UI", 26, "bold"), text_color="white")
titulo.pack(anchor="w", padx=30, pady=25)

# ----- Abas -----
aba_inicio = ctk.CTkFrame(conteudo, fg_color="transparent")
aba_historico = ctk.CTkFrame(conteudo, fg_color="transparent")
aba_sobreposicao = ctk.CTkFrame(conteudo, fg_color="transparent")
aba_jogos = ctk.CTkFrame(conteudo, fg_color="transparent")
aba_desempenho = ctk.CTkFrame(conteudo, fg_color="transparent")

ctk.CTkLabel(aba_desempenho, text="Em breve: perfis de desempenho", text_color="gray").pack(anchor="w", padx=6)


# ----- Aba Início: cartões -----
linha_cartoes = ctk.CTkFrame(aba_inicio, fg_color="transparent")
linha_cartoes.pack(fill="x")


def criar_cartao(nome, detalhe):
    cartao = ctk.CTkFrame(linha_cartoes, fg_color=CARTAO, corner_radius=12)
    cartao.pack(side="left", fill="both", expand=True, padx=6)
    ctk.CTkLabel(cartao, text=nome, font=("Segoe UI", 13), text_color="gray").pack(anchor="w", padx=18, pady=(16, 0))
    valor = ctk.CTkLabel(cartao, text="--", font=("Segoe UI", 36, "bold"), text_color="white")
    valor.pack(anchor="w", padx=18, pady=8)
    ctk.CTkLabel(cartao, text=detalhe, font=("Segoe UI", 12), text_color="gray", wraplength=160, justify="left").pack(anchor="w", padx=18, pady=(0, 16))
    return valor


valor_cpu = criar_cartao("Processador", nome_da_peca(cpu))
valor_gpu = criar_cartao("Placa de vídeo", nome_da_peca(gpu))
valor_ram = criar_cartao("Memória RAM em uso", f"{ram_gb:.1f} GB no total")


# ----- Aviso do driver e diagnóstico -----
def abrir_site_driver():
    webbrowser.open("https://pawnio.eu/")


def copiar_diagnostico():
    texto = f"CPU: {nome_da_peca(cpu)}\nGPU: {nome_da_peca(gpu)}\n"
    for peca in sensores.Hardware:
        for sensor in peca.Sensors:
            if str(sensor.SensorType) == "Temperature":
                texto += f"{peca.Name} | {sensor.Name} | {sensor.Value}\n"
    janela.clipboard_clear()
    janela.clipboard_append(texto)
    botao_diagnostico.configure(text="Copiado!")


aviso = ctk.CTkFrame(aba_inicio, fg_color=CARTAO, corner_radius=12)
ctk.CTkLabel(aviso, text="Para ver a temperatura do processador, instale o driver gratuito PawnIO e abra o app de novo.", font=("Segoe UI", 13), text_color="white", wraplength=600, justify="left").pack(anchor="w", padx=18, pady=(14, 8))
ctk.CTkButton(aviso, text="Abrir site do driver", command=abrir_site_driver, fg_color=ROXO, hover_color=ROXO_ESCURO).pack(anchor="w", padx=18, pady=(0, 14))

botao_diagnostico = ctk.CTkButton(aba_inicio, text="Copiar diagnóstico", command=copiar_diagnostico, fg_color=CARTAO, hover_color=ROXO)
botao_diagnostico.pack(side="bottom", anchor="w", padx=6, pady=16)
ctk.CTkLabel(menu, text=f"Versão {VERSAO}\nSensores por\nLibreHardwareMonitor", font=("Segoe UI", 11), text_color="gray", justify="left").pack(side="bottom", anchor="w", padx=16, pady=12)

# ----- Aba Histórico -----
leitor = LeitorDeProcessos()
leitor.ler()  # a primeira leitura só serve de ponto de partida
leitor_gpu = LeitorDaGpu()
leitor_gpu.ler(leitor.nomes)
psutil.cpu_percent()
historico = AbaHistorico(aba_historico, ROXO, ROXO_ESCURO)

# ----- Sobreposição -----
sobreposicao = Sobreposicao(janela, aba_sobreposicao, ROXO, ROXO_ESCURO)


# ----- Trocar de aba -----
def trocar_aba(texto, aba, botao):
    titulo.configure(text=texto)
    for outra in [aba_inicio, aba_historico, aba_sobreposicao, aba_jogos, aba_desempenho]:
        outra.pack_forget()
    aba.pack(fill="x", padx=24)
    for outro in [botao_inicio, botao_historico, botao_sobreposicao, botao_jogos, botao_desempenho]:
        outro.configure(fg_color="transparent")
    botao.configure(fg_color=ROXO)


def abrir_inicio():
    trocar_aba("Início", aba_inicio, botao_inicio)


def abrir_historico():
    trocar_aba("Histórico", aba_historico, botao_historico)
    historico.desenhar()


def abrir_sobreposicao():
    trocar_aba("Sobreposição", aba_sobreposicao, botao_sobreposicao)


def abrir_jogos():
    trocar_aba("Jogos", aba_jogos, botao_jogos)


def abrir_desempenho():
    trocar_aba("Desempenho", aba_desempenho, botao_desempenho)


# ----- Botões do menu -----
def criar_botao(texto, comando):
    botao = ctk.CTkButton(menu, text=texto, command=comando, fg_color="transparent", hover_color=ROXO, text_color="white", anchor="w", height=40)
    botao.pack(fill="x", padx=10, pady=5)
    return botao


botao_inicio = criar_botao("Início", abrir_inicio)
botao_historico = criar_botao("Histórico", abrir_historico)
botao_sobreposicao = criar_botao("Sobreposição", abrir_sobreposicao)
botao_jogos = criar_botao("Jogos", abrir_jogos)
botao_desempenho = criar_botao("Desempenho", abrir_desempenho)


# ----- Atualizar os números -----
def escolher_cor(temperatura):
    if temperatura >= 80:
        return "#f87171"
    if temperatura >= 65:
        return "#fbbf24"
    return "#4ade80"


def mostrar_temperatura(nome, valor, linha, temperatura):
    if temperatura is None:
        texto = "--"
        cor = "gray"
    else:
        texto = f"{temperatura:.0f}°C"
        cor = escolher_cor(temperatura)
    valor.configure(text=texto, text_color=cor)
    linha.configure(text=f"{nome}: {texto}", fg=cor)


def atualizar():
    sensores.Update()
    ram = psutil.virtual_memory().percent
    valor_ram.configure(text=f"{ram:.0f}%")
    sobreposicao.linha_ram.configure(text=f"RAM: {ram:.0f}%")
    temperatura_cpu = ler_temperatura(cpu, NOMES_CPU)
    mostrar_temperatura("CPU", valor_cpu, sobreposicao.linha_cpu, temperatura_cpu)
    temperatura_gpu = ler_temperatura(gpu, NOMES_GPU)
    mostrar_temperatura("GPU", valor_gpu, sobreposicao.linha_gpu, temperatura_gpu)
    programas_cpu = leitor.ler()
    programas_gpu = leitor_gpu.ler(leitor.nomes)
    historico.guardar(temperatura_cpu, temperatura_gpu, psutil.cpu_percent(), leitor_gpu.uso_total, programas_cpu, programas_gpu)
    if temperatura_cpu is None:
        aviso.pack(fill="x", padx=6, pady=(16, 0))
    else:
        aviso.pack_forget()
    sobreposicao.posicionar()
    janela.after(INTERVALO * 1000, atualizar)


# ----- Recados de outras partes do app -----
# O ícone e o download rodam separados da janela, então deixam aqui o que ela deve fazer.
recados = queue.Queue()

# ----- Aba Jogos -----
AbaJogos(aba_jogos, recados, nome_da_peca(cpu), nome_da_peca(gpu), ROXO, ROXO_ESCURO)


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
    pergunta = ctk.CTkToplevel(janela, fg_color="#1b1b20")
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

    ctk.CTkLabel(pergunta, text="Deseja realmente fechar?", font=("Segoe UI", 18, "bold"), text_color="white").pack(anchor="w", padx=22, pady=(20, 4))
    ctk.CTkLabel(pergunta, text="Em segundo plano, a sobreposição continua ativa e o app fica perto do relógio.", font=("Segoe UI", 13), text_color="gray", wraplength=370, justify="left").pack(anchor="w", padx=22)
    linha = ctk.CTkFrame(pergunta, fg_color="transparent")
    linha.pack(side="bottom", fill="x", padx=22, pady=20)
    ctk.CTkButton(linha, text="Deixar em segundo plano", command=lambda: responder(ir_para_segundo_plano), fg_color=ROXO, hover_color=ROXO_ESCURO).pack(side="left")
    ctk.CTkButton(linha, text="Fechar", width=90, command=lambda: responder(fechar_de_vez), fg_color=CARTAO, hover_color="#3f3f4a").pack(side="right")
    pergunta.after(100, pergunta.grab_set)


janela.protocol("WM_DELETE_WINDOW", perguntar_ao_fechar)

# ----- Atualização pelo GitHub -----
botao_atualizar = ctk.CTkButton(menu, text="", fg_color=ROXO, hover_color=ROXO_ESCURO, height=40)


def oferecer(dados):
    botao_atualizar.configure(text=f"Atualizar para {dados['versao']}", state="normal", command=lambda: comecar_atualizacao(dados))
    botao_atualizar.pack(side="bottom", fill="x", padx=10, pady=5)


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

abrir_inicio()
atualizar()
ler_recados()
janela.mainloop()