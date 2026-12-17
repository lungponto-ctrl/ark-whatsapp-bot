import hashlib
import hmac
from flask import Flask, jsonify, request
from ai_service import (
    FALLBACK_MESSAGE,
    HANDOFF_MESSAGE,
    OPT_OUT_MESSAGE,
    WELCOME_MESSAGE,
    generate_ai_reply,
    is_opt_out_request,
    wants_human_handoff,
)
from config import Config
from database import BotDatabase
from whatsapp_client import WhatsAppClient

app = Flask(__name__)
db = BotDatabase()
wa = WhatsAppClient()


def _is_valid_meta_signature(raw_body: bytes, signature_header: str) -> bool:
    """Valida X-Hub-Signature-256 quando APP_SECRET estiver configurado."""
    if not Config.APP_SECRET:
        return True
    if not signature_header or not signature_header.startswith("sha256="):
        return False

    received_sig = signature_header.split("=", 1)[1].strip()
    expected_sig = hmac.new(
        Config.APP_SECRET.encode("utf-8"),
        raw_body,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected_sig, received_sig)


def _process_incoming_text(sender_phone: str, wamid: str, text: str):
    if db.is_duplicate_message(wamid):
        return

    db.purge_old_data()

    clean_text = (text or "").strip()
    if not clean_text:
        return

    # 1. Opt-out / privacidade
    if is_opt_out_request(clean_text):
        db.set_opt_out(sender_phone, True)
        wa.send_text_message(sender_phone, OPT_OUT_MESSAGE)
        return

    # 2. Pedido de atendimento humano
    if wants_human_handoff(clean_text):
        db.set_bot_enabled(sender_phone, False)
        db.add_message(sender_phone, "user", clean_text)
        wa.send_text_message(sender_phone, HANDOFF_MESSAGE)
        return

    # 3. Respeita conversa pausada ou opt-out
    if not db.can_bot_reply(sender_phone):
        db.add_message(sender_phone, "user", clean_text)
        return

    # 4. Primeira interação: envia apresentação completa com serviços e avisos
    is_first_contact = len(db.get_recent_messages(sender_phone, limit=1)) == 0
    if is_first_contact:
        db.add_message(sender_phone, "user", clean_text)
        ai_reply = generate_ai_reply(clean_text, [])
        composed_reply = f"{WELCOME_MESSAGE}\n\n{ai_reply}" if ai_reply else WELCOME_MESSAGE
        if wa.send_text_message(sender_phone, composed_reply[:4096]):
            db.add_message(sender_phone, "assistant", composed_reply[:4096])
        return

    # 5. Interações seguintes com contexto recente
    history = db.get_recent_messages(sender_phone)
    db.add_message(sender_phone, "user", clean_text)

    reply = generate_ai_reply(clean_text, history) or FALLBACK_MESSAGE
    if wa.send_text_message(sender_phone, reply):
        db.add_message(sender_phone, "assistant", reply)


@app.get("/health")
def health():
    return jsonify({"status": "ok", "bot": Config.BOT_NAME}), 200


@app.route("/webhook", methods=["GET", "POST"])
def webhook():
    if request.method == "GET":
        mode = request.args.get("hub.mode")
        token = request.args.get("hub.verify_token")
        challenge = request.args.get("hub.challenge")

        if mode == "subscribe" and Config.VERIFY_TOKEN and token == Config.VERIFY_TOKEN:
            return challenge or "", 200
        return jsonify({"error": "forbidden"}), 403

    raw_body = request.get_data()
    sig_header = request.headers.get("X-Hub-Signature-256", "")
    if not _is_valid_meta_signature(raw_body, sig_header):
        return jsonify({"error": "invalid signature"}), 401

    payload = request.get_json(silent=True) or {}
    if payload.get("object") != "whatsapp_business_account":
        return jsonify({"status": "ignored"}), 200

    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            for msg in value.get("messages", []):
                if msg.get("type") == "text":
                    sender = msg.get("from", "")
                    wamid = msg.get("id", "")
                    body_text = (msg.get("text") or {}).get("body", "")
                    if sender:
                        _process_incoming_text(sender, wamid, body_text)

    return jsonify({"status": "ok"}), 200


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)