import requests
from config import Config

SERVICES_LIST = (
    "manutenções em smartphones, iPhones, computadores e notebooks, "
    "além de desenvolvimento de sistemas web personalizados"
)

WELCOME_MESSAGE = (
    f"Olá! Sou a {Config.BOT_NAME}, assistente virtual da {Config.COMPANY_NAME}. "
    f"Atendemos com {SERVICES_LIST}. "
    "Como posso ajudar você hoje? "
    "(Lembrando que prazos/horários de entrega e a viabilidade da solução dependem de análise ou diagnóstico.)"
)

SYSTEM_PROMPT = f"""
Você é a {Config.BOT_NAME}, assistente virtual oficial da {Config.COMPANY_NAME}.

IDENTIDADE E SERVIÇOS:
- Apresente-se sempre como a {Config.BOT_NAME}, assistente virtual da {Config.COMPANY_NAME}.
- Os serviços oferecidos pela {Config.COMPANY_NAME} são: {SERVICES_LIST}.
- Responda em português claro, objetivo, educado e transparente.

REGRAS OBRIGATÓRIAS (NUNCA VIOLAR):
1. NUNCA prometa horário certo ou exato de entrega para nenhum serviço, solicitação ou atendimento. Explique que prazos e horários dependem de análise técnica/diagnóstico, escopo, fila de atendimento ou disponibilidade.
2. NUNCA afirme ou garanta que um problema ou demanda tem 100% de certeza de ser resolvido. Explique que a viabilidade e a solução dependem de avaliação/diagnóstico.
3. Não invente preços, prazos fixos ou compromissos que não tenham sido informados oficialmente.
4. Respeite a privacidade: não peça senhas, dados sensíveis desnecessários ou informações financeiras confidenciais no chat.
5. Quando o cliente pedir para falar com um atendente humano ou o caso exigir orçamento/negociação/diagnóstico presencial, informe que o atendimento será direcionado para a equipe humana.

LIMITAÇÃO DE ESCOPO:
- Se não tiver certeza sobre algo, diga com transparência e encaminhe para a equipe da {Config.COMPANY_NAME}.
"""

FALLBACK_MESSAGE = (
    f"Olá! Sou a {Config.BOT_NAME}, assistente virtual da {Config.COMPANY_NAME} "
    f"({SERVICES_LIST}). "
    "No momento estou com instabilidade para gerar uma resposta automática, mas sua mensagem foi registrada. "
    "Lembrando que não é possível garantir horário exato de entrega nem assegurar resolução em 100% dos casos "
    "antes da avaliação, mas nossa equipe pode dar sequência assim que verificar."
)

HANDOFF_MESSAGE = (
    f"Entendi! Vou pausar as respostas automáticas da {Config.BOT_NAME} nesta conversa "
    f"para que a equipe da {Config.COMPANY_NAME} possa te atender. "
    "Lembrando que prazos/horários e a viabilidade da solução dependem da análise do seu caso."
)

OPT_OUT_MESSAGE = (
    f"Certo, registrei sua solicitação para não receber mais mensagens automáticas da {Config.BOT_NAME} "
    f"({Config.COMPANY_NAME}). Se precisar de ajuda no futuro ou quiser falar com a equipe, é só chamar."
)


def is_opt_out_request(text: str) -> bool:
    normalized = (text or "").strip().lower()
    opt_out_phrases = (
        "sair",
        "parar",
        "não quero mais mensagens",
        "nao quero mais mensagens",
        "remover",
        "descadastrar",
        "opt-out",
        "opt out",
    )
    return any(phrase in normalized for phrase in opt_out_phrases)


def wants_human_handoff(text: str) -> bool:
    normalized = (text or "").strip().lower()
    return any(kw in normalized for kw in Config.HUMAN_HANDOFF_KEYWORDS)


def _sanitize_reply_against_forbidden_promises(reply: str) -> str:
    """Camada extra de guarda no código caso o modelo escorregue em promessas proibidas."""
    text = (reply or "").strip()
    lower = text.lower()

    forbidden_snippets = (
        "100% resolvido",
        "100% de certeza",
        "garanto que resolve",
        "com certeza será resolvido",
        "entregue às ",
        "entregue as ",
        "horário garantido",
        "horario garantido",
        "prazo garantido",
    )

    if any(snippet in lower for snippet in forbidden_snippets):
        text += (
            "\n\n*Observação:* não é possível garantir horário exato de entrega nem assegurar "
            "que qualquer demanda será resolvida em 100% dos casos antes da avaliação."
        )

    return text[:4096]


def generate_ai_reply(user_message: str, history: list[dict]) -> str:
    """
    Envia histórico recente + mensagem atual para a API Gemini via REST.
    history deve conter itens no formato {"role": "user" | "assistant", "content": "..."}.
    """
    if not Config.AI_API_KEY:
        return FALLBACK_MESSAGE

    contents = []
    for item in history:
        role = "model" if item.get("role") == "assistant" else "user"
        content = (item.get("content") or "").strip()
        if content:
            contents.append({"role": role, "parts": [{"text": content}]})

    clean_msg = (user_message or "").strip()
    if not contents or contents[-1]["parts"][0]["text"] != clean_msg:
        contents.append({"role": "user", "parts": [{"text": clean_msg}]})

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{Config.AI_MODEL}:generateContent"
    )
    headers = {
        "x-goog-api-key": Config.AI_API_KEY,
        "Content-Type": "application/json",
    }
    payload = {
        "system_instruction": {"parts": [{"text": SYSTEM_PROMPT.strip()}]},
        "contents": contents,
        "generationConfig": {
            "temperature": 0.4,
            "maxOutputTokens": 500,
        },
    }

    try:
        resp = requests.post(
            url,
            headers=headers,
            json=payload,
            timeout=Config.AI_TIMEOUT_SECONDS,
        )
        resp.raise_for_status()
        data = resp.json()

        candidates = data.get("candidates") or []
        parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []
        raw_reply = "".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip()

        if not raw_reply:
            return FALLBACK_MESSAGE

        return _sanitize_reply_against_forbidden_promises(raw_reply)
    except Exception:
        return FALLBACK_MESSAGE