#!/bin/bash
# Homelab: saca el ID de los chats del bot de Telegram y comprueba que el bot
# puede escribir en cada uno.
# - Pide el token SIN mostrarlo; no queda en el historial ni en la lista
#   de procesos (Python lo lee con getpass).
# - Solo lee: getUpdates y getChat. No envía nada.
# - Si un grupo pasó a supergrupo, lo dice y da el ID nuevo (-100...).
# - No necesita sudo.
# ANTES: escribe algo al bot (en un grupo, /start@usuario_del_bot).
set -eu
codigo=$(cat <<'EOF'
import getpass, json, sys, urllib.request, urllib.error

token = getpass.getpass("Token del bot (no se ve al pegarlo): ").strip()
if ":" not in token:
    sys.exit("No parece un token de BotFather (numero:letras).")

def api(metodo, **params):
    url = f"https://api.telegram.org/bot{token}/{metodo}"
    datos = json.dumps(params).encode()
    req = urllib.request.Request(url, data=datos,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        return json.load(e)

d = api("getUpdates")
if not d.get("ok"):
    sys.exit("Telegram no acepta el token.")

vistos, migrados = {}, {}
for u in d.get("result", []):
    m = (u.get("message") or u.get("edited_message")
         or u.get("my_chat_member") or {})
    c = m.get("chat")
    if not c:
        continue
    vistos[c["id"]] = (c.get("type"), c.get("first_name") or c.get("title"))
    if m.get("migrate_to_chat_id"):
        migrados[c["id"]] = m["migrate_to_chat_id"]
for viejo, nuevo in migrados.items():
    vistos.setdefault(nuevo, ("supergroup", vistos[viejo][1]))

if not vistos:
    sys.exit("Sin mensajes: escribe algo al bot y vuelve a ejecutarlo.")

for i, (tipo, nombre) in vistos.items():
    r = api("getChat", chat_id=i)
    if r.get("ok"):
        estado = "el bot puede escribir"
    else:
        estado = "NO VALE: " + r.get("description", "error")
    extra = f" (pasó a supergrupo: usa {migrados[i]})" if i in migrados else ""
    print(f"Chat {tipo} de {nombre}: {i} -> {estado}{extra}")
EOF
)
exec python3 -I -c "$codigo"
