import ctypes
import queue
import subprocess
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

import animacoes
import atualizador
import caixa_preta
import instalacao
import jogando
import tema
import travadas
from aba_configuracoes import AbaConfiguracoes
from aba_desempenho import AbaDesempenho
from aba_discos import AbaDiscos
from aba_guias import AbaGuias
from aba_partidas import AbaPartidas
from aba_quedas import AbaQuedas
from aba_temperaturas import AbaTemperaturas
from aba_travamentos import AbaTravamentos
from alerta import AvisoDeCalor, Faixa
from discos import Discos, escrever_uso
from fps import MedidorDeFps
from historico import INTERVALO, AbaHistorico
from inicio import AbaInicio
from jogos import AbaJogos
from partidas import Gravador
from placa import LeitorDaGpu
from processos import LeitorDeProcessos
from sobreposicao import Sobreposicao
from temperaturas import Temperaturas

VERSAO = "1.11.0"
ICONE = Path(__file__).parent / "icone.ico"
NO_EXE = getattr(sys, "frozen", False)
NA_BANDEJA = instalacao.SEGUNDO_PLANO in sys.argv  # aberto pelo Windows ao ligar o PC

# ----- Não deixar abrir o app duas vezes -----
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.CreateMutexW.restype = ctypes.c_void_p
trava = kernel32.CreateMutexW(None, False, "MonitorHardware_uKiRao")
ja_aberto = ctypes.get_last_error() == 183
# O segundo app aberto usa este sinal para pedir ao primeiro que mostre a janela.
kernel32.CreateEventW.restype = ctypes.c_void_p
sinal = ctypes.c_void_p(kernel32.CreateEventW(None, False, False, "MonitorHardware_uKiRao_abrir"))
ha_quem_ouca = ctypes.get_last_error() == 183
if ja_aberto and ha_quem_ouca:
    if not NA_BANDEJA:
        ctypes.windll.user32.AllowSetForegroundWindow(-1)
        kernel32.SetEvent(sinal)
    sys.exit()
if ja_aberto:  # é uma versão antiga, que não ouve o sinal
    aviso_inicial = tk.Tk()
    aviso_inicial.withdraw()
    messagebox.showinfo("Monitor de Hardware", "O app já está aberto. Procure o ícone roxo perto do relógio.")
    sys.exit()

# ----- Se abriram um .exe antigo, passa a vez para o instalado -----
if NO_EXE and instalacao.ha_um_mais_novo(VERSAO):
    kernel32.CloseHandle(ctypes.c_void_p(trava))
    kernel32.CloseHandle(sinal)
    subprocess.Popen([str(instalacao.exe_instalado()), *sys.argv[1:]], env=atualizador.ambiente_limpo())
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
discos = Discos()

# ----- Janela -----
ctk.set_appearance_mode("dark")
janela = ctk.CTk(fg_color=tema.FUNDO)
if NA_BANDEJA:
    janela.withdraw()
janela.title("Monitor de Hardware")
escala = ctk.ScalingTracker.get_window_scaling(janela)
escala_das_pecas = ctk.ScalingTracker.get_widget_scaling(janela)
altura = min(660, int((janela.winfo_screenheight() - 90) / escala))  # cabe também em telas pequenas
janela.geometry(f"1000x{altura}")
janela.minsize(1000, min(600, altura))
janela.iconbitmap(ICONE)

menu = ctk.CTkFrame(janela, width=208, corner_radius=0, fg_color=tema.LATERAL)
menu.pack(side="left", fill="y")
menu.pack_propagate(False)
tema.guardar_desenho(menu)

marca = tema.vazio(menu)
marca.pack(fill="x", padx=16, pady=(20, 18))
ctk.CTkLabel(marca, text="", image=ctk.CTkImage(Image.open(ICONE).convert("RGBA").resize((96, 96), Image.LANCZOS), size=(34, 34))).pack(side="left")
tema.texto(marca, "Monitor de\nHardware", 14, True, justify="left", height=36).pack(side="left", padx=10)

conteudo = ctk.CTkFrame(janela, corner_radius=0, fg_color=tema.FUNDO)
conteudo.pack(side="left", fill="both", expand=True)

# ----- Recados de outras partes do app -----
# O ícone e o download rodam separados da janela, então deixam aqui o que ela deve fazer.
recados = queue.Queue()

# ----- Trocar de aba -----
# Todas as abas ficam desenhadas uma atrás da outra. Trocar é só trazer a certa para a frente.
abas = {}  # nome: (tela, botão do menu, ícone, o que fazer ao abrir)
aba_aberta = None
marca_roxa = ctk.CTkFrame(menu, width=4, height=24, corner_radius=2, fg_color=tema.ROXO)  # desliza até a aba aberta
movimentos = []
espera_do_tamanho = None


def pintar_botao(nome, aberta):
    _, botao, icone_do_botao, _ = abas[nome]
    if aberta:
        botao.configure(fg_color=tema.ROXO_SUAVE, text_color=tema.TEXTO, image=tema.icone(icone_do_botao, 18, tema.ROXO_CLARO))
    else:
        botao.configure(fg_color="transparent", text_color=tema.CINZA, image=tema.icone(icone_do_botao, 18, tema.CINZA))


def colocar(tela):
    if not tela.winfo_manager():
        tela.place(relwidth=1, relheight=1)


def animar_troca(anterior, nome):
    """A aba nova surge por cima da outra enquanto a marca roxa desliza no menu."""
    tela, botao, *_ = abas[nome]
    linha = botao.master
    distancia = abas[anterior][1].master.winfo_y() - linha.winfo_y() if anterior is not None else 0
    distancia /= escala_das_pecas

    def mostrar(parte):
        tema.opacidade(tela, parte)
        if tela.winfo_manager():
            tela.place(relwidth=1, relheight=1, y=round(12 * (1 - parte)))

    if anterior is None:
        mostrar(1)
    else:
        movimentos.append(animacoes.animar(tela, mostrar, 170))
    tela.lift()
    marca_roxa.lift()
    movimentos.append(animacoes.animar(marca_roxa, lambda parte: marca_roxa.place(in_=linha, x=0, rely=0.5, y=distancia * (1 - parte), anchor="w"), 200))


def abrir(nome):
    global aba_aberta
    if nome == aba_aberta:
        return
    while movimentos:
        movimentos.pop().terminar()
    anterior, aba_aberta = aba_aberta, nome
    tela, *_, ao_abrir = abas[nome]
    colocar(tela)
    # Primeiro deixa a aba pronta lá atrás, depois mostra.
    if ao_abrir is not None:
        ao_abrir()
    janela.update_idletasks()
    animar_troca(anterior, nome)
    if anterior is not None:
        pintar_botao(anterior, False)
    pintar_botao(nome, True)
    janela.update_idletasks()


def na_tela(nome):
    """A aba está aberta e a janela não está minimizada nem em segundo plano."""
    return aba_aberta == nome and abas[nome][0].winfo_viewable()


def guardar_escondidas():
    """Tira as abas de trás enquanto a janela muda de tamanho, para só a da frente ser redesenhada."""
    global espera_do_tamanho
    for nome, (tela, *_) in abas.items():
        if nome != aba_aberta:
            tela.place_forget()
    if espera_do_tamanho is not None:
        janela.after_cancel(espera_do_tamanho)
    espera_do_tamanho = janela.after(300, esperar_parar)


def esperar_parar():
    """Redesenhar demora, então conta mais um pouco depois dele para ver se a janela parou mesmo."""
    global espera_do_tamanho
    espera_do_tamanho = janela.after(300, devolver_escondidas)


def devolver_escondidas():
    """Põe de volta uma aba por vez, atrás da que está aberta."""
    global espera_do_tamanho
    espera_do_tamanho = None
    if not conteudo.winfo_viewable():
        return
    for tela, *_ in abas.values():
        if not tela.winfo_manager():
            colocar(tela)
            tela.lower(abas[aba_aberta][0])
            espera_do_tamanho = janela.after(60, devolver_escondidas)
            return


def janela_sumiu(evento):
    """Minimizada ou na bandeja: tira as abas de trás, senão o Windows redesenha todas antes do menu quando ela volta."""
    if evento.widget is janela and aba_aberta is not None:
        guardar_escondidas()


def janela_apareceu(evento):
    if evento.widget is janela and aba_aberta is not None:
        guardar_escondidas()  # marca a volta delas para daqui a pouco


janela.bind("<Unmap>", janela_sumiu, add="+")
janela.bind("<Map>", janela_apareceu, add="+")

tamanho_da_janela = None


def janela_mudou(evento):
    global tamanho_da_janela
    if evento.widget is janela and (evento.width, evento.height) != tamanho_da_janela:
        tamanho_da_janela = evento.width, evento.height
        guardar_escondidas()


janela.bind("<Configure>", janela_mudou, add="+")


def criar_aba(nome, icone_do_botao, ao_abrir=None):
    """Cria a tela e o botão dela no menu."""
    linha = tema.vazio(menu)
    linha.pack(fill="x", pady=1)
    botao = animacoes.Botao(linha, text="  " + nome, command=lambda: abrir(nome), image=tema.icone(icone_do_botao, 18, tema.CINZA), anchor="w", height=32, corner_radius=10, font=tema.letra(14), fg_color="transparent", hover_color="#1c1c26", text_color=tema.CINZA)
    botao.pack(side="left", fill="x", expand=True, padx=12)
    tela = ctk.CTkFrame(conteudo, corner_radius=0, fg_color=tema.FUNDO)
    tema.guardar_desenho(tela)
    tema.texto(tela, nome, 26, True, height=36).pack(anchor="w", padx=26, pady=(22, 14))
    dentro = tema.vazio(tela)
    dentro.pack(fill="both", expand=True, padx=26)
    abas[nome] = (tela, botao, icone_do_botao, ao_abrir)
    return dentro


aba_inicio = criar_aba("Início", "inicio", lambda: mostrar_inicio())
aba_temperaturas = criar_aba("Temperaturas", "temperatura", lambda: escolhas.atualizar())
aba_discos = criar_aba("Discos", "discos", lambda: cartoes_dos_discos.atualizar())
aba_historico = criar_aba("Histórico", "historico", lambda: historico.desenhar())
aba_partidas = criar_aba("Partidas", "partidas", lambda: partidas.atualizar())
aba_travamentos = criar_aba("Travamentos", "travamentos", lambda: travamentos.atualizar())
aba_quedas = criar_aba("Desligamentos", "quedas")
aba_sobreposicao = criar_aba("Sobreposição", "sobreposicao")
aba_jogos = criar_aba("Jogos", "jogos", lambda: jogos.ao_abrir())
aba_guias = criar_aba("Guias", "guias", lambda: guias.ao_abrir())
aba_desempenho = criar_aba("Desempenho", "desempenho", lambda: desempenho.ao_abrir())
aba_configuracoes = criar_aba("Configurações", "ajustes")


def abrir_temperaturas():
    abrir("Temperaturas")


def abrir_discos():
    abrir("Discos")


def copiar_diagnostico():
    texto = f"Versão: {VERSAO}\nCPU: {nome_da_peca(cpu)}\nGPU: {nome_da_peca(gpu)}\n"
    for peca in sensores.Hardware:
        for sensor in peca.Sensors:
            if str(sensor.SensorType) == "Temperature":
                texto += f"{peca.Name} | {sensor.Name} | {sensor.Value}\n"
    for disco in discos.lista:
        texto += f"{disco.nome} | {disco.modelo} | {disco.tipo or '?'} | {escrever_uso(disco)}\n"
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
sobreposicao = Sobreposicao(janela, aba_sobreposicao, temperaturas, discos, abrir_temperaturas, abrir_discos)
cartoes_dos_discos = AbaDiscos(aba_discos, discos, sobreposicao.espiar_escolha)
escolhas = AbaTemperaturas(aba_temperaturas, temperaturas, sobreposicao.espiar_escolha)
jogos = AbaJogos(aba_jogos, recados, nome_da_peca(cpu), nome_da_peca(gpu))
guias = AbaGuias(aba_guias, recados)

desempenho = AbaDesempenho(aba_desempenho, janela, ICONE)
configuracoes = AbaConfiguracoes(aba_configuracoes, recados, VERSAO, NO_EXE)
faixa = Faixa(janela)
aviso_de_calor = AvisoDeCalor(aba_configuracoes, temperaturas, faixa)


# ----- Jogo aberto, FPS e partidas -----
def comecou_a_gravar(partida):
    faixa.mostrar(f"Gravando {partida.nome}", "gravar", tema.VERMELHO)


def salvou_partida(resumo):
    partidas.salvou(resumo)
    faixa.mostrar("Resumo salvo" if resumo["fps"] is None else f"Resumo salvo: {resumo['fps']} FPS em média", "partidas", tema.ROXO_CLARO)


detector = jogando.DetectorDeJogo()
medidor_de_fps = MedidorDeFps()
gravador_de_partidas = Gravador(comecou_a_gravar, salvou_partida)
partidas = AbaPartidas(aba_partidas, janela, ICONE, gravador_de_partidas)


def comecou_a_analisar(nome):
    faixa.mostrar(f"Analisando {nome}", "travamentos", tema.ROXO_CLARO)


def terminou_de_analisar(resultado, fechou):
    travamentos.terminou(resultado, fechou)
    if resultado is not None and not fechou:
        faixa.mostrar(f"Análise pronta: {resultado['titulo']}", "travamentos", tema.ROXO_CLARO)


analise = travadas.Analise(recados, temperaturas, memoria_da_placa(gpu) * 1024**2 if gpu is not None else 0, comecou_a_analisar, terminou_de_analisar)
travamentos = AbaTravamentos(aba_travamentos, recados, analise)


def ver_fps():
    """Só escuta o Windows quando alguém vai usar o FPS."""
    janela.after(1000, ver_fps)  # fica no começo: se uma leitura falhar, a próxima acontece
    if sobreposicao.quer_fps() or gravador_de_partidas.atual is not None or analise.coletor is not None:
        if medidor_de_fps.ligar():
            na_frente = jogando.programa_na_frente()
            alvo = detector.jogo[0] if detector.jogo is not None else na_frente
            if detector.jogo is None and leitor.nomes.get(alvo, "").lower() in jogando.NAO_SAO_JOGOS:
                alvo = None
            valor, tempos = medidor_de_fps.ler(alvo)
            sobreposicao.mostrar_fps(valor)
            analise.ver_quadros(alvo, na_frente, medidor_de_fps.horas)
            atual = gravador_de_partidas.atual
            if atual is not None and atual.numero == alvo == na_frente:  # minimizado, o jogo desenha menos de propósito
                atual.quadros(tempos)
    else:
        medidor_de_fps.desligar()

tema.texto(menu, f"Versão {VERSAO}\nSensores por\nLibreHardwareMonitor", 11, cor="#8b8b99", justify="left").pack(side="bottom", anchor="w", padx=18, pady=14)


# ----- Se o PC desligou sozinho da última vez -----
queda_nova = False


def achou_queda(relatorio):
    """Mostra na hora, ou avisa perto do relógio se o app estiver em segundo plano."""
    global queda_nova
    if icone is None:
        abrir("Desligamentos")
        return
    queda_nova = True
    try:
        icone.notify("Clique no ícone roxo para ver o que aconteceu.", f"Seu PC desligou sozinho: {relatorio['titulo']}")
    except Exception:
        pass  # sem aviso, ainda aparece quando a janela abrir


gravador = caixa_preta.Gravador()
desligamentos = AbaQuedas(aba_quedas, recados, achou_queda)


# ----- Atualizar os números -----
uso_agora = None  # o último uso lido, para o Início já abrir certo


def mostrar_inicio():
    if uso_agora is not None:
        inicio.mostrar_uso(*uso_agora)
    inicio.atualizar()


def atualizar():
    global uso_agora
    sensores.Update()
    temperaturas.atualizar()
    discos.atualizar()
    memoria = psutil.virtual_memory()
    programas_cpu = leitor.ler()
    programas_gpu = leitor_gpu.ler(leitor.nomes)
    uso_cpu = psutil.cpu_percent()
    historico.guardar(uso_cpu, leitor_gpu.uso_total, programas_cpu, programas_gpu)
    gravador.guardar(temperaturas.lista, uso_cpu, leitor_gpu.uso_total, memoria.percent, programas_cpu, programas_gpu)
    sobreposicao.atualizar(memoria.percent)
    jogo = detector.ler(leitor.nomes, leitor_gpu.processos)
    desempenho.vigiar(leitor.nomes, leitor.memorias, jogo)
    gravador_de_partidas.vigiar(detector.jogo, temperaturas, [uso_cpu, leitor_gpu.uso_total, memoria.percent])
    analise.vigiar(detector.jogo)
    aviso_de_calor.vigiar()
    uso_agora = [uso_cpu, leitor_gpu.uso_total, memoria.percent], f"{memoria.used / 1024**3:.1f} de {memoria.total / 1024**3:.1f} GB"
    if na_tela("Histórico"):
        historico.desenhar()
    if na_tela("Início"):
        mostrar_inicio()
    if na_tela("Temperaturas"):
        escolhas.atualizar()
    if na_tela("Discos"):
        cartoes_dos_discos.atualizar()
    if na_tela("Partidas"):
        partidas.atualizar()
    if na_tela("Travamentos"):
        travamentos.atualizar()
    if na_tela("Desempenho"):
        desempenho.atualizar()
    janela.after(INTERVALO * 1000, atualizar)


# ----- Ler os recados -----
def ler_recados():
    while not recados.empty():
        funcao = recados.get()
        funcao()
    if kernel32.WaitForSingleObject(sinal, 0) == 0:
        voltar()
    janela.after(200, ler_recados)


# ----- Segundo plano -----
icone = None


def fechar_de_vez():
    desempenho.desfazer()
    gravador_de_partidas.terminar()
    medidor_de_fps.desligar()
    gravador.terminar()
    if icone is not None:
        icone.stop()
    janela.destroy()


def voltar():
    global icone, queda_nova
    if icone is not None:
        icone.stop()
        icone = None
    if queda_nova:
        queda_nova = False
        abrir("Desligamentos")
    janela.deiconify()
    janela.lift()
    janela.focus_force()
    janela.after(300, devolver_escondidas)
    janela.after(1500, jogos.ao_abrir)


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
    animacoes.surgir(pergunta)
    pergunta.after(100, pergunta.grab_set)


janela.protocol("WM_DELETE_WINDOW", perguntar_ao_fechar)

# ----- Atualização pelo GitHub -----
PAGINA = f"https://github.com/{atualizador.REPO}/releases/latest"
baixando = False
volta_ao_normal = None  # agendamento que tira o aviso do botão


def mudar_botao(texto, comando=None, destaque=False):
    """O mesmo botão verifica, avisa e atualiza. Sem comando, ele fica desligado."""
    global volta_ao_normal
    if volta_ao_normal is not None:
        janela.after_cancel(volta_ao_normal)
        volta_ao_normal = None
    botao_atualizar.configure(
        text=texto, command=comando, state="disabled" if comando is None else "normal",
        fg_color=tema.ROXO if destaque else tema.CARTAO, image=tema.icone("baixar" if destaque else "verificar", 15),
    )


def botao_normal():
    mudar_botao("Verificar atualização", verificar)


def avisar_no_botao(texto):
    global volta_ao_normal
    mudar_botao(texto)
    volta_ao_normal = janela.after(4000, botao_normal)


botao_atualizar = tema.botao(menu, "", None, height=36, text_color_disabled=tema.TEXTO)
botao_atualizar.pack(side="bottom", fill="x", padx=12, pady=5)


def oferecer(dados):
    if baixando:
        return
    if NO_EXE:
        mudar_botao(f"Atualizar para {dados['versao']}", lambda: comecar_atualizacao(dados), True)
    else:  # rodando pelo código não há .exe para trocar
        mudar_botao(f"Baixar a {dados['versao']}", lambda: webbrowser.open(PAGINA), True)


def verificar():
    mudar_botao("Verificando...")
    threading.Thread(target=procurar_atualizacao, args=(True,), daemon=True).start()


def procurar_atualizacao(avisar=False):
    """Ao abrir, o app procura calado. Pelo botão, ele também avisa quando não há nada novo."""
    try:
        dados = atualizador.procurar(VERSAO)
    except Exception:  # sem internet ou GitHub fora do ar
        if avisar:
            recados.put(lambda: avisar_no_botao("Sem conexão"))
        return
    if dados is not None:
        recados.put(lambda: oferecer(dados))
    elif avisar:
        recados.put(lambda: avisar_no_botao("Já está atualizado"))


def mostrar_progresso(porcento):
    recados.put(lambda: botao_atualizar.configure(text=f"Baixando {porcento}%"))


def terminar_atualizacao(novo, dados):
    try:
        atualizador.trocar(novo)
    except OSError:
        falhou(dados)
        return
    kernel32.CloseHandle(ctypes.c_void_p(trava))
    kernel32.CloseHandle(sinal)
    atualizador.abrir_de_novo()
    fechar_de_vez()


def falhou(dados):
    global baixando
    baixando = False
    mudar_botao("Falhou, tentar de novo", lambda: comecar_atualizacao(dados), True)


def baixar_atualizacao(dados):
    try:
        novo = atualizador.baixar(dados, mostrar_progresso)
    except Exception:
        recados.put(lambda: falhou(dados))
        return
    recados.put(lambda: terminar_atualizacao(novo, dados))


def comecar_atualizacao(dados):
    global baixando
    baixando = True
    mudar_botao("Baixando...", destaque=True)
    threading.Thread(target=baixar_atualizacao, args=(dados,), daemon=True).start()


botao_normal()
if NO_EXE:
    janela.after(5000, atualizador.limpar)
    threading.Thread(target=procurar_atualizacao, daemon=True).start()

abrir("Início")
atualizar()
ler_recados()
ver_fps()
if NA_BANDEJA:
    ir_para_segundo_plano()
else:
    janela.after(1500, jogos.ao_abrir)  # já deixa as capas prontas
janela.after(50, lambda: tema.pintar_barra_do_titulo(janela, tema.LATERAL))
janela.mainloop()