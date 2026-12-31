"""Procura, baixa e instala versões novas do app pelo GitHub."""
import hashlib
import json
import os
import subprocess
import sys
import urllib.request

REPO = "uKiRao/MonitorHardware"
ARQUIVO = "MonitorHardware.exe"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
DOWNLOADS = f"https://github.com/{REPO}/releases/download/"


def numeros(versao):
    # "v1.10.0" vira (1, 10, 0), para 1.10 ser maior que 1.9
    return tuple(int(parte) for parte in versao.lstrip("v").split("."))


def abrir_endereco(endereco):
    pedido = urllib.request.Request(endereco, headers={"User-Agent": "MonitorHardware"})
    return urllib.request.urlopen(pedido, timeout=15)


def procurar(versao_atual):
    """Devolve os dados da versão nova, ou None se já estiver atualizado."""
    with abrir_endereco(API) as resposta:
        lancamento = json.load(resposta)
    versao = lancamento["tag_name"].lstrip("v")
    if numeros(versao) <= numeros(versao_atual):
        return None
    for arquivo in lancamento["assets"]:
        codigo = arquivo.get("digest") or ""
        endereco = arquivo["browser_download_url"]
        if arquivo["name"] == ARQUIVO and codigo.startswith("sha256:") and endereco.startswith(DOWNLOADS):
            return {"versao": versao, "endereco": endereco, "sha256": codigo[7:], "tamanho": arquivo["size"]}
    return None


def baixar(dados, progresso):
    """Baixa o .exe novo e confere se chegou inteiro e sem alteração."""
    novo = sys.executable + ".novo"
    conta = hashlib.sha256()
    baixado = 0
    with abrir_endereco(dados["endereco"]) as resposta, open(novo, "wb") as arquivo:
        while True:
            pedaco = resposta.read(256 * 1024)
            if not pedaco:
                break
            arquivo.write(pedaco)
            conta.update(pedaco)
            baixado += len(pedaco)
            progresso(int(baixado * 100 / dados["tamanho"]))
    if conta.hexdigest() != dados["sha256"]:
        os.remove(novo)
        raise ValueError("O arquivo baixado não confere com o do GitHub")
    return novo


def trocar(novo):
    """Coloca o .exe novo no lugar do atual. Se falhar, volta o antigo."""
    atual = sys.executable
    antigo = atual + ".antigo"
    os.replace(atual, antigo)
    try:
        os.replace(novo, atual)
    except OSError:
        os.replace(antigo, atual)
        raise


def ambiente_limpo():
    """Sem isso, o .exe novo tentaria usar os arquivos temporários deste."""
    return dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")


def abrir_de_novo():
    subprocess.Popen([sys.executable], env=ambiente_limpo())


def limpar():
    """Apaga o .exe antigo que sobrou da última atualização."""
    try:
        os.remove(sys.executable + ".antigo")
    except OSError:
        pass
