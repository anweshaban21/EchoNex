"""
Phone AI Agent — Twilio + Claude
Answers your calls and holds a full voice conversation using AI.
"""

from xmlrpc import client

from flask import Flask, request
from twilio.twiml.voice_response import VoiceResponse, Gather
import anthropic
import os
import json
from dotenv import load_dotenv
load_dotenv(override=True)  
app = Flask(__name__)

client = anthropic.Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))


conversations = {}


AGENT_NAME = "Alex"
SYSTEM_PROMPT = f"""You are {AGENT_NAME}, a friendly and helpful voice assistant answering calls on behalf of the phone owner.

Important rules:
- Keep ALL responses under 2-3 short sentences. You are speaking, not writing.
- Be natural and conversational, like a real person on the phone.
- If asked to take a message, confirm the caller's name and message clearly.
- If you don't know something, say so honestly and offer to pass the message along.
- Never say you are an AI unless directly asked. If asked, be honest.
- End the call politely if the caller says goodbye or thanks and hangs up.
"""
GREETING = f"Hello! This is {AGENT_NAME}. How can I help you today?"


@app.route("/voice", methods=["POST"])
def incoming_call():
    """Twilio calls this when someone calls your number."""
    call_sid = request.form.get("CallSid")
    caller = request.form.get("From", "Unknown")

    print(f"[CALL] Incoming from {caller} | SID: {call_sid}")

    
    conversations[call_sid] = []

    response = VoiceResponse()
    gather = Gather(
        input="speech",
        action="/respond",
        method="POST",
        timeout=5,
        speech_timeout="auto",
        language="en-IN",  # Indian English 
    )
    gather.say(GREETING, voice="Polly.Joanna", language="en-US")
    response.append(gather)

   
    response.say("I didn't catch that. Please call again. Goodbye!", voice="Polly.Joanna")
    response.hangup()

    return str(response)


@app.route("/respond", methods=["POST"])
def respond():
    """Called every time the caller finishes speaking."""
    call_sid = request.form.get("CallSid")
    caller_speech = request.form.get("SpeechResult", "").strip()
    confidence = request.form.get("Confidence", "0")

    print(f"[SPEECH] '{caller_speech}' (confidence: {confidence})")

    if not caller_speech:
        response = VoiceResponse()
        gather = Gather(
            input="speech",
            action="/respond",
            method="POST",
            timeout=5,
            speech_timeout="auto",
            language="en-IN",
        )
        gather.say("Sorry, I didn't catch that. Could you repeat?", voice="Polly.Joanna")
        response.append(gather)
        return str(response)

    
    if call_sid not in conversations:
        conversations[call_sid] = []

    
    conversations[call_sid].append({
        "role": "user",
        "content": caller_speech
    })

    
    try:
        ai_response = client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=120,
            system=SYSTEM_PROMPT,
            messages=conversations[call_sid],
        )
        reply = ai_response.content[0].text.strip()
    except Exception as e:
        print(f"[ERROR] Claude API error: {e}")
        reply = "Sorry, I'm having a little trouble right now. Could you call back in a moment?"

    print(f"[REPLY] {reply}")

    
    conversations[call_sid].append({
        "role": "assistant",
        "content": reply
    })

    
    end_phrases = ["goodbye", "bye", "thank you, bye", "hang up", "that's all"]
    should_end = any(p in caller_speech.lower() for p in end_phrases)

    response = VoiceResponse()

    if should_end:
        response.say(reply, voice="Polly.Joanna")
        response.hangup()
        # Clean up memory
        conversations.pop(call_sid, None)
    else:
        gather = Gather(
            input="speech",
            action="/respond",
            method="POST",
            timeout=6,
            speech_timeout="auto",
            language="en-IN",
        )
        gather.say(reply, voice="Polly.Joanna")
        response.append(gather)
        # If caller goes silent after reply
        response.say("I think we got disconnected. Feel free to call again. Goodbye!", voice="Polly.Joanna")
        response.hangup()

    return str(response)


@app.route("/status", methods=["POST"])
def call_status():
    """Twilio posts call status updates here."""
    call_sid = request.form.get("CallSid")
    status = request.form.get("CallStatus")
    print(f"[STATUS] Call {call_sid} → {status}")

    # Clean up completed calls
    if status in ("completed", "failed", "busy", "no-answer"):
        conversations.pop(call_sid, None)

    return "", 204


@app.route("/health")
def health():
    return {"status": "ok", "agent": AGENT_NAME}, 200


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    print(f"Starting Phone AI Agent on port {port}...")
    app.run(host="0.0.0.0", port=port, debug=False)