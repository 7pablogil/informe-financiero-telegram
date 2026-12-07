
import os
import json
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, date, timezone
from zoneinfo import ZoneInfo
from html import unescape, escape


# --------------------------------------------------
# CONFIGURACIÓN
# --------------------------------------------------

MADRID = ZoneInfo("Europe/Madrid")

ASSETS = [
    ("S&P 500", "^GSPC"),
    ("Dow Jones", "^DJI"),
    ("Robeco BP US Premium Equities F EUR", "LU0832430747"),
    ("Bitcoin (EUR)", "BTC-EUR"),
    ("Oro (USD)", "XAUUSD=X"),
    ("TSMC", "TSM"),
    ("Nvidia", "NVDA"),
    ("Anthropic", "ANT"),
    ("ICBC Hong Kong", "1398.HK"),
    ("ICBC Shanghai", "601398.SS"),
]

NEWS_SEARCHES = [
    "TSMC Taiwan Semiconductor",
    "Nvidia NVDA",
    "Anthropic ANT",
    "ICBC Industrial and Commercial Bank of China",
]


# --------------------------------------------------
# PETICIONES WEB
# --------------------------------------------------

def get_url(url):
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 financial-report-bot"
        }
    )

    with urllib.request.urlopen(
        request,
        timeout=25
    ) as response:
        return response.read()


# --------------------------------------------------
# TRADUCIR TITULARES AL ESPAÑOL
# --------------------------------------------------

def translate_to_spanish(text):
    try:
        url = (
            "https://translate.googleapis.com/translate_a/single?"
            + urllib.parse.urlencode({
                "client": "gtx",
                "sl": "auto",
                "tl": "es",
                "dt": "t",
                "q": text
            })
        )

        data = json.loads(get_url(url))

        translated = "".join(
            part[0] for part in data[0] if part[0]
        )

        return translated or text

    except Exception as error:
        print(f"Error al traducir noticia: {error}")
        return text


# --------------------------------------------------
# BUSCAR EL FONDO ROBECO POR ISIN
# --------------------------------------------------

def find_robeco_symbol():
    queries = [
        "LU0832430747",
        "Robeco BP US Premium Equities F EUR"
    ]

    for query in queries:
        url = (
            "https://query1.finance.yahoo.com/v1/finance/search?"
            + urllib.parse.urlencode({
                "q": query,
                "quotesCount": 10
            })
        )

        try:
            data = json.loads(get_url(url))
            quotes = data.get("quotes", [])

            for quote in quotes:
                symbol = quote.get("symbol")

                name = (
                    quote.get("longname")
                    or quote.get("shortname")
                    or ""
                ).lower()

                if symbol and (
                    "robeco" in name
                    or "premium equities" in name
                    or query == "LU0832430747"
                ):
                    return symbol

        except Exception as error:
            print(f"Error buscando Robeco: {error}")

    return "LU0832430747"


# --------------------------------------------------
# OBTENER PRECIOS DE YAHOO FINANCE
# --------------------------------------------------

def get_price_data(symbol):
    now = datetime.now(timezone.utc)

    start = datetime(
        now.year - 1,
        12,
        20,
        tzinfo=timezone.utc
    )

    url = (
        f"https://query1.finance.yahoo.com/v8/finance/chart/"
        f"{urllib.parse.quote(symbol, safe='')}"
        f"?period1={int(start.timestamp())}"
        f"&period2={int(now.timestamp())}"
        f"&interval=1d"
        f"&events=history"
    )

    data = json.loads(get_url(url))
    result = data["chart"]["result"][0]

    timestamps = result.get("timestamp", [])

    closes = result["indicators"]["quote"][0].get(
        "close", []
    )

    bars = []

    for timestamp, close in zip(timestamps, closes):
        if close is not None:
            bars.append({
                "date": datetime.fromtimestamp(
                    timestamp,
                    timezone.utc
                ).date(),
                "close": float(close)
            })

    if len(bars) < 2:
        raise ValueError("No hay suficientes datos")

    latest = bars[-1]
    previous = bars[-2]

    daily_return = (
        (latest["close"] / previous["close"]) - 1
    ) * 100

    year_start = date(now.year, 1, 1)
    baseline = None

    # Último cierre del año anterior
    for bar in bars:
        if bar["date"] < year_start:
            baseline = bar

    # Si no hay cierre anterior, usar el primer dato del año
    if baseline is None:
        for bar in bars:
            if bar["date"] >= year_start:
                baseline = bar
                break

    if baseline:
        ytd_return = (
            (latest["close"] / baseline["close"]) - 1
        ) * 100
    else:
        ytd_return = None

    currency = result.get("meta", {}).get(
        "currency", ""
    )

    return {
        "price": latest["close"],
        "date": latest["date"],
        "daily": daily_return,
        "ytd": ytd_return,
        "currency": currency,
    }


# --------------------------------------------------
# FORMATO DE PRECIOS Y RENTABILIDADES
# --------------------------------------------------

def format_price(value, currency):
    if currency == "USD":
        return f"${value:,.2f}"

    if currency == "EUR":
        return f"{value:,.2f} €"

    if currency:
        return f"{value:,.2f} {currency}"

    return f"{value:,.2f}"


def format_percent(value):
    if value is None:
        return "N/D"

    sign = "+" if value >= 0 else ""

    return f"{sign}{value:.2f}%"


def format_return(value):
    if value is None:
        return "⚪ <b>N/D</b>"

    if value > 0:
        icon = "🟢"
    elif value < 0:
        icon = "🔴"
    else:
        icon = "⚪"

    return f"{icon} <b>{format_percent(value)}</b>"


# --------------------------------------------------
# NOTICIAS: GOOGLE NEWS RSS
# --------------------------------------------------

def get_news():
    stories = []
    seen = set()

    for query in NEWS_SEARCHES:
        url = (
            "https://news.google.com/rss/search?"
            + urllib.parse.urlencode({
                "q": query,
                "hl": "es",
                "gl": "ES",
                "ceid": "ES:es"
            })
        )

        try:
            xml_data = get_url(url)
            root = ET.fromstring(xml_data)

            for item in root.findall(".//item"):
                title = item.findtext(
                    "title", ""
                ).strip()

                link = item.findtext(
                    "link", ""
                ).strip()

                pubdate = item.findtext(
                    "pubDate", ""
                ).strip()

                title = unescape(title)

                # Traducir el titular al español
                title = translate_to_spanish(title)

                if title and link and title not in seen:
                    seen.add(title)

                    stories.append({
                        "title": title,
                        "link": link,
                        "date": pubdate
                    })

        except Exception as error:
            print(f"Error obteniendo noticias: {error}")
            continue

    return stories[:3]


# --------------------------------------------------
# CONSTRUIR INFORME
# --------------------------------------------------

def build_report():
    now = datetime.now(MADRID)

    lines = [
        "📊 <b>INFORME FINANCIERO</b>",
        now.strftime("%d/%m/%Y · %H:%M")
        + " (hora de Madrid)",
        "",
        "Variación diaria y acumulada desde el 1 de enero (YTD)",
        ""
    ]

    for name, symbol in ASSETS:

        if symbol == "LU0832430747":
            symbol = find_robeco_symbol()

        try:
            data = get_price_data(symbol)

            lines.append(
                f"<b>{escape(name.upper())}</b>"
            )

            lines.append(
                f"Precio: "
                f"{escape(format_price(data['price'], data['currency']))}"
            )

            lines.append(
                f"Fecha del dato: "
                f"{data['date'].strftime('%d/%m/%Y')}"
            )

            lines.append(
                f"Diaria: {format_return(data['daily'])}"
            )

            lines.append(
                f"YTD: {format_return(data['ytd'])}"
            )

            lines.append("")

        except Exception as error:
            print(f"Error con {name}: {error}")

            lines.append(
                f"<b>{escape(name.upper())}</b>"
            )

            lines.append("Precio: no disponible")
            lines.append("")

    lines.append("<b>📰 NOTICIAS RELEVANTES</b>")
    lines.append("")

    news = get_news()

    if news:
        for index, story in enumerate(news, start=1):

            lines.append(
                f"{index}. {escape(story['title'])}"
            )

            lines.append(
                escape(story["link"])
            )

            if story["date"]:
                lines.append(
                    escape(story["date"])
                )

            lines.append("")

    else:
        lines.append(
            "No se pudieron obtener noticias en este momento."
        )

    lines.append("Fuente de precios: Yahoo Finance")
    lines.append("Noticias: Google News RSS")

    return "\n".join(lines)


# --------------------------------------------------
# ENVIAR A TELEGRAM
# --------------------------------------------------

def send_telegram(message):
    token = os.environ.get(
        "TELEGRAM_BOT_TOKEN"
    )

    chat_id = os.environ.get(
        "TELEGRAM_CHAT_ID"
    )

    if not token or not chat_id:
        raise RuntimeError(
            "Faltan TELEGRAM_BOT_TOKEN o TELEGRAM_CHAT_ID "
            "en GitHub Secrets"
        )

    url = (
        f"https://api.telegram.org/bot{token}/sendMessage"
    )

    # Telegram limita cada mensaje a 4096 caracteres
    chunks = [
        message[i:i + 3900]
        for i in range(0, len(message), 3900)
    ]

    for chunk in chunks:
        payload = urllib.parse.urlencode({
            "chat_id": chat_id,
            "text": chunk,
            "parse_mode": "HTML",
            "disable_web_page_preview": "true"
        }).encode("utf-8")

        request = urllib.request.Request(
            url,
            data=payload
        )

        with urllib.request.urlopen(
            request,
            timeout=25
        ) as response:

            result = json.loads(response.read())

        if not result.get("ok"):
            raise RuntimeError(
                "Telegram no pudo enviar el mensaje"
            )


# --------------------------------------------------
# EJECUCIÓN
# --------------------------------------------------

def main():
    now = datetime.now(MADRID)

    # El informe programado solo se envía
    # a las 22:00 de Madrid.
    # La ejecución manual desde GitHub sí envía siempre.

    event_name = os.environ.get(
        "GITHUB_EVENT_NAME", ""
    )

    if (
        event_name != "workflow_dispatch"
        and now.hour != 22
    ):
        print(
            f"No es la hora del informe en Madrid: "
            f"{now.strftime('%H:%M')}. No se envía."
        )
        return

    report = build_report()

    send_telegram(report)

    print("Informe enviado a Telegram.")


if __name__ == "__main__":
    main()


 
