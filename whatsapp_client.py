import requests
from config import Config


class WhatsAppClient:
    def __init__(self):
        self.token = Config.WA_TOKEN
        self.phone_number_id = Config.PHONE_NUMBER_ID
        self.graph_version = Config.GRAPH_VERSION

    @property
    def is_configured(self) -> bool:
        return bool(self.token and self.phone_number_id)

    def send_text_message(self, to_phone: str, text: str) -> bool:
        clean_phone = "".join(ch for ch in (to_phone or "") if ch.isdigit())
        clean_text = (text or "").strip()

        if not self.is_configured or not clean_phone or not clean_text:
            return False

        url = (
            f"https://graph.facebook.com/{self.graph_version}/"
            f"{self.phone_number_id}/messages"
        )
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
        }
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": clean_phone,
            "type": "text",
            "text": {
                "preview_url": False,
                "body": clean_text[:4096],
            },
        }

        try:
            resp = requests.post(
                url,
                headers=headers,
                json=payload,
                timeout=10,
            )
            resp.raise_for_status()
            return True
        except Exception:
            return False