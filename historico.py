"""Guarda as últimas horas de temperatura e desenha o gráfico."""
import collections
import time
import tkinter as tk

import customtkinter as ctk

INTERVALO = 2  # segundos entre uma leitura e outra
HORAS_GUARDADAS = 6
PERIODOS = {"10 minutos": 600, "1 hora": 3600, "6 horas": 6 * 3600}
QUENTE = 80

COR_CPU = "#8b5cf6"
COR_GPU = "#0d9488"
FUNDO = "#26262e"
GRADE = "#3a3a44"
TEXTO = "#b4b4be"
FONTE = ("Segoe UI", 9)

# Um momento é uma linha do histórico: a hora e tudo que estava acontecendo nela.
Momento = collections.namedtuple("Momento", "hora cpu gpu uso programas")


class AbaHistorico:
    def __init__(self, aba, cor_destaque, cor_destaque_escura):
        self.momentos = collections.deque(maxlen=HORAS_GUARDADAS * 3600 // INTERVALO)
        self.pontos = []  # (x na tela, momento) do que está desenhado
        self.fixado = None  # momento em que o usuário clicou
        self.apontado = None  # momento embaixo do mouse

        # ----- Linha de cima: período, pico e legenda -----
        topo = ctk.CTkFrame(aba, fg_color="transparent")
        topo.pack(fill="x", padx=6, pady=(0, 8))
        self.periodo = ctk.CTkSegmentedButton(topo, values=list(PERIODOS), command=self.mudar_periodo, selected_color=cor_destaque, selected_hover_color=cor_destaque_escura)
        self.periodo.set("10 minutos")
        self.periodo.pack(side="left")
        ctk.CTkButton(topo, text="Ver o pico", width=90, command=self.ver_pico, fg_color=FUNDO, hover_color=cor_destaque_escura).pack(side="left", padx=8)
        for nome, cor in [("GPU", COR_GPU), ("CPU", COR_CPU)]:
            ctk.CTkLabel(topo, text=nome, font=("Segoe UI", 13), text_color="white").pack(side="right", padx=(6, 8))
            ctk.CTkFrame(topo, width=18, height=3, fg_color=cor, corner_radius=1).pack(side="right")

        # ----- Gráfico -----
        moldura = ctk.CTkFrame(aba, fg_color=FUNDO, corner_radius=12, height=225)
        moldura.pack(fill="x", padx=6)
        moldura.pack_propagate(False)
        self.quadro = tk.Canvas(moldura, bg=FUNDO, highlightthickness=0, cursor="crosshair")
        self.quadro.pack(fill="both", expand=True, padx=10, pady=10)
        self.quadro.bind("<Configure>", lambda evento: self.desenhar())
        self.quadro.bind("<Motion>", self.mouse_andou)
        self.quadro.bind("<Leave>", self.mouse_saiu)
        self.quadro.bind("<Button-1>", self.clicou)

        # ----- Detalhes do momento -----
        detalhes = ctk.CTkFrame(aba, fg_color=FUNDO, corner_radius=12)
        detalhes.pack(fill="x", padx=6, pady=(10, 0))
        self.resumo = ctk.CTkLabel(detalhes, text="", font=("Segoe UI", 14, "bold"), text_color="white")
        self.resumo.pack(anchor="w", padx=16, pady=(8, 0))
        self.dica = ctk.CTkLabel(detalhes, text="", font=("Segoe UI", 12), text_color=TEXTO, height=18)
        self.dica.pack(anchor="w", padx=16)
        self.linhas = []
        for _ in range(5):
            linha = ctk.CTkFrame(detalhes, fg_color="transparent", height=20)
            linha.pack(fill="x", padx=16)
            nome = ctk.CTkLabel(linha, text="", font=("Segoe UI", 12), text_color="white", height=20)
            nome.pack(side="left")
            valor = ctk.CTkLabel(linha, text="", font=("Segoe UI", 12), text_color="white", height=20)
            valor.pack(side="right")
            self.linhas.append((nome, valor))
        ctk.CTkFrame(detalhes, fg_color="transparent", height=8).pack()

    # ----- Guardar -----
    def guardar(self, cpu, gpu, uso, programas):
        self.momentos.append(Momento(time.time(), cpu, gpu, uso, programas))
        if self.quadro.winfo_viewable():  # só gasta tempo desenhando se a aba estiver aberta
            self.desenhar()

    def visiveis(self):
        comeco = time.time() - PERIODOS[self.periodo.get()]
        return [momento for momento in self.momentos if momento.hora >= comeco]

    # ----- Desenhar -----
    def desenhar(self):
        q = self.quadro
        q.delete("all")
        largura, altura = q.winfo_width(), q.winfo_height()
        esquerda, direita, cima, baixo = 40, largura - 12, 12, altura - 24
        momentos = self.visiveis()
        self.pontos = []
        if direita - esquerda < 50 or baixo - cima < 50:
            return

        temperaturas = [t for m in momentos for t in (m.cpu, m.gpu) if t is not None]
        menor = min([30] + [int(t // 10) * 10 for t in temperaturas])
        maior = max([90] + [int(t // 10) * 10 + 10 for t in temperaturas])
        duracao = PERIODOS[self.periodo.get()]
        fim = time.time()

        def x_de(hora):
            return direita - (fim - hora) * (direita - esquerda) / duracao

        def y_de(temperatura):
            return baixo - (temperatura - menor) * (baixo - cima) / (maior - menor)

        for temperatura in range(menor, maior + 1, 20):
            q.create_line(esquerda, y_de(temperatura), direita, y_de(temperatura), fill=GRADE)
            q.create_text(esquerda - 6, y_de(temperatura), text=f"{temperatura}°", anchor="e", fill=TEXTO, font=FONTE)
        for parte in range(5):
            hora = fim - duracao * (4 - parte) / 4
            lado = {0: "nw", 4: "ne"}.get(parte, "n")
            q.create_text(x_de(hora), baixo + 6, text=time.strftime("%H:%M", time.localtime(hora)), anchor=lado, fill=TEXTO, font=FONTE)
        q.create_line(esquerda, y_de(QUENTE), direita, y_de(QUENTE), fill=TEXTO, dash=(6, 4))
        q.create_text(esquerda + 6, y_de(QUENTE) - 3, text=f"Quente ({QUENTE}°C)", anchor="sw", fill=TEXTO, font=FONTE)

        if not temperaturas:
            q.create_text((esquerda + direita) / 2, (cima + baixo) / 2, text="Juntando as primeiras leituras...", fill=TEXTO, font=("Segoe UI", 11))
            self.mostrar_detalhes()
            return

        # Com muitas leituras, junta as que caem no mesmo pedacinho da tela e fica com a mais quente.
        grupos = collections.OrderedDict()
        for momento in momentos:
            grupos.setdefault(int(momento.hora * (direita - esquerda) / duracao / 2), []).append(momento)
        limite = max(INTERVALO * 5, 2.5 * 2 * duracao / (direita - esquerda))
        for qual, cor in [("gpu", COR_GPU), ("cpu", COR_CPU)]:
            self.desenhar_linha(grupos.values(), qual, cor, limite, x_de, y_de)
        for grupo in grupos.values():
            quente = max(grupo, key=lambda m: max(m.cpu or 0, m.gpu or 0))
            self.pontos.append((x_de(quente.hora), quente))

        escolhido = self.apontado or self.fixado
        if escolhido is not None and escolhido.hora >= fim - duracao:
            x = x_de(escolhido.hora)
            q.create_line(x, cima, x, baixo, fill="white")
            for temperatura, cor in [(escolhido.gpu, COR_GPU), (escolhido.cpu, COR_CPU)]:
                if temperatura is not None:
                    y = y_de(temperatura)
                    q.create_oval(x - 5, y - 5, x + 5, y + 5, fill=cor, outline=FUNDO, width=2)
        self.mostrar_detalhes()

    def desenhar_linha(self, grupos, qual, cor, limite, x_de, y_de):
        trecho = []
        ultima_hora = None

        def terminar():
            if len(trecho) >= 4:
                self.quadro.create_line(*trecho, fill=cor, width=2, joinstyle="round", capstyle="round")
            trecho.clear()

        for grupo in grupos:
            momento = max(grupo, key=lambda m: getattr(m, qual) or 0)
            temperatura = getattr(momento, qual)
            # Sem leitura ou com um buraco no tempo (PC suspenso), a linha é interrompida.
            if temperatura is None or (ultima_hora is not None and momento.hora - ultima_hora > limite):
                terminar()
            if temperatura is not None:
                trecho.extend([x_de(momento.hora), y_de(temperatura)])
            ultima_hora = momento.hora
        terminar()

    # ----- Detalhes -----
    def mostrar_detalhes(self):
        momento = self.apontado or self.fixado
        if momento is None and self.momentos:
            momento = self.momentos[-1]
        if momento is None:
            return
        partes = [time.strftime("%H:%M:%S", time.localtime(momento.hora))]
        if momento.cpu is not None:
            partes.append(f"CPU {momento.cpu:.0f}°C")
        if momento.gpu is not None:
            partes.append(f"GPU {momento.gpu:.0f}°C")
        partes.append(f"Processador {momento.uso:.0f}% em uso")
        self.resumo.configure(text="   ·   ".join(partes))
        if self.apontado is None and self.fixado is None:
            self.dica.configure(text="Agora. Passe o mouse no gráfico para ver outro momento, ou clique para fixar.")
        elif self.apontado is None:
            self.dica.configure(text="Momento fixado. Clique nele de novo para soltar.")
        else:
            self.dica.configure(text="Programas que mais usavam o processador neste momento:")
        for i, (nome, valor) in enumerate(self.linhas):
            if i < len(momento.programas):
                programa, uso = momento.programas[i]
                nome.configure(text=programa)
                valor.configure(text=f"{uso:.1f}%")
            else:
                nome.configure(text="")
                valor.configure(text="")

    # ----- Mouse e botões -----
    def mais_perto(self, x):
        if not self.pontos:
            return None
        return min(self.pontos, key=lambda ponto: abs(ponto[0] - x))[1]

    def mouse_andou(self, evento):
        self.apontado = self.mais_perto(evento.x)
        self.desenhar()

    def mouse_saiu(self, evento):
        self.apontado = None
        self.desenhar()

    def clicou(self, evento):
        momento = self.mais_perto(evento.x)
        self.fixado = None if momento is self.fixado else momento
        self.desenhar()

    def mudar_periodo(self, escolha):
        self.desenhar()

    def ver_pico(self):
        momentos = self.visiveis()
        com_cpu = [m for m in momentos if m.cpu is not None]
        com_gpu = [m for m in momentos if m.gpu is not None]
        if com_cpu:
            self.fixado = max(com_cpu, key=lambda m: m.cpu)
        elif com_gpu:
            self.fixado = max(com_gpu, key=lambda m: m.gpu)
        self.desenhar()
