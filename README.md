# KTTC FAQ Chatbot

This project is a local FAQ chatbot for Kenya Technical Trainers College (KTTC). It answers user questions using a local FAQ database and heuristic matching, so it works without requiring a paid OpenAI account.

## What it does

- Responds to FAQ questions from a local database
- Matches greetings, known intents, and keywords
- Falls back to a friendly local response when no direct FAQ answer exists
- Admin live chat and trainer chat support voice recording, multilingual input, and speaker playback
- Uses a hybrid backend strategy: first local FAQ matching, then optional Groq free cloud API, then local model fallback if no external answer is available
- Admin dashboard shows a performance trend line graph for quick monitoring
- Optionally supports OpenAI if you provide `OPENAI_API_KEY`, but OpenAI is not required

## Run locally

### 1. Backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

If you want optional OpenAI support, install the OpenAI SDK separately and set your API key:

```powershell
pip install openai
$env:OPENAI_API_KEY = "your_api_key_here"
python app.py
```

If you want to use Groq free cloud API as part of the hybrid setup, set these environment variables:

```powershell
$env:GROQ_API_KEY = "your_groq_api_key_here"
$env:GROQ_API_URL = "https://api.groq.dev/v1/steps"
$env:GROQ_API_MODEL = "groq-3.5-mini"
python app.py
```

If no `GROQ_API_KEY` is set, the backend will fall back to the local FAQ matching model.

If no `OPENAI_API_KEY` is set, the chatbot will still work using the local FAQ agent.

### 2. Frontend

```powershell
cd frontend
npm install
npm start
```

Open `http://localhost:3000` in your browser. Then use:

- `http://localhost:3000/admin/login` for the admin portal
- `http://localhost:3000/trainer/login` for the trainer portal

### Quick start on Windows

If you want to launch the backend and frontend together, double-click `run-chatbot.bat` from the project root after you have installed Python and Node.

## Notes

- You must run the frontend server and open the site through `http://localhost:3000`. Opening files directly from the project folder with `file://` will not work for the chatbot, voice recorder, and chart features.
- Voice input/output depends on browser support for `SpeechRecognition` and `speechSynthesis`, and it works best in Chrome or Edge.
- The backend stores FAQ entries and trainer/admin data in `backend/kttc.db`.
- The `/api/chat` endpoint answers questions from the local FAQ system by default.
- You can add and manage FAQs through the admin/trainer interfaces.
- This repository is designed to work without billing or paid APIs.

- The backend stores FAQ entries and trainer/admin data in `backend/kttc.db`.
- The `/api/chat` endpoint answers questions from the local FAQ system by default.
- You can add and manage FAQs through the admin/trainer interfaces.
- This repository is designed to work without billing or paid APIs.
