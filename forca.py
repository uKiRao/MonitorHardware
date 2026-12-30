"""Notas aproximadas de força das peças, para comparar uma com a outra.

As notas são uma estimativa nossa, não um teste oficial. Placa de vídeo: RTX 3060 = 100.
Processador: i5-10400 = 100, aproximadamente.
Para adicionar uma placa, escreva o nome sem espaços e a nota dela em PLACAS.
"""
import re

PLACAS = {
    # NVIDIA
    "GT610": 2, "GT630": 4, "GT640": 5, "GT710": 4, "GT730": 5, "GT740": 9, "GT1010": 8, "GT1030": 14,
    "GTX460": 14, "GTX470": 17, "GTX480": 21, "GTX550TI": 11, "GTX560": 16, "GTX560TI": 19, "GTX570": 22, "GTX580": 25,
    "GTX650": 12, "GTX650TI": 17, "GTX660": 24, "GTX660TI": 27, "GTX670": 31, "GTX680": 34,
    "GTX745": 9, "GTX750": 17, "GTX750TI": 20, "GTX760": 29, "GTX770": 37, "GTX780": 45, "GTX780TI": 53,
    "GTX950": 28, "GTX960": 33, "GTX970": 52, "GTX980": 61, "GTX980TI": 74,
    "GTX1050": 30, "GTX1050TI": 35, "GTX1060": 58, "GTX1060-3GB": 53, "GTX1070": 78, "GTX1070TI": 88, "GTX1080": 95, "GTX1080TI": 120,
    "GTX1630": 27, "GTX1650": 43, "GTX1650SUPER": 58, "GTX1660": 67, "GTX1660SUPER": 75, "GTX1660TI": 77,
    "RTX2050": 45, "RTX2060": 90, "RTX2060SUPER": 103, "RTX2070": 105, "RTX2070SUPER": 118, "RTX2080": 123, "RTX2080SUPER": 130, "RTX2080TI": 150,
    "RTX3050": 73, "RTX3050TI": 75, "RTX3060": 100, "RTX3060TI": 130, "RTX3070": 150, "RTX3070TI": 158, "RTX3080": 195, "RTX3080TI": 218, "RTX3090": 220, "RTX3090TI": 240,
    "RTX4050": 105, "RTX4060": 118, "RTX4060TI": 145, "RTX4070": 190, "RTX4070SUPER": 220, "RTX4070TI": 232, "RTX4070TISUPER": 250, "RTX4080": 290, "RTX4080SUPER": 295, "RTX4090": 365,
    "RTX5050": 115, "RTX5060": 145, "RTX5060TI": 170, "RTX5070": 235, "RTX5070TI": 290, "RTX5080": 330, "RTX5090": 480,
    # AMD
    "HD5770": 10, "HD5850": 15, "HD5870": 18, "HD6850": 15, "HD6870": 17, "HD6950": 20, "HD6970": 22,
    "HD7750": 10, "HD7770": 14, "HD7790": 19, "HD7850": 23, "HD7870": 28, "HD7950": 35, "HD7970": 40,
    "R7240": 5, "R7250": 8, "R7250X": 13, "R7260X": 19, "R7265": 23, "R7360": 18, "R7370": 25,
    "R9270": 26, "R9270X": 28, "R9280": 35, "R9280X": 39, "R9285": 39, "R9290": 55, "R9290X": 60, "R9380": 40, "R9380X": 44, "R9390": 57, "R9390X": 62,
    "RX460": 23, "RX470": 50, "RX480": 56, "RX550": 16, "RX560": 27, "RX570": 52, "RX580": 58, "RX590": 64,
    "VEGA3": 6, "VEGA6": 10, "VEGA7": 11, "VEGA8": 12, "VEGA10": 13, "VEGA11": 14, "VEGA56": 82, "VEGA64": 92,
    "RX5500": 58, "RX5500XT": 62, "RX5600": 90, "RX5600XT": 95, "RX5700": 107, "RX5700XT": 121,
    "RX6400": 42, "RX6500XT": 54, "RX6600": 100, "RX6600XT": 117, "RX6650XT": 120, "RX6700": 132, "RX6700XT": 143, "RX6750XT": 150, "RX6800": 180, "RX6800XT": 208, "RX6900XT": 222, "RX6950XT": 238,
    "RX7600": 123, "RX7600XT": 130, "RX7700XT": 175, "RX7800XT": 215, "RX7900GRE": 235, "RX7900XT": 275, "RX7900XTX": 320,
    "RX9060XT": 170, "RX9070": 245, "RX9070XT": 280,
    "RADEON660M": 22, "RADEON680M": 35, "RADEON760M": 35, "RADEON780M": 42, "RADEON880M": 48, "RADEON890M": 52,
    # Intel
    "ARCA310": 35, "ARCA380": 48, "ARCA580": 95, "ARCA750": 105, "ARCA770": 112, "ARCB570": 120, "ARCB580": 135,
    "HD3000": 2, "HD4000": 3, "HD4400": 3, "HD4600": 4, "HD520": 4, "HD530": 5, "HD620": 5, "HD630": 6,
    "UHD600": 2, "UHD605": 2, "UHD610": 3, "UHD620": 5, "UHD630": 6, "UHD730": 7, "UHD750": 8, "UHD770": 9, "IRISXE": 18,
}
SO_NOTEBOOK = {"RTX2050", "RTX3050TI", "RTX4050"}

ACHAR_PLACA = re.compile(
    r"(?<![A-Z])(RTX|GTX|GT|RX|R9|R7|UHD|HD|ARC|VEGA|RADEON|GEFORCE)[\s-]*(?:GRAPHICS\s*)?([AB]?\d{1,4}M?)(?!\d)"
    r"\s*(TI\s*SUPER|TI|SUPER|XTX|XT|GRE|X)?(?![A-Z])[\s(,]*(3\s*GB)?")

# Força de um núcleo em cada geração
INTEL = {1: 45, 2: 60, 3: 64, 4: 72, 5: 75, 6: 82, 7: 87, 8: 92, 9: 96, 10: 98, 11: 110, 12: 130, 13: 135, 14: 138}
RYZEN = {1: 75, 2: 82, 3: 97, 4: 93, 5: 118, 6: 122, 7: 142, 8: 130, 9: 150}
ANTIGOS = [
    (r"FX[\s-]*9\d{3}", 60), (r"FX[\s-]*8\d{3}", 54), (r"FX[\s-]*6\d{3}", 48), (r"FX[\s-]*4\d{3}", 40),
    (r"PHENOM\s*(?:II|2)?\s*X6", 42), (r"PHENOM\s*(?:II|2)?\s*X4", 38), (r"PHENOM", 32),
    (r"ATHLON\s*(?:II\s*)?X4", 38), (r"ATHLON\s*(?:200GE|220GE|240GE|3000G)", 50), (r"ATHLON", 20),
    (r"CORE\s*(?:TM\s*)?2\s*QUAD", 34), (r"CORE\s*(?:TM\s*)?2\s*DUO|\bE[468]\d00\b", 22), (r"PENTIUM\s*G?[4-7]\d{3}", 45), (r"PENTIUM|CELERON", 18),
]


def limpar(texto):
    texto = re.sub(r"\((?:R|TM|C)\)|[®™©]", " ", (texto or "").upper())
    return re.sub(r"\s+", " ", texto)


def notas_de_placa(texto):
    """Todas as placas reconhecidas no texto, como [("GTX1060", 58), ...]."""
    texto = limpar(texto)
    achadas = []
    if "IRIS XE" in texto or re.search(r"IRIS.{0,4}XE", texto):
        achadas.append(("IRISXE", PLACAS["IRISXE"]))
    antiga = re.search(r"\b[89][468]00\s*(?:GT|GS)", texto)
    if antiga:
        achadas.append((antiga[0], 5))  # GeForce 8800 GT, 9600 GT...
    for familia, numero, final, tres_gb in ACHAR_PLACA.findall(texto):
        final = re.sub(r"\s", "", final)
        if familia == "RADEON" and re.fullmatch(r"[5-7]\d{3}", numero):
            familia = "HD"  # "Radeon 7870" é a HD 7870
        if familia == "GEFORCE":
            # "GeForce 1070 Ti", sem dizer se é GTX ou RTX
            familia = next((f for f in ("GTX", "RTX", "GT") if f + numero + final in PLACAS), familia)
        nome = familia + numero + final
        if nome == "GTX1060" and tres_gb:
            nome = "GTX1060-3GB"
        if nome not in PLACAS and final == "X":
            nome = familia + numero
        if nome in PLACAS:
            nota = PLACAS[nome]
            if ("LAPTOP" in texto or "MAX-Q" in texto) and nome not in SO_NOTEBOOK:
                nota = round(nota * 0.8)  # a versão de notebook é mais fraca
            elif "LAPTOP" in texto and nome == "RTX4050":
                nota = 85
            achadas.append((nome, nota))
    return achadas


def nota_intel(linha, numero, final):
    if len(numero) == 5 or (len(numero) == 4 and numero[0] == "1"):
        geracao = int(numero[:2])
    elif len(numero) == 4:
        geracao = int(numero[0])
    else:
        geracao = 1
    if geracao not in INTEL:
        return None
    if geracao <= 7:
        nucleos = {3: 0.62, 5: 0.8, 7: 0.9, 9: 1.0}
    elif geracao <= 9:
        nucleos = {3: 0.8, 5: 0.95, 7: 1.03, 9: 1.08}
    elif geracao <= 11:
        nucleos = {3: 0.88, 5: 1.0, 7: 1.08, 9: 1.12}
    else:
        nucleos = {3: 0.88, 5: 1.05, 7: 1.18, 9: 1.25}
    nota = INTEL[geracao] * nucleos[linha]
    if final.startswith(("K", "X")):
        nota *= 1.06
    elif final.startswith(("U", "Y", "G", "M")):
        nota *= 0.7
    elif final.startswith(("H", "P")):
        nota *= 0.88
    elif final.startswith("T"):
        nota *= 0.85
    return round(nota)


def nota_ryzen(linha, numero, final):
    geracao = int(numero[0])
    notebook = final.startswith(("U", "H"))
    if final.startswith("G") and geracao in (2, 3):
        geracao -= 1  # o 3400G é da geração do 2600
    forca = RYZEN.get(geracao)
    if notebook and geracao == 7:
        forca = {"2": 97, "3": 118}.get(numero[2], 142)
    if forca is None:
        return None
    nucleos = {3: 0.88 if geracao >= 3 else 0.8, 5: 1.0, 7: 1.06, 9: 1.1}[linha]
    if numero in ("1400", "1500", "2400", "3400"):
        nucleos = 0.85
    nota = forca * nucleos
    if "X3D" in final:
        nota *= 1.2
    elif final.startswith("X"):
        nota *= 1.03
    elif final.startswith("G"):
        nota *= 0.93
    elif final.startswith("U"):
        nota *= 0.75
    elif final.startswith("H"):
        nota *= 0.88
    return round(nota)


def notas_de_processador(texto):
    """Todos os processadores reconhecidos no texto, como [("i5-8400", 87), ...]."""
    texto = limpar(texto)
    achados = []
    for linha, numero, final in re.findall(r"\bI([3579])[\s-]*(?:CPU\s*)?(\d{3,5})\s?((?:K|X|U|Y|G\d|M|H|P|T|F|S)[A-Z]{0,2}\b)?", texto):
        achados.append((f"i{linha}-{numero}{final}", nota_intel(int(linha), numero, final)))
    for linha, numero, final in re.findall(r"\b(?:RYZEN|R)\s*([3579])\s*(?:PRO\s*)?[\s-]*(\d{4})\s?((?:X3D|XT|X|GE|G|U|HS|HX|H)\b)?", texto):
        achados.append((f"Ryzen {linha} {numero}{final}", nota_ryzen(int(linha), numero, final)))
    for linha, numero in re.findall(r"ULTRA\s*([579])\s*(?:PRO\s*)?(\d{3})", texto):
        base = 115 if numero[0] == "1" else 140
        achados.append((f"Core Ultra {linha} {numero}", round(base * {"5": 1.05, "7": 1.15, "9": 1.2}[linha])))
    if re.search(r"RYZEN\s*AI", texto):
        achados.append(("Ryzen AI", 135))
    for modelo, nota in ANTIGOS:
        achado = re.search(modelo, texto)
        if achado:
            achados.append((achado[0].title(), nota))
            break
    return [(nome, nota) for nome, nota in achados if nota]


def menor_nota(achados):
    """O jogo costuma listar opções ("esta ou aquela"). Basta alcançar a mais fraca."""
    return min((nota for _, nota in achados), default=None)


def nota_do_processador(texto):
    nota = menor_nota(notas_de_processador(texto))
    if nota is not None:
        return nota
    texto = limpar(texto)
    # Só "Ryzen 5" ou "i5", sem o modelo: vale o mais antigo da linha.
    linhas = [{"3": 60, "5": 75, "7": 80, "9": 105}[n] for n in re.findall(r"RYZEN\s*([3579])\b", texto)]
    linhas += [{"3": 38, "5": 50, "7": 56, "9": 100}[n] for n in re.findall(r"\bI([3579])\b", texto)]
    if linhas:
        return min(linhas)
    # Jogos leves não citam nem a linha, só "Dual Core" ou "2 GHz".
    if re.search(r"QUAD[\s-]*CORE|\b4[\s-]*CORES?\b", texto):
        return 36
    if re.search(r"DUAL[\s-]*CORE|\b2[\s-]*CORES?\b", texto):
        return 22
    if re.fullmatch(r"\D{0,25}[12](?:[.,]\d+)?\s*GHZ.{0,25}", texto):
        return 15
    return None


def nota_da_placa(texto):
    nota = menor_nota(notas_de_placa(texto))
    if nota is not None:
        return nota
    # Até 512 MB ou Shader Model 2 e 3 é coisa de 2010 para trás: qualquer placa atual serve.
    texto = limpar(texto)
    if re.search(r"\b(?:32|64|128|256|512)\s*MB|SHADER\s*MODEL\s*[23]", texto):
        return 3
    # "DirectX 9 ou 10", sem pedir memória: também é de 2010 para trás.
    if re.search(r"DIRECTX\s*(?:9|10)\b", texto) and not re.search(r"\d\s*GB|DIRECTX\s*1[12]", texto):
        return 3
    return None
