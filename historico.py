"""Guarda as últimas horas de temperatura e desenha o gráfico."""
import array
import collections
import math
import time
import tkinter as tk

import customtkinter as ctk
from PIL import ImageTk

import config
import desenhos
import tema

INTERVALO = 2  # segundos entre uma leitura e outra
HORAS_GUARDADAS = 6
PERIODOS = {"10 minutos": 600, "1 hora": 3600, "6 horas": 6 * 3600}

COR_CPU = "#8b5cf6"
COR_GPU = "#0d9488"
CORES = {"cpu": COR_CPU, "gpu": COR_GPU}
GRADE = "#31313d"
FONTE = ("Segoe UI", 9)

# Um momento é uma linha do histórico: a hora e tudo que estava acontecendo nela.
# "leituras" tem todas as temperaturas, na mesma ordem de AbaHistorico.chaves.
Momento = collections.namedtuple("Momento", "hora leituras uso_cpu uso_gpu programas_cpu programas_gpu")


class AbaHistorico:
    def __init__(self, aba, temperaturas):
        self.temperaturas = temperaturas
        self.momentos = collections.deque(maxlen=HORAS_GUARDADAS * 3600 // INTERVALO)
        self.chaves = {}  # chave da temperatura: posição dela em "leituras"
        guardado = config.ler().get("historico")
        self.escolhidas = {tipo: guardado.get(tipo) if isinstance(guardado, dict) else None for tipo in ("cpu", "gpu")}
        self.pontos = []  # (x na tela, momento) do que está desenhado
        self.fixado = None  # momento em que o usuário clicou
        self.apontado = None  # momento embaixo do mouse
        self.escala = None  # funções que transformam hora e temperatura em lugar na tela
        self.imagem = None

        # ----- Linha de cima: período e qual temperatura cada linha mostra -----
        topo = tema.vazio(aba)
        topo.pack(fill="x", pady=(0, 10))
        self.periodo = ctk.CTkSegmentedButton(topo, values=list(PERIODOS), command=lambda escolha: self.desenhar(), font=tema.letra(13), height=32, corner_radius=9, fg_color=tema.CARTAO, unselected_color=tema.CARTAO, unselected_hover_color=tema.CARTAO_ALTO, selected_color=tema.ROXO, selected_hover_color=tema.ROXO_ESCURO, text_color=tema.TEXTO)
        self.periodo.set("10 minutos")
        self.periodo.pack(side="left")
        self.menus = {}
        for tipo in ("gpu", "cpu"):
            menu = ctk.CTkOptionMenu(topo, values=["--"], width=172, dynamic_resizing=False, height=32, corner_radius=9, font=tema.letra(13), dropdown_font=tema.letra(13), fg_color=tema.CARTAO, button_color=tema.CARTAO, button_hover_color=tema.CARTAO_ALTO, dropdown_fg_color=tema.CARTAO, dropdown_hover_color=tema.ROXO_ESCURO, text_color=tema.TEXTO, command=lambda nome, tipo=tipo: self.escolheu(tipo, nome))
            menu.pack(side="right")
            ctk.CTkFrame(topo, width=16, height=4, fg_color=CORES[tipo], corner_radius=2).pack(side="right", padx=(12, 6))
            self.menus[tipo] = menu

        # ----- Gráfico -----
        moldura = tema.cartao(aba, height=250)
        moldura.pack(fill="x")
        moldura.pack_propagate(False)
        self.quadro = tk.Canvas(moldura, bg=tema.CARTAO, highlightthickness=0, cursor="crosshair")
        self.quadro.pack(fill="both", expand=True, padx=12, pady=12)
        self.quadro.bind("<Configure>", lambda evento: self.desenhar())
        self.quadro.bind("<Motion>", self.mouse_andou)
        self.quadro.bind("<Leave>", self.mouse_saiu)
        self.quadro.bind("<Button-1>", self.clicou)

        # ----- Detalhes do momento -----
        detalhes = tema.cartao(aba)
        detalhes.pack(fill="x", pady=(12, 16))
        cabeca = tema.vazio(detalhes)
        cabeca.pack(fill="x", padx=18, pady=(12, 0))
        self.resumo = tema.texto(cabeca, "", 15, True)
        self.resumo.pack(side="left")
        for tipo, nome in [("gpu", "Pico da placa"), ("cpu", "Pico do processador")]:
            tema.botao(cabeca, nome, lambda tipo=tipo: self.ver_pico(tipo), nome_do_icone="pico", height=28, width=90, font=tema.letra(12)).pack(side="right", padx=(8, 0))
        self.dica = tema.texto(detalhes, "", 12, cor=tema.CINZA)
        self.dica.pack(anchor="w", padx=18)
        colunas = tema.vazio(detalhes)
        colunas.pack(fill="x", padx=18, pady=(6, 14))
        colunas.grid_columnconfigure((0, 1), weight=1, uniform="metade")
        self.lista_cpu = self.criar_lista(colunas, 0, COR_CPU)
        self.lista_gpu = self.criar_lista(colunas, 1, COR_GPU)
        temperaturas.ao_mudar_lista.append(self.preencher_menus)
        temperaturas.ao_mudar_escolhas.append(self.desenhar)
        self.preencher_menus()

    # ----- Qual temperatura cada linha mostra -----
    def item(self, tipo):
        """A temperatura escolhida para a linha, ou a principal se a pessoa não escolheu."""
        return self.temperaturas.achar(self.escolhidas[tipo]) or self.temperaturas.principal(tipo)

    def preencher_menus(self):
        for tipo, menu in self.menus.items():
            nomes = [t.nome for t in self.temperaturas.lista if t.tipo == tipo]
            menu.configure(values=nomes or ["Não encontrado"])
            item = self.item(tipo)
            menu.set(item.nome if item else "Não encontrado")

    def escolheu(self, tipo, nome):
        item = next((t for t in self.temperaturas.lista if t.tipo == tipo and t.nome == nome), None)
        if item:
            self.escolhidas[tipo] = item.chave
            config.salvar({"historico": self.escolhidas})
            self.menus[tipo].set(item.nome)
        self.fixado = None
        self.desenhar()

    def valor(self, momento, chave):
        posicao = self.chaves.get(chave)
        if posicao is None or posicao >= len(momento.leituras) or math.isnan(momento.leituras[posicao]):
            return None
        return momento.leituras[posicao]

    def valor_de(self, momento, tipo):
        item = self.item(tipo)
        return self.valor(momento, item.chave) if item else None

    def criar_lista(self, colunas, numero, cor):
        """Uma coluna com título e 5 linhas de programa. Devolve os textos para trocar depois."""
        coluna = ctk.CTkFrame(colunas, fg_color="transparent")
        coluna.grid(row=0, column=numero, sticky="ew", padx=(0, 14) if numero == 0 else (14, 0))
        textos = []
        for i in range(6):
            linha = tema.vazio(coluna, height=20)
            linha.pack(fill="x", pady=(0, 3 if i == 0 else 0))
            if i == 0:
                ctk.CTkFrame(linha, width=16, height=4, fg_color=cor, corner_radius=2).pack(side="left", padx=(0, 8))
            nome = tema.texto(linha, "", 13 if i == 0 else 12, i == 0, tema.TEXTO if i == 0 else tema.CINZA)
            nome.pack(side="left")
            valor = tema.texto(linha, "", 13 if i == 0 else 12, i == 0)
            valor.pack(side="right")
            textos.append((nome, valor))
        return textos

    # ----- Guardar -----
    def guardar(self, uso_cpu, uso_gpu, programas_cpu, programas_gpu):
        for item in self.temperaturas.lista:
            self.chaves.setdefault(item.chave, len(self.chaves))
        leituras = array.array("f", [math.nan] * len(self.chaves))  # ocupa bem menos memória que uma lista
        for item in self.temperaturas.lista:
            if item.valor is not None:
                leituras[self.chaves[item.chave]] = item.valor
        self.momentos.append(Momento(time.time(), leituras, uso_cpu, uso_gpu, programas_cpu, programas_gpu))
        if self.quadro.winfo_viewable():  # só gasta tempo desenhando se a aba estiver aberta
            self.desenhar()

    def ultimos(self, chave, segundos):
        """Os valores mais recentes: [(posição de 0 a 1, valor), ...]. Serve aos gráficos do Início."""
        agora = time.time()
        pontos = []
        for momento in reversed(self.momentos):
            if momento.hora < agora - segundos:
                break
            pontos.append((1 - (agora - momento.hora) / segundos, self.valor(momento, chave)))
        return pontos[::-1]

    def visiveis(self):
        comeco = time.time() - PERIODOS[self.periodo.get()]
        return [momento for momento in self.momentos if momento.hora >= comeco]

    # ----- Desenhar -----
    def desenhar(self):
        """Refaz o gráfico inteiro. Quando só o mouse anda, basta desenhar_cursor()."""
        q = self.quadro
        largura, altura = q.winfo_width(), q.winfo_height()
        esquerda, direita, cima, baixo = 38, largura - 8, 10, altura - 24
        if direita - esquerda < 50 or baixo - cima < 50:
            return
        q.delete("all")
        self.pontos = []
        self.escala = None
        itens = {tipo: self.item(tipo) for tipo in ("cpu", "gpu")}
        # (momento, temperatura da linha da CPU, temperatura da linha da GPU)
        leituras = [(m, *(self.valor(m, item.chave) if item else None for item in itens.values())) for m in self.visiveis()]
        temperaturas = [t for _, *par in leituras for t in par if t is not None]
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
            q.create_text(esquerda - 8, y_de(temperatura), text=f"{temperatura}°", anchor="e", fill=tema.CINZA, font=FONTE)
        for parte in range(5):
            hora = fim - duracao * (4 - parte) / 4
            lado = {0: "nw", 4: "ne"}.get(parte, "n")
            q.create_text(x_de(hora), baixo + 7, text=time.strftime("%H:%M", time.localtime(hora)), anchor=lado, fill=tema.CINZA, font=FONTE)

        if not temperaturas:
            q.create_text((esquerda + direita) / 2, (cima + baixo) / 2, text="Juntando as primeiras leituras...", fill=tema.CINZA, font=("Segoe UI", 11))
            self.mostrar_detalhes()
            return

        # Com muitas leituras, junta as que caem no mesmo pedacinho da tela e fica com a mais quente.
        grupos = collections.OrderedDict()
        for leitura in leituras:
            grupos.setdefault(int(leitura[0].hora * (direita - esquerda) / duracao / 2), []).append(leitura)
        limite = max(INTERVALO * 5, 2.5 * 2 * duracao / (direita - esquerda))
        series = []
        for coluna, cor in [(2, COR_GPU), (1, COR_CPU)]:
            series.append((cor, self.trechos(grupos.values(), coluna, limite, lambda hora: x_de(hora) - esquerda, y_de)))
        self.imagem = ImageTk.PhotoImage(desenhos.linhas((direita - esquerda + 2, baixo), series, 60), master=q)
        q.create_image(esquerda, 0, image=self.imagem, anchor="nw")
        alta = self.temperaturas.limites["alta"]
        if menor < alta < maior:
            q.create_line(esquerda, y_de(alta), direita, y_de(alta), fill=tema.CINZA, dash=(6, 4))
            q.create_text(esquerda + 6, y_de(alta) - 3, text=f"Alta ({alta}°C)", anchor="sw", fill=tema.CINZA, font=FONTE)
        for grupo in grupos.values():
            quente = max(grupo, key=lambda leitura: max(leitura[1] or 0, leitura[2] or 0))[0]
            self.pontos.append((x_de(quente.hora), quente))
        self.escala = (x_de, y_de, cima, baixo, fim - duracao)
        self.desenhar_cursor()

    def desenhar_cursor(self):
        q = self.quadro
        q.delete("cursor")
        escolhido = self.apontado or self.fixado
        if escolhido is not None and self.escala is not None:
            x_de, y_de, cima, baixo, comeco = self.escala
            if escolhido.hora >= comeco:
                x = x_de(escolhido.hora)
                q.create_line(x, cima, x, baixo, fill="white", tags="cursor")
                for tipo in ("gpu", "cpu"):
                    temperatura = self.valor_de(escolhido, tipo)
                    if temperatura is not None:
                        y = y_de(temperatura)
                        q.create_oval(x - 5, y - 5, x + 5, y + 5, fill=CORES[tipo], outline="white", width=2, tags="cursor")
        self.mostrar_detalhes()

    def trechos(self, grupos, coluna, limite, x_de, y_de):
        """Os pontos de uma linha, em pedaços: sem leitura ou com um buraco no tempo (PC suspenso), ela é interrompida."""
        pedacos = [[]]
        ultima_hora = None
        for grupo in grupos:
            leitura = max(grupo, key=lambda item: item[coluna] or 0)
            momento, temperatura = leitura[0], leitura[coluna]
            if temperatura is None or (ultima_hora is not None and momento.hora - ultima_hora > limite):
                pedacos.append([])
            if temperatura is not None:
                pedacos[-1].append((x_de(momento.hora), y_de(temperatura)))
            ultima_hora = momento.hora
        return pedacos

    # ----- Detalhes -----
    def mostrar_detalhes(self):
        momento = self.apontado or self.fixado
        if momento is None and self.momentos:
            momento = self.momentos[-1]
        if momento is None:
            return
        partes = [time.strftime("%H:%M:%S", time.localtime(momento.hora))]
        for tipo in ("cpu", "gpu"):
            temperatura = self.valor_de(momento, tipo)
            if temperatura is not None:
                partes.append(f"{self.item(tipo).curto} {temperatura:.0f}°C")
        self.resumo.configure(text="   ·   ".join(partes))
        if self.apontado is None and self.fixado is None:
            self.dica.configure(text="Agora. Passe o mouse no gráfico para ver outro momento, ou clique para fixar.")
        elif self.apontado is None:
            self.dica.configure(text="Momento fixado. Clique nele de novo para soltar.")
        else:
            self.dica.configure(text="Programas que mais usavam o PC neste momento:")
        self.preencher_lista(self.lista_cpu, "Processador", momento.uso_cpu, momento.programas_cpu)
        self.preencher_lista(self.lista_gpu, "Placa de vídeo", momento.uso_gpu, momento.programas_gpu)

    def preencher_lista(self, textos, titulo, uso_total, programas):
        total = "--" if uso_total is None else f"{uso_total:.0f}%"
        conteudo = [(titulo, total)] + [(programa, f"{uso:.1f}%") for programa, uso in programas]
        for i, (nome, valor) in enumerate(textos):
            esquerda, direita = conteudo[i] if i < len(conteudo) else ("", "")
            nome.configure(text=esquerda)
            valor.configure(text=direita)

    # ----- Mouse e botões -----
    def mais_perto(self, x):
        if not self.pontos:
            return None
        return min(self.pontos, key=lambda ponto: abs(ponto[0] - x))[1]

    def mouse_andou(self, evento):
        self.apontado = self.mais_perto(evento.x)
        self.desenhar_cursor()

    def mouse_saiu(self, evento):
        self.apontado = None
        self.desenhar_cursor()

    def clicou(self, evento):
        momento = self.mais_perto(evento.x)
        self.fixado = None if momento is self.fixado else momento
        self.desenhar()

    def ver_pico(self, tipo):
        com_leitura = [m for m in self.visiveis() if self.valor_de(m, tipo) is not None]
        if com_leitura:
            self.fixado = max(com_leitura, key=lambda m: self.valor_de(m, tipo))
        self.desenhar()
