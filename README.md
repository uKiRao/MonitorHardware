# Monitor de Hardware

App gratuito para Windows que mostra a temperatura do processador e da placa de vídeo, o uso de memória e o uso e o espaço de cada disco, com sobreposição para ver durante o jogo.

Dá para escolher quais temperaturas aparecem, como o hotspot da placa de vídeo, e as cores de cada faixa. O app também guarda o histórico e estima se um jogo roda no seu PC.

## Como usar

1. Baixe o `MonitorHardware.exe` na página de [Releases](https://github.com/uKiRao/MonitorHardware/releases/latest).
2. Abra e aceite o pedido de administrador, que é necessário para ler os sensores.
3. Para ver a temperatura do processador, instale o driver gratuito [PawnIO](https://pawnio.eu/).

O app não tem assinatura digital, então o Windows pode mostrar um aviso na primeira vez. Quando sai uma versão nova, aparece um botão **Atualizar** no menu.

A sobreposição funciona com o jogo em janela sem bordas.

Ao abrir, o app copia a si mesmo para `Arquivos de Programas\MonitorHardware` e cria um atalho na área de trabalho. Em **Configurações** dá para tirar o atalho e ligar o início junto com o Windows. Para remover o app, desligue as duas opções, feche-o e apague essa pasta.

## Rodar pelo código

```
python -m pip install -r requirements.txt
python app.py
```

## Feito com

- [LibreHardwareMonitor](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor) (MPL-2.0), pela biblioteca [HardwareMonitor](https://github.com/snip3rnick/PyHardwareMonitor) (BSD-3-Clause)
- [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter), [psutil](https://github.com/giampaolo/psutil), [Pillow](https://github.com/python-pillow/Pillow)
- [pystray](https://github.com/moses-palmer/pystray) (LGPL-3.0)
