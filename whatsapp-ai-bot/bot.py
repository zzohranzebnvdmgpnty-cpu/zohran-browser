"""WhatsApp AI chatbot powered by Claude.

Twilio forwards every WhatsApp message you send to this server's /whatsapp
webhook. The server asks Claude for a reply and sends it back to your
WhatsApp chat through Twilio. Works with WhatsApp on iPhone (or any phone).

Commands you can send in the chat:
  /reset  - forget the conversation and start fresh
  /help   - show the commands
"""

import os
import threading
from collections import defaultdict

import anthropic
from flask import Flask, Response, request
from twilio.request_validator import RequestValidator
from twilio.rest import Client as TwilioClient

# ---- Configuration (set these as environment variables) --------------------
TWILIO_ACCOUNT_SID = os.environ["TWILIO_ACCOUNT_SID"]
TWILIO_AUTH_TOKEN = os.environ["TWILIO_AUTH_TOKEN"]
# The Twilio WhatsApp number, e.g. "whatsapp:+14155238886" for the sandbox.
TWILIO_WHATSAPP_FROM = os.environ.get("TWILIO_WHATSAPP_FROM", "whatsapp:+14155238886")
# Optional: only answer these numbers (comma separated, e.g. "whatsapp:+15551234567").
ALLOWED_NUMBERS = {n.strip() for n in os.environ.get("ALLOWED_NUMBERS", "").split(",") if n.strip()}
# Set to "false" only while testing locally without a public URL.
VALIDATE_TWILIO_SIGNATURE = os.environ.get("VALIDATE_TWILIO_SIGNATURE", "true").lower() != "false"

MODEL = "claude-opus-5-5"
MAX_HISTORY_MESSAGES = 40      # keep the last 20 back-and-forth exchanges
WHATSAPP_CHUNK = 1500          # WhatsApp/Twilio limit is 1600 characters per message

SYSTEM_PROMPT = (
    "You are a friendly, helpful AI assistant chatting with the user on WhatsApp. "
    "Keep replies short and conversational, like a text message, unless the user "
    "asks for detail. WhatsApp formatting only: *bold*, _italic_, ~strike~, and "
    "simple lists. Do not use Markdown headings, tables or links in [text](url) form. "
    "Reply in the same language the user writes in."
)

# ---- Clients ----------------------------------------------------------------
claude = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY
twilio = TwilioClient(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)
validator = RequestValidator(TWILIO_AUTH_TOKEN)
app = Flask(__name__)

# Conversation memory per WhatsApp number (in RAM; cleared on restart).
histories: dict[str, list[dict]] = defaultdict(list)
locks: dict[str, threading.Lock] = defaultdict(threading.Lock)


def ask_claude(user_id: str, text: str) -> str:
    history = histories[user_id]
    history.append({"role": "user", "content": text})
    del history[:-MAX_HISTORY_MESSAGES]
    if history and history[0]["role"] != "user":  # history must start with a user turn
        history.pop(0)

    try:
        response = claude.beta.messages.create(
            model=MODEL,
            max_tokens=16000,
            system=SYSTEM_PROMPT,
            messages=history,
            output_config={"effort": "low"},  # fast, chatty replies
            # If Claude declines for safety reasons, let the API retry on a fallback model.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
    except anthropic.RateLimitError:
        history.pop()
        return "I'm getting too many messages right now - please try again in a minute."
    except anthropic.APIStatusError as e:
        history.pop()
        app.logger.error("Claude API error %s: %s", e.status_code, e.message)
        return "Sorry, something went wrong on my side. Please try again."
    except anthropic.APIConnectionError:
        history.pop()
        return "I couldn't reach the AI service. Please try again shortly."

    if response.stop_reason == "refusal":
        history.pop()
        return "Sorry, I can't help with that one."

    reply = "".join(b.text for b in response.content if b.type == "text").strip()
    if not reply:
        reply = "(no reply)"
    history.append({"role": "assistant", "content": reply})
    return reply


def send_whatsapp(to: str, text: str) -> None:
    for i in range(0, len(text), WHATSAPP_CHUNK):
        twilio.messages.create(from_=TWILIO_WHATSAPP_FROM, to=to, body=text[i:i + WHATSAPP_CHUNK])


def handle_message(sender: str, text: str) -> None:
    with locks[sender]:  # answer one message at a time per person, in order
        command = text.strip().lower()
        if command == "/reset":
            histories.pop(sender, None)
            reply = "Conversation cleared. What would you like to talk about?"
        elif command == "/help":
            reply = "Just send me a message!\n\n*/reset* - start a new conversation\n*/help* - show this help"
        else:
            reply = ask_claude(sender, text)
        try:
            send_whatsapp(sender, reply)
        except Exception:
            app.logger.exception("Failed to send WhatsApp reply")


@app.post("/whatsapp")
def whatsapp_webhook():
    if VALIDATE_TWILIO_SIGNATURE:
        url = request.url.replace("http://", "https://", 1) if request.headers.get("X-Forwarded-Proto") == "https" else request.url
        if not validator.validate(url, request.form, request.headers.get("X-Twilio-Signature", "")):
            return Response("Forbidden", status=403)

    sender = request.form.get("From", "")
    text = request.form.get("Body", "")

    if ALLOWED_NUMBERS and sender not in ALLOWED_NUMBERS:
        return Response("<Response/>", mimetype="text/xml")
    if not text.strip():
        text = "(The user sent a photo, voice note or file without text. Tell them you can only read text for now.)"

    # Reply in the background: Twilio waits only 15 seconds for this webhook.
    threading.Thread(target=handle_message, args=(sender, text), daemon=True).start()
    return Response("<Response/>", mimetype="text/xml")


@app.get("/")
def health():
    return "WhatsApp AI bot is running."


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
