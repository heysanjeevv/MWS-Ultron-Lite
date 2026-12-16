"""Short, plain explanations of market words, in English and Hinglish."""
GLOSSARY = {
    "rsi": ("RSI measures momentum from 0 to 100. Above 70 means the move is stretched up, below 30 stretched down. It is not a buy or sell signal on its own.",
            "RSI momentum naapta hai, 0 se 100 tak. 70 ke upar matlab move kaafi khinch gaya hai, 30 ke neeche matlab zyada gir chuka hai. Akele ye buy ya sell signal nahi hai."),
    "vwap": ("VWAP is the day's average price weighted by volume. Price above VWAP means buyers have control of the day; below means sellers.",
             "VWAP din ka volume ke hisaab se average price hai. Price VWAP ke upar ho to din buyers ka, neeche ho to sellers ka."),
    "ema": ("EMA is a moving average that gives more weight to recent prices. Price above the 20 and 50 EMA usually means an uptrend.",
            "EMA ek moving average hai jo naye prices ko zyada weight deta hai. Price 20 aur 50 EMA ke upar ho to aam taur par uptrend hota hai."),
    "support": ("Support is a price area where buyers stepped in before, so falls have stopped there.",
                "Support wo area hai jahan pehle buyers aaye the aur girawat ruk gayi thi."),
    "resistance": ("Resistance is a price area where sellers came in before, so rallies stalled there.",
                   "Resistance wo area hai jahan pehle sellers aaye the aur tezi ruk gayi thi."),
    "fvg": ("A fair value gap is a three-candle gap where price moved so fast that the middle candle left an unfilled zone. Price often comes back to test it.",
            "Fair value gap teen candles ka gap hai jahan price itni tezi se bhaga ki beech me khaali zone reh gaya. Price aksar wapas aakar use test karta hai."),
    "order block": ("An order block is the last opposite candle before a strong move, seen as a zone where big orders sat.",
                    "Order block strong move se pehle ki aakhri ulti candle hai, jise bade orders ka zone maana jata hai."),
    "bos": ("Break of structure means price broke the last swing high in an uptrend, or swing low in a downtrend, so the trend continues.",
            "Break of structure matlab uptrend me pichla swing high ya downtrend me swing low toot gaya, yaani trend jaari hai."),
    "choch": ("Change of character is the first break against the trend: the first sign the trend may be turning.",
              "Change of character trend ke against pehla break hai, pehla ishara ki trend palat sakta hai."),
    "stop loss": ("A stop loss is the price where you exit to cap your loss if the trade goes wrong. Decide it before you enter.",
                  "Stop loss wo price hai jahan trade galat jaane par aap nikal jaate ho taaki loss limited rahe. Entry se pehle tay karo."),
    "vix": ("India VIX is the market's fear gauge, based on Nifty option prices. Low VIX means calm, high VIX means big swings expected.",
            "India VIX market ka dar ka meter hai, Nifty options se banta hai. VIX kam to market shaant, zyada to bade swings ki ummeed."),
    "pcr": ("Put-call ratio compares open interest in puts and calls. Above 1 is often read as support from put writers, below 0.7 as weakness.",
            "Put-call ratio puts aur calls ka open interest compare karta hai. 1 ke upar aksar support maana jata hai, 0.7 ke neeche kamzori."),
    "open interest": ("Open interest is the number of futures or option contracts still open. Rising OI with rising price shows fresh buying.",
                      "Open interest abhi tak khule futures ya options contracts ki ginti hai. Price ke saath OI badhe to naya buying aa raha hai."),
    "breakout": ("A breakout is when price closes beyond resistance or support with strength. Many breakouts fail, so wait for the close and volume.",
                 "Breakout tab hota hai jab price resistance ya support ke paar zor se close kare. Kaafi breakouts fail hote hain, isliye close aur volume dekho."),
    "pe ratio": ("P/E is share price divided by earnings per share: how many years of today's profit you are paying for.",
                 "P/E share price ko EPS se divide karke aata hai, yaani aap aaj ke profit ke kitne saal ka daam de rahe ho."),
    "sip": ("A SIP invests a fixed amount every month, so you buy more units when prices are low and fewer when high.",
            "SIP har mahine fix amount invest karta hai, to price kam ho tab zyada units aur zyada ho tab kam units milte hain."),
    "liquidity": ("Liquidity in price action means clusters of stop losses above swing highs or below swing lows that big players often target.",
                  "Price action me liquidity matlab swing high ke upar ya swing low ke neeche jama stop losses, jinhe bade players aksar target karte hain."),
    "atr": ("ATR, average true range, is the typical size of one candle's move. It helps set stops that are not too tight.",
            "ATR yaani average true range, ek candle ka aam move kitna hota hai. Isse stop loss bahut tight nahi lagta."),
    "gap up": ("A gap up is when the market opens above the previous day's close, usually on overnight news or global cues.",
               "Gap up tab hota hai jab market pichle din ke close se upar khule, aksar raat ki news ya global cues se."),
    "option chain": ("An option chain lists every strike's calls and puts with price, volume and open interest for one expiry.",
                     "Option chain ek expiry ke har strike ke calls aur puts ka price, volume aur open interest dikhata hai."),
    "fii": ("FIIs are foreign institutional investors. Heavy FII selling usually weighs on large caps; DIIs are Indian institutions like mutual funds.",
            "FII videshi institutional investors hain. Bhaari FII selling aksar large caps ko dabati hai; DII Indian institutions hain jaise mutual funds."),
    "smc": ("Smart Money Concepts read the chart through structure breaks, order blocks, fair value gaps and liquidity, the footprints of big players.",
            "Smart Money Concepts chart ko structure break, order block, FVG aur liquidity se padhte hain, yaani bade players ke nishaan."),
}
ALIASES = {"relative strength index": "rsi", "moving average": "ema", "fair value gap": "fvg", "ob": "order block",
           "break of structure": "bos", "change of character": "choch", "stoploss": "stop loss", "sl": "stop loss",
           "india vix": "vix", "put call ratio": "pcr", "oi": "open interest", "p/e": "pe ratio", "pe": "pe ratio",
           "smart money": "smc", "dii": "fii", "average true range": "atr", "gap down": "gap up"}


from .knowledge import K as _K, ALIASES as _KA
for _k, _v in _K.items():
    GLOSSARY.setdefault(_k, _v)
for _k, _v in _KA.items():
    ALIASES.setdefault(_k, _v)


def lookup(text: str):
    t = " " + text.lower() + " "
    keys = sorted(list(GLOSSARY) + list(ALIASES), key=len, reverse=True)
    import re
    for k in keys:
        if re.search(r"(?<![a-z])" + re.escape(k) + r"(?![a-z])", t):
            return ALIASES.get(k, k)
    return None
