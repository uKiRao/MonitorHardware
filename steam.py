"""Pesquisa jogos na Steam e lê os requisitos deles."""
import html
import json
import re
import urllib.parse
import urllib.request

NOMES_DOS_CAMPOS = {
    "processor": "cpu", "cpu": "cpu",
    "graphics": "gpu", "video card": "gpu", "video": "gpu", "graphics card": "gpu",
    "memory": "ram", "ram": "ram",
    "storage": "disco", "hard drive": "disco", "hard disk space": "disco", "hard disk": "disco",
}


def pedir(endereco):
    pedido = urllib.request.Request(endereco, headers={"User-Agent": "MonitorHardware"})
    with urllib.request.urlopen(pedido, timeout=15) as resposta:
        return json.load(resposta)


def pesquisar(nome):
    """Devolve uma lista como [(1245620, "ELDEN RING", endereço da capa), ...]."""
    busca = urllib.parse.urlencode({"term": nome, "l": "portuguese", "cc": "BR"})
    resposta = pedir(f"https://store.steampowered.com/api/storesearch/?{busca}")
    return [(jogo["id"], jogo["name"], jogo.get("tiny_image", "")) for jogo in resposta.get("items", []) if jogo.get("type") == "app"]


def em_gb(texto):
    """Acha o primeiro tamanho no texto: "12 GB RAM" vira 12, "512 MB" vira 0.5."""
    achado = re.search(r"(\d+(?:[.,]\d+)?)\s*(TB|GB|MB)", texto or "", re.IGNORECASE)
    if not achado:
        return None
    numero = float(achado[1].replace(",", "."))
    return numero * {"TB": 1024, "GB": 1, "MB": 1 / 1024}[achado[2].upper()]


def separar(texto_html):
    """Transforma o texto da loja em {"cpu": ..., "gpu": ..., "ram": ..., "disco": ...}."""
    texto = re.sub(r"<br\s*/?>|</li>|</p>|<ul[^>]*>", "\n", texto_html or "")
    texto = html.unescape(re.sub(r"<[^>]+>", "", texto))
    campos = {}
    for linha in texto.split("\n"):
        nome, dois_pontos, valor = linha.partition(":")
        campo = NOMES_DOS_CAMPOS.get(nome.strip().strip("*").lower())
        if dois_pontos and campo and valor.strip():
            campos.setdefault(campo, " ".join(valor.split()))
    return campos


def requisitos(numero):
    """Devolve {"nome", "capa", "minimo", "recomendado"}, ou None se a Steam não informar."""
    resposta = pedir(f"https://store.steampowered.com/api/appdetails?appids={numero}&l=english&cc=BR")
    dados = (resposta or {}).get(str(numero)) or {}
    if not dados.get("success"):
        return None
    pc = dados["data"].get("pc_requirements") or {}
    return {
        "nome": dados["data"]["name"],
        "capa": dados["data"].get("header_image", ""),
        "minimo": separar(pc.get("minimum")),
        "recomendado": separar(pc.get("recommended")),
    }
