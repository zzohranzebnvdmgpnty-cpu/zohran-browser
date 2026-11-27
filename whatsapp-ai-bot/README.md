# WhatsApp AI Bot (Claude)

Chat with an AI in WhatsApp on your iPhone. You message a WhatsApp number, and the AI (Claude) answers in the same chat.

```
iPhone WhatsApp  ->  Twilio  ->  this server (bot.py)  ->  Claude AI
       ^                                                      |
       +------------------ reply ------------------------------+
```

## What you need
1. An **Anthropic API key**: https://console.anthropic.com (Settings -> API Keys)
2. A free **Twilio** account: https://www.twilio.com/try-twilio
3. A place to run the server with a public HTTPS address, such as Render, Railway or Fly.io. For testing on your computer you can use `ngrok`.

## Step 1: Connect your iPhone's WhatsApp to the Twilio Sandbox
1. In the Twilio Console go to **Messaging -> Try it out -> Send a WhatsApp message**.
2. It shows a number (usually **+1 415 523 8886**) and a code like `join happy-tiger`.
3. On your iPhone, open WhatsApp, start a chat with that number, and send the code.
4. Save the number as a contact, for example "AI Bot".

## Step 2: Run the server

### Option A: deploy on Render (no computer needed afterwards)
1. Push this folder to GitHub (it already is, in this repo).
2. On https://render.com create a **New Web Service** from the repo.
   - Root directory: `whatsapp-ai-bot`
   - Build command: `pip install -r requirements.txt`
   - Start command: `gunicorn -w 1 --threads 8 -b 0.0.0.0:$PORT bot:app`
3. Add these environment variables:

| Name | Value |
|---|---|
| `ANTHROPIC_API_KEY` | your Anthropic key |
| `TWILIO_ACCOUNT_SID` | from the Twilio Console home page |
| `TWILIO_AUTH_TOKEN` | from the Twilio Console home page |
| `TWILIO_WHATSAPP_FROM` | `whatsapp:+14155238886` (the sandbox number) |
| `ALLOWED_NUMBERS` | optional: `whatsapp:+YOURNUMBER` so only you can use it |

### Option B: run on your computer for testing
```bash
cd whatsapp-ai-bot
pip install -r requirements.txt
export ANTHROPIC_API_KEY=...  TWILIO_ACCOUNT_SID=...  TWILIO_AUTH_TOKEN=...
python bot.py
# in another terminal:
ngrok http 5000
```

## Step 3: Point Twilio at your server
In Twilio: **Messaging -> Try it out -> Send a WhatsApp message -> Sandbox settings**.
Set **"When a message comes in"** to:

```
https://YOUR-SERVER-ADDRESS/whatsapp
```
Method: **POST**. Save.

## Step 4: Chat
Open WhatsApp on your iPhone and message the bot. Commands:
- `/reset`: start a new conversation
- `/help`: show the commands

## Notes
- Use `gunicorn -w 1` (one worker): the conversation memory is kept in RAM, so it is shared only within one process and cleared when the server restarts.
- The bot uses the model `claude-opus-5-5` at low effort for quick replies. You can change `MODEL` in `bot.py`. `claude-haiku-5-5` is much cheaper.
- If Claude declines a message for safety reasons, the API retries it on a fallback model automatically (`fallbacks="default"`).
- The Twilio Sandbox is free for testing, but you must send the `join` code again every 72 hours. For a permanent bot with its own number, register a WhatsApp sender in Twilio (needs a Meta business profile).
- Photos and voice notes aren't supported yet. The bot replies that it reads text only.
