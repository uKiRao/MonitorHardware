"""Aba Configurações: iniciar com o Windows e atalho na área de trabalho."""
import threading

import config
import instalacao
import tema


class AbaConfiguracoes:
    def __init__(self, aba, recados, versao, no_exe):
        self.recados, self.versao, self.no_exe = recados, versao, no_exe
        cartao = tema.cartao(aba)
        cartao.pack(fill="x")
        tema.titulo(cartao, "Geral", "ajustes").pack(anchor="w", padx=18, pady=(16, 6))
        self.inicio = self.criar_opcao(cartao, "Iniciar junto com o Windows", "Abre em segundo plano, perto do relógio", instalacao.ligar_inicio, instalacao.desligar_inicio)
        self.atalho = self.criar_opcao(cartao, "Atalho na área de trabalho", "", instalacao.criar_atalho, instalacao.apagar_atalho)
        self.situacao = tema.texto(cartao, "" if no_exe else "Só funciona no app baixado (.exe)", 13, cor=tema.CINZA)
        self.situacao.pack(anchor="w", padx=18, pady=(4, 14))
        if no_exe:
            self.em_separado(self.preparar)

    def criar_opcao(self, cartao, nome, detalhe, ligar, desligar):
        chave = tema.chave(cartao, nome, None)
        chave.configure(command=lambda: self.mudar(chave, ligar, desligar), state="disabled")
        chave.pack(anchor="w", padx=18, pady=(8, 0))
        if detalhe:
            tema.texto(cartao, detalhe, 12, cor=tema.CINZA).pack(anchor="w", padx=62)
        return chave

    def em_separado(self, funcao):
        """Copiar o app e falar com o Windows demora um pouco, então não pode travar a janela."""
        threading.Thread(target=funcao, daemon=True).start()

    # ----- Ao abrir o app -----
    def preparar(self):
        erro = ""
        try:
            instalacao.instalar(self.versao)
            # Só cria sozinho uma vez: se a pessoa apagar o atalho, ele não volta.
            if config.ler().get("atalho_criado") is not True:
                instalacao.criar_atalho()
                self.recados.put(lambda: config.salvar({"atalho_criado": True}))
        except OSError:
            erro = "Não deu para copiar o app para Arquivos de Programas"
        self.contar_como_esta(erro)

    def contar_como_esta(self, erro):
        try:
            inicio, atalho = instalacao.inicia_com_o_windows(), instalacao.tem_atalho()
        except Exception:
            inicio, atalho, erro = False, False, "Não deu para ler as opções do Windows"
        self.recados.put(lambda: self.mostrar(inicio, atalho, erro))

    def mostrar(self, inicio, atalho, erro):
        for chave, ligada in [(self.inicio, inicio), (self.atalho, atalho)]:
            chave.configure(state="normal")
            (chave.select if ligada else chave.deselect)()
        self.situacao.configure(text=erro, text_color=tema.AMARELO)

    # ----- Quando a pessoa muda uma opção -----
    def mudar(self, chave, ligar, desligar):
        querer = bool(chave.get())
        for cada in (self.inicio, self.atalho):
            cada.configure(state="disabled")

        def fazer():
            erro = ""
            try:
                if querer:
                    instalacao.instalar(self.versao)
                    ligar()
                else:
                    desligar()
            except Exception:
                erro = "O Windows não deixou mudar essa opção"
            self.contar_como_esta(erro)  # a chave mostra o que ficou de verdade

        self.em_separado(fazer)
