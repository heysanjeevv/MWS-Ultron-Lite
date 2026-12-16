# MWS Ultron Lite: step-by-step guide

## 1. What you need

- A Mac with **Apple Silicon** (M1 or newer) and **macOS 14** or later.
- **Python 3.12** from [python.org](https://www.python.org/downloads/macos/). Check it in Terminal with `python3.12 --version`.
- An internet connection.

## 2. Download

```bash
git clone https://github.com/heysanjeevv/MWS-Ultron-Lite.git
cd MWS-Ultron-Lite
```

Without git: click **Code → Download ZIP** on the GitHub page, unzip it, then:

```bash
cd ~/Downloads/MWS-Ultron-Lite-main
```

## 3. Start

```bash
zsh start.sh
```

The first run takes a few minutes. The speech model is also downloaded once, the first time you speak.

## 4. Allow permissions

Open the **⋯ menu → shield icon**, then allow these in System Settings:

| Permission | Why |
|---|---|
| **Microphone** | To hear your question |
| **Accessibility** | So the ⌥ Option tap works in every app |
| **Screen Recording** | Only for "mera chart padho", which reads the chart on your screen |

Restart the app once afterwards.

## 5. Ask

Tap the **left ⌥ Option key** once and speak, or type your question. Try:

- "Market kyun gir raha hai?"
- "Infosys kaisa hai?"
- "TCS ke fundamentals"
- "Nifty ka support kya hai?"
- "Top losers batao"

Add "short mein" when you want only the figures.

## 6. Full screen

Say **"Trade Room kholo"**, or click the full-screen icon in the ⋯ menu. Use the ‹ › arrows to move between **Market Today**, **Options**, **News & Movers** and **World & Money**. Press **Esc** to leave.

![Market Today](screenshots/01-market-today.png)

While it answers, the board shows the stock or topic being explained, then comes back by itself:

![Answer screen](screenshots/05-answer-screen.png)

## 7. Switch on AI explanations (optional)

Needed for full explanations and for open questions such as "Infosys ka CEO kaun hai?".

1. Install [Claude Code](https://claude.com/claude-code), type `claude` in Terminal and sign in with your own account.
2. In the app, open **⋯ menu → Connections** and choose **Claude Code**.

This uses your own Claude plan. If its limit runs out, the app says so, and prices, charts and news keep working.

## 8. Language and voice

- The **EN / HI** button in the ⋯ menu sets the reply language.
- The **sound-bars icon** opens the 40 voices. Click one to hear it. Male voices are called ULTRON, female voices FRIDAY.

## 9. Make it a Mac app (optional)

```bash
.venv/bin/pip install py2app
ULTRON_LITE=1 .venv/bin/python setup.py py2app -A --dist-dir dist-lite --bdist-base build-lite
cp -R "dist-lite/ULTRON Lite.app" ~/Desktop/
```

The app runs from this folder, so keep the folder where it is.

## If something does not work

| Problem | Fix |
|---|---|
| Nothing happens on ⌥ Option | Allow **Accessibility**, then restart |
| It cannot hear you | Allow **Microphone** and check the input in System Settings → Sound |
| Open questions are not answered | Check step 7: Claude Code signed in and selected |
| "Already running" | Quit the other copy from the menu bar |
| Anything else | Read the log: `~/Library/Application Support/Friday/app.log` |

*ULTRON Lite is an information and learning tool, not investment advice.*
