import os
import json
import urllib.request
import urllib.parse
import urllib.error

TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

mensaje = "✅ ¡Bot conectado!\n\nPronto recibirás aquí tu informe financiero diario."

url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"

datos = urllib.parse.urlencode({
    "chat_id": CHAT_ID,
    "text": mensaje
}).encode("utf-8")

req = urllib.request.Request(url, data=datos)

try:
    with urllib.request.urlopen(req, timeout=30) as respuesta:
        resultado = json.loads(respuesta.read().decode("utf-8"))
        print(resultado)
except urllib.error.HTTPError as error:
    detalle = error.read().decode("utf-8")
    print("Respuesta de Telegram:", detalle)
    raise
