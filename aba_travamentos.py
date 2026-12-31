"""Aba Travamentos: o botão Analisar, as travadas encontradas e os jogos que fecharam sozinhos."""
import threading
import time
import tkinter as tk

import crashes
import grafico
import tema
import travadas

COR_DO_QUADRO = "#3b9eff"
DE_NOVO = (6000, 25000)  # o Windows leva alguns segundos para anotar um crash


class AbaTravamentos:
    def __init__(self, aba, recados, analise):
        self.aba, self.recados, self.analise = aba, recados, analise
        self.analises, self.crashes = travadas.ler_guardadas(), []
        self.aberto = None
        self.botoes = {}
        self.aviso, self.aviso_ate = "", 0  # um recado rápido no lugar do texto normal

        topo = tema.cartao(aba, corner_radius=12)
        topo.pack(fill="x", pady=(0, 10))
        self.botao = tema.botao(topo, "Analisar", self.alternar, True, width=110)
        self.botao.pack(side="left", padx=12, pady=10)
        self.situacao = tema.texto(topo, "", 14, cor=tema.CINZA)
        self.situacao.pack(side="left", padx=4)
        baixo = tema.vazio(aba)
        baixo.pack(fill="both", expand=True)
        baixo.grid_columnconfigure(1, weight=1)
        baixo.grid_rowconfigure(0, weight=1)
        self.lista = tema.rolagem(baixo, width=196)
        self.lista.grid(row=0, column=0, sticky="nsew", padx=(0, 10), pady=(0, 16))
        self.cartao = tema.cartao(baixo)
        self.cartao.grid(row=0, column=1, sticky="nsew", pady=(0, 16))
        self.atualizar()
        self.mostrar_lista()
        self.procurar()

    # ----- Analisar -----
    def alternar(self):
        if self.analise.estado is None:
            self.analise.comecar()
        else:
            self.analise.terminar()
        self.atualizar()

    def atualizar(self):
        estado, coletor = self.analise.estado, self.analise.coletor
        texto = {None: self.aviso if time.time() < self.aviso_ate else "Descubra por que o jogo trava", "esperando": "Abra o jogo em tela cheia e jogue por 3 minutos", "concluindo": "Procurando a causa..."}.get(estado)
        if estado == "analisando":
            passou = int(coletor.tempo())
            texto = f"Analisando {self.analise.nome}  {passou // 60}:{passou % 60:02d} de {travadas.DURACAO // 60}:00" if coletor.na_frente else f"Volte para {self.analise.nome} para continuar"
        self.situacao.configure(text=texto)
        self.botao.configure(text={None: "Analisar", "esperando": "Cancelar", "analisando": "Terminar"}.get(estado, "Analisando"), state="disabled" if estado == "concluindo" else "normal")

    def terminou(self, resultado, fechou):
        """fechou = o jogo fechou no meio da análise, talvez sozinho."""
        if resultado is not None:
            self.analises = travadas.ler_guardadas()
            self.aberto = resultado["id"]
            self.mostrar_lista()
        if resultado is None:
            self.aviso, self.aviso_ate = "Foi pouco tempo de jogo para analisar", time.time() + 10
        self.atualizar()
        if fechou:
            desde = time.time() - 30
            for espera in DE_NOVO:
                self.aba.after(espera, lambda: self.procurar(desde))

    # ----- Jogos que fecharam sozinhos -----
    def procurar(self, desde=None):
        def fazer():
            try:
                achados = crashes.ler()
            except Exception:
                return  # sem acesso ao registro do Windows
            self.recados.put(lambda: self.chegaram(achados, desde))

        threading.Thread(target=fazer, daemon=True).start()

    def chegaram(self, achados, desde):
        if achados == self.crashes:
            return
        self.crashes = achados
        novo = next((r for r in achados if desde is not None and r["hora"] >= desde), None)
        if novo is not None:
            self.aberto = novo["id"]
        self.mostrar_lista()

    # ----- Lista -----
    def mostrar_lista(self):
        for item in self.lista.winfo_children():
            item.destroy()
        self.botoes = {}
        todos = sorted(self.analises + self.crashes, key=lambda r: r["hora"], reverse=True)
        for r in todos:
            nome = r["jogo"] if len(r["jogo"]) <= 22 else r["jogo"][:20] + "..."
            tipo = "Análise" if r["tipo"] == "travadas" else r["titulo"]
            botao = tema.botao(self.lista, f"{nome}\n{tipo}, {time.strftime('%d/%m', time.localtime(r['hora']))}", lambda r=r: self.mostrar(r), height=52, anchor="w", corner_radius=12, border_width=1, border_color=tema.BORDA)
            botao._text_label.configure(justify="left")
            botao.pack(fill="x", pady=(0, 7))
            self.botoes[r["id"]] = botao
        self.mostrar(next((r for r in todos if r["id"] == self.aberto), todos[0] if todos else None))

    # ----- Detalhes -----
    def mostrar(self, r):
        for item in self.cartao.winfo_children():
            item.destroy()
        self.aberto = r["id"] if r else None
        for codigo, botao in self.botoes.items():
            botao.configure(fg_color=tema.ROXO if codigo == self.aberto else tema.CARTAO)
        if r is None:
            tema.texto(self.cartao, "", image=tema.icone("travamentos", 40, tema.ROXO_CLARO), height=48).pack(pady=(100, 10))
            tema.texto(self.cartao, "Nenhum travamento", 18, True).pack()
            tema.texto(self.cartao, "Clique em Analisar e jogue. A causa provável aparece aqui.", 13, cor=tema.CINZA).pack(pady=4)
            return
        topo = tema.vazio(self.cartao)
        topo.pack(fill="x", padx=18, pady=(14, 0))
        self.copiar = tema.botao(topo, "Copiar", lambda: self.copiar_texto(r), nome_do_icone="copiar", width=90, height=30)
        self.copiar.pack(side="right")
        tema.texto(topo, r["titulo"], 20, True).pack(side="left")
        dentro = tema.rolagem(self.cartao)
        dentro.pack(fill="both", expand=True, padx=(12, 6), pady=(2, 12))
        quando = crashes.quando(r) if r["tipo"] == "crash" else time.strftime("%d/%m/%Y às %H:%M", time.localtime(r["hora"]))
        tema.texto(dentro, f"{r['jogo'][:40]}  •  {quando}", 12, cor=tema.CINZA, wraplength=480, justify="left").pack(anchor="w", padx=6)
        tema.texto(dentro, r["texto"], 13, wraplength=480, justify="left").pack(anchor="w", padx=6, pady=(6, 8))
        if r["tipo"] == "travadas":
            self.mostrar_numeros(dentro, r)
        for causa in r["causas"]:
            self.mostrar_causa(dentro, causa)

    def mostrar_numeros(self, dono, r):
        linha = tema.vazio(dono)
        linha.pack(fill="x", pady=(0, 4))
        linha.grid_columnconfigure((0, 1, 2, 3), weight=1, uniform="numeros")
        pior = "--" if not r["pior"] else f"{r['pior'] / 1000:.1f} s".replace(".", ",") if r["pior"] >= 1000 else f"{r['pior']} ms"
        for coluna, (nome, valor) in enumerate([("Travadas", r["travadas"]), ("A pior", pior), ("Por minuto", str(r["por_minuto"]).replace(".", ",").removesuffix(",0")), ("FPS médio", r["fps"])]):
            quadro = tema.cartao(linha, fg_color=tema.CARTAO_ALTO, border_width=0, corner_radius=10)
            quadro.grid(row=0, column=coluna, sticky="nsew", padx=5)
            tema.texto(quadro, nome, 12, cor=tema.CINZA).pack(anchor="w", padx=12, pady=(7, 0))
            tema.texto(quadro, "--" if valor is None else str(valor), 20, True).pack(anchor="w", padx=12, pady=(0, 7))
        if len(r["grafico"]) < 2:
            return
        total = max(1, r["grafico"][-1][0])
        maior = max(demora for _, demora in r["grafico"])
        passo = next(p for p in (20, 50, 100, 200, 500, 1000, 2000) if maior <= p * 3 or p == 2000)
        pontos = [(segundo / total, demora) for segundo, demora in r["grafico"]]
        quadro = tk.Canvas(dono, bg=tema.CARTAO, highlightthickness=0, height=130)
        quadro.pack(fill="x", padx=2, pady=(2, 6))
        quadro.bind("<Configure>", lambda evento: grafico.desenhar(quadro, pontos, [("Quadro mais demorado (ms)", COR_DO_QUADRO)], 0, passo * 3, passo, "", "Início", f"{total // 60}:{total % 60:02d}"))

    def mostrar_causa(self, dono, causa):
        quadro = tema.cartao(dono, fg_color=tema.CARTAO_ALTO, border_width=0, corner_radius=12)
        quadro.pack(fill="x", padx=5, pady=(0, 8))
        topo = tema.vazio(quadro)
        topo.pack(fill="x", padx=14, pady=(10, 2))
        tema.texto(topo, causa["titulo"], 15, True).pack(side="left")
        tema.texto(topo, causa["certeza"], 12, True, tema.AMARELO if causa["certeza"] == "Provável" else tema.CINZA).pack(side="right")
        tema.texto(quadro, causa["texto"], 13, cor=tema.CINZA, wraplength=450, justify="left").pack(anchor="w", padx=14)
        tema.texto(quadro, causa["dica"], 13, wraplength=450, justify="left").pack(anchor="w", padx=14, pady=(4, 12))

    def copiar_texto(self, r):
        partes = [f"{r['jogo']}: {r['titulo']}", crashes.quando(r) if r["tipo"] == "crash" else time.strftime("%d/%m/%Y às %H:%M", time.localtime(r["hora"])), r["texto"]]
        partes += [f"{c['certeza']}: {c['titulo']}. {c['texto']} {c['dica']}" for c in r["causas"]]
        for nome, medidas in zip(("Nas travadas", "No resto"), r.get("medidas", [])):
            if medidas:
                partes.append(f"{nome}: " + ", ".join(f"{coisa} {valor}" for coisa, valor in medidas.items()))
        if r.get("no_hd"):
            partes.append("Jogo em um HD")
        self.aba.clipboard_clear()
        self.aba.clipboard_append("\n".join(partes))
        botao = self.copiar
        botao.configure(text="Copiado!")
        self.aba.after(2000, lambda: botao.winfo_exists() and botao.configure(text="Copiar"))
