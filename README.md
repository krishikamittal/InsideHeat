# InsideHeat

A prototype web app that estimates how hot a room or home may get in summer and suggests ways to cool it. Built with AI assistance.

## The problem
Weather apps show the outdoor temperature, not how hot your own room might become.

## What it does
- Check a single room or a whole home with a few simple questions
- Take photos; Google's Gemini describes what it sees and you confirm it
- Estimate the indoor peak using your city's average May weather (Open-Meteo)
- "Try a fix": see the estimated effect and rough cost of each change
- PDF report and a Hindi option

## Built with
Python, FastAPI, SQLAlchemy, SQLite, HTML and JavaScript, Gemini API, ReportLab.

## Limitations
- The heat model is a simple, **uncalibrated** prototype. It has not been compared with real indoor readings and ignores humidity and wind.
- Costs are unsourced rough assumptions, not quotes.
- No password reset or rate limiting. Not ready for public use.
- On the Gemini free tier, Google may use and review uploaded photos.

## Run it (Windows)
    python -m venv .venv
    .venv\Scripts\activate
    pip install -r requirements.txt
    python -m uvicorn app.main:app

On Mac or Linux, activate with `source .venv/bin/activate`. Open http://127.0.0.1:8000.

For photo checks, put your own Gemini API key in a file named `gemini_key.txt`. Never commit it.

Tests: `python -m pytest`
