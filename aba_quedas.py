"""Aba Desligamentos: por que o PC desligou sozinho e como ele estava nos últimos minutos."""
import threading
import time
import tkinter as tk

import customtkinter as ctk
from PIL import ImageTk

import caixa_preta
import desenhos
import quedas
import tema
from historico import CORES, FONTE, GRADE

CONFERIR_DE_NOVO = 180_000  # o Windows leva alguns minutos para anotar uma tela azul


class AbaQuedas:
    def __init__(self, aba, recados, ao_achar):
        self.aba, self.recados, self.ao_achar = aba, recados, ao_achar
        self.relatorios = quedas.ler_guardados()
        self.aberto = None
        self.botoes = {}
        self.imagem = None
        self.gravacao = caixa_preta.ler_ultima()

        aba.grid_columnconfigure(1, weight=1)
        aba.grid_rowconfigure(0, weight=1)
        self.lista = tema.rolagem(aba, width=196)
        self.lista.grid(row=0, column=0, sticky="nsew", padx=(0, 10), pady=(0, 16))
        self.cartao = tema.cartao(aba)
        self.cartao.grid(row=0, column=1, sticky="nsew", pady=(0, 16))
        self.mostrar_lista()
        self.procurar()
        aba.after(CONFERIR_DE_NOVO, self.procurar)

    # ----- Procurar -----
    def procurar(self):
        def fazer():
            try:
                todos, novos = quedas.analisar(self.gravacao)
            except Exception:
                return  # sem acesso ao registro do Windows: ficam os que já estavam guardados
            self.recados.put(lambda: self.chegou(todos, novos))

        threading.Thread(target=fazer, daemon=True).start()

    def chegou(self, todos, novos):
        if todos != self.relatorios:
            self.relatorios = todos
            if novos:
                self.aberto = novos[0]["id"]
            self.mostrar_lista()
        if novos:
            self.ao_achar(novos[0])

    # ----- Lista -----
    def mostrar_lista(self):
        for item in self.lista.winfo_children():
            item.destroy()
        self.botoes = {}
        for r in self.relatorios:
            quando = time.strftime("%d/%m às %H:%M", time.localtime(r["hora"]))
            botao = tema.botao(self.lista, f"{quando}\n{r['titulo']}", lambda r=r: self.mostrar(r), height=52, anchor="w", corner_radius=12, border_width=1, border_color=tema.BORDA)
            botao._text_label.configure(justify="left")
            botao.pack(fill="x", pady=(0, 7))
            self.botoes[r["id"]] = botao
        escolhido = next((r for r in self.relatorios if r["id"] == self.aberto), self.relatorios[0] if self.relatorios else None)
        self.mostrar(escolhido)

    # ----- Detalhes -----
    def mostrar(self, r):
        for item in self.cartao.winfo_children():
            item.destroy()
        self.aberto = r["id"] if r else None
        for codigo, botao in self.botoes.items():
            botao.configure(fg_color=tema.ROXO if codigo == self.aberto else tema.CARTAO)
        if r is None:
            ctk.CTkLabel(self.cartao, text="", image=tema.icone("quedas", 40, tema.ROXO_CLARO)).pack(pady=(120, 10))
            tema.texto(self.cartao, "Nenhum desligamento inesperado", 18, True).pack()
            tema.texto(self.cartao, "Se o PC desligar sozinho, o motivo aparece aqui.", 13, cor=tema.CINZA).pack(pady=4)
            return
        topo = tema.vazio(self.cartao)
        topo.pack(fill="x", padx=18, pady=(14, 0))
        tema.texto(topo, r["titulo"], 20, True).pack(side="left")
        self.copiar = tema.botao(topo, "Copiar", lambda: self.copiar_texto(r), nome_do_icone="copiar", width=90, height=30)
        self.copiar.pack(side="right")
        tema.texto(self.cartao, time.strftime("%d/%m/%Y às %H:%M:%S", time.localtime(r["hora"])), 12, cor=tema.CINZA).pack(anchor="w", padx=18)
        tema.texto(self.cartao, r["texto"], 13, wraplength=470, justify="left").pack(anchor="w", padx=18, pady=(8, 8))
        if not r["gravado"]:
            tema.texto(self.cartao, "Sem temperaturas: o app não estava aberto.", 13, cor=tema.CINZA).pack(anchor="w", padx=18)
            return
        self.quadro = tk.Canvas(self.cartao, bg=tema.CARTAO, highlightthickness=0, height=150)
        self.quadro.pack(fill="x", padx=14)
        self.quadro.bind("<Configure>", lambda evento: self.desenhar(r["grafico"]))
        self.mostrar_tabelas(r)

    def mostrar_tabelas(self, r):
        baixo = tema.vazio(self.cartao)
        baixo.pack(fill="x", padx=18, pady=(8, 12))
        baixo.grid_columnconfigure((0, 1), weight=1, uniform="metade")
        esquerda = tema.vazio(baixo)
        esquerda.grid(row=0, column=0, sticky="new", padx=(0, 12))
        esquerda.grid_columnconfigure(0, weight=1)
        for coluna, titulo in enumerate(["Temperaturas", "No fim", "Máxima"]):
            tema.texto(esquerda, titulo, 12, True, cor=tema.CINZA).grid(row=0, column=coluna, sticky="w" if coluna == 0 else "e", padx=(0 if coluna == 0 else 10, 0))
        for i, (nome, fim, maior, perigo) in enumerate(r["temperaturas"][:7], 1):
            for coluna, conteudo in enumerate([nome, f"{fim:.0f}°C", f"{maior:.0f}°C"]):
                cor = tema.VERMELHO if perigo and coluna else tema.TEXTO
                tema.texto(esquerda, conteudo, 12, bool(coluna), cor).grid(row=i, column=coluna, sticky="w" if coluna == 0 else "e")
        direita = tema.vazio(baixo)
        direita.grid(row=0, column=1, sticky="new", padx=(12, 0))
        direita.grid_columnconfigure(0, weight=1)
        cpu, gpu, _ = r["uso"]
        linha = 0
        for titulo, uso, programas in [("Processador", cpu, r["programas_cpu"]), ("Placa de vídeo", gpu, r["programas_gpu"])]:
            for i, (nome, valor) in enumerate([(titulo, uso), *programas[:3]]):
                cor = tema.CINZA if i == 0 else tema.TEXTO
                tema.texto(direita, nome if len(nome) < 26 else nome[:24] + "...", 12, i == 0, cor).grid(row=linha, column=0, sticky="w")
                tema.texto(direita, "--" if valor is None else f"{valor}%", 12, True, cor).grid(row=linha, column=1, sticky="e")
                linha += 1

    def desenhar(self, pontos):
        q = self.quadro
        largura, altura = q.winfo_width(), q.winfo_height()
        esquerda, direita, cima, baixo = 34, largura - 8, 22, altura - 20
        if direita - esquerda < 50 or not pontos:
            return
        q.delete("all")
        valores = [v for _, *par in pontos for v in par if v is not None]
        menor, maior = min([30] + [int(v // 10) * 10 for v in valores]), max([90] + [int(v // 10) * 10 + 10 for v in valores])
        total = max(60, -pontos[0][0])

        def y_de(valor):
            return baixo - (valor - menor) * (baixo - cima) / (maior - menor)

        for valor in range(menor, maior + 1, 20):
            q.create_line(esquerda, y_de(valor), direita, y_de(valor), fill=GRADE)
            q.create_text(esquerda - 6, y_de(valor), text=f"{valor}°", anchor="e", fill=tema.CINZA, font=FONTE)
        series = []
        for coluna, tipo in [(2, "gpu"), (1, "cpu")]:
            trechos = [[]]
            for ponto in pontos:
                if ponto[coluna] is None:
                    trechos.append([])
                else:
                    trechos[-1].append(((1 + ponto[0] / total) * (direita - esquerda), y_de(ponto[coluna])))
            series.append((CORES[tipo], trechos))
        self.imagem = ImageTk.PhotoImage(desenhos.linhas((direita - esquerda + 2, baixo), series, 60), master=q)
        q.create_image(esquerda, 0, image=self.imagem, anchor="nw")
        x = esquerda
        for tipo, nome in [("cpu", "Processador"), ("gpu", "Placa de vídeo")]:
            q.create_line(x, 8, x + 14, 8, fill=CORES[tipo], width=3)
            x = q.bbox(q.create_text(x + 20, 8, text=nome, anchor="w", fill=tema.TEXTO, font=FONTE))[2] + 16
        antes = f"{total // 60} min antes" if total >= 120 else f"{total} s antes"
        q.create_text(esquerda, baixo + 6, text=antes, anchor="nw", fill=tema.CINZA, font=FONTE)
        q.create_text(direita, baixo + 6, text="Desligou", anchor="ne", fill=tema.CINZA, font=FONTE)

    def copiar_texto(self, r):
        self.aba.clipboard_clear()
        self.aba.clipboard_append(quedas.em_texto(r))
        botao = self.copiar
        botao.configure(text="Copiado!")
        self.aba.after(2000, lambda: botao.winfo_exists() and botao.configure(text="Copiar"))
