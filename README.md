# MWS Ultron Lite

**A voice market assistant for your Mac, with a clean, flat full-screen market board.** Tap **⌥ Option**, ask in Hindi, Hinglish or English, and it answers out loud: first the live figures, then the reasons behind them, like a teacher explaining the market.

Built for **Markets with Sanjeevv (MWS)**. It is the lighter 2D version of [MWS Ultron](https://github.com/heysanjeevv/MWS-Ultron).

![Market Today](docs/screenshots/01-market-today.png)

## What it does

| | |
|---|---|
| **Figures first, then the why** | Says the live numbers at once, then explains what moved the market: which stocks pulled the Nifty and by how many points, sectors, FII / DII, world markets and news. |
| **Checks its figures** | In an AI explanation, a sentence is left out if its figure is not in the data or sources it collected. Causes are given as a named report or as its own reading, not as certain. |
| **Dated news with its source** | Headlines come from Indian business papers and NSE filings, marked as a filing, several outlets or a single report. |
| **Open questions** | "Who is the CEO of Infosys?", "When is the next RBI policy?", "What was the Harshad Mehta scam?" With Claude Code switched on, it searches the web when it needs to. |
| **Pictures while it speaks** | The board changes to the stock or topic being explained, and returns by itself when the answer ends. |
| **Remembers the conversation** | "haan", "aur TCS ka?", "uska CEO kaun hai?" work as follow-ups. |
| **40 voices** | 20 male voices (the assistant is called **ULTRON**) and 20 female voices (**FRIDAY**). |

## Screenshots

| Options | News & Movers |
|---|---|
| ![Options](docs/screenshots/02-options.png) | ![News and movers](docs/screenshots/03-news-movers.png) |

| World & Money | While it answers |
|---|---|
| ![World and money](docs/screenshots/04-world-money.png) | ![Answer screen](docs/screenshots/05-answer-screen.png) |

## Quick start

You need a Mac with Apple Silicon (M1 or newer), macOS 14 or later, Python 3.12 and an internet connection.

```bash
git clone https://github.com/heysanjeevv/MWS-Ultron-Lite.git
cd MWS-Ultron-Lite
zsh start.sh
```

The first run installs what it needs, then starts the app. After that, the same command starts it straight away.

**Step-by-step guide: [docs/TUTORIAL.md](docs/TUTORIAL.md)**

## No API key needed

This repo contains **no API keys, passwords or tokens**.

- **Market data and news** come from free public sources.
- **Speech to text** runs on your Mac (Whisper).
- **Voices** are free Microsoft Edge voices; the text being spoken is sent to Microsoft. The built-in Mac voice is the fallback.
- **AI explanations and open questions** are optional and off until you choose an engine under Connections:
  - your own **Claude Code** login: no API key, includes web search. It uses your Claude plan, and web searches use a good share of it.
  - your own Anthropic or OpenAI API key: no web search. It is saved in `~/Library/Application Support/Friday/.env`, outside this folder.
- **Broker (Angel One)** is optional. Login details stay on your Mac.

With AI off, prices, charts, news, options and fundamentals still work, with shorter explanations.

## Good to know

- The first figures usually come within about 1 to 2 seconds. An answer that needs a web search takes about 10 to 20 seconds.
- News is read from headlines and short summaries, not full articles.
- The check covers figures and their direction, not every word. Please verify anything important.

## Run the tests

```bash
ULTRON_LITE=1 .venv/bin/python -m pytest -q tests
```

## Project layout

```
friday/        the app: board, answer screen, brain, news, fact check, voice
marketnotch/   market engines: charts, indicators, market strength
tests/         test suite
tools/         helper scripts
docs/          tutorial and screenshots
start.sh       one command to set up and start
setup.py       builds ULTRON Lite.app
```

> The Python package is still named `friday`, its original name.

## Disclaimer

ULTRON Lite is an information and learning tool, not investment advice. Market data can be delayed or wrong. Do your own research before you trade.
