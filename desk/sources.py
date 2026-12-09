"""Source credibility tiers and NSE sector map."""
import re

TIER1 = ["nseindia.com", "bseindia.com", "sebi.gov.in", "rbi.org.in", "pib.gov.in", "mca.gov.in",
         "reserve bank of india", "national stock exchange", "bse ltd"]
TIER2 = ["reuters", "bloomberg", "economictimes", "economic times", "livemint", "mint", "business-standard",
         "business standard", "moneycontrol", "businessline", "cnbc", "financialexpress", "financial express",
         "ndtv profit", "ndtvprofit", "yahoo", "the hindu", "hindustan times", "times of india", "zee business",
         "business today", "businesstoday", "forbes india", "bq prime", "the economic times"]
SOCIAL = re.compile(r"whatsapp|telegram|twitter|\bx\.com\b|reddit|youtube|instagram|facebook|forward|anonymous|"
                    r"unknown|tips? group|insider", re.I)

def credibility(source: str, url: str = ""):
    s = f"{source} {url}".lower()
    if SOCIAL.search(s):
        return 0.1, "social media / unverified"
    if any(x in s for x in TIER1):
        return 1.0, "regulator / exchange"
    if any(x in s for x in TIER2):
        return 0.8, "established financial media"
    return 0.35, "unknown publisher"

def url_is_tier1(url: str) -> bool:
    return any(d in (url or "").lower() for d in TIER1[:6])

SECTORS = {
    "RELIANCE": "Energy", "ONGC": "Energy", "BPCL": "Energy", "IOC": "Energy", "COALINDIA": "Mining",
    "TCS": "IT", "INFY": "IT", "HCLTECH": "IT", "WIPRO": "IT", "TECHM": "IT", "LTIM": "IT",
    "HDFCBANK": "Banks", "ICICIBANK": "Banks", "SBIN": "Banks", "KOTAKBANK": "Banks", "AXISBANK": "Banks",
    "INDUSINDBK": "Banks", "BAJFINANCE": "NBFC", "BAJAJFINSV": "NBFC", "SHRIRAMFIN": "NBFC",
    "HDFCLIFE": "Insurance", "SBILIFE": "Insurance", "ITC": "FMCG", "HINDUNILVR": "FMCG", "NESTLEIND": "FMCG",
    "BRITANNIA": "FMCG", "TATACONSUM": "FMCG", "ASIANPAINT": "Paints", "TITAN": "Consumer", "TRENT": "Retail",
    "MARUTI": "Auto", "TATAMOTORS": "Auto", "M&M": "Auto", "BAJAJ-AUTO": "Auto", "EICHERMOT": "Auto",
    "HEROMOTOCO": "Auto", "SUNPHARMA": "Pharma", "DRREDDY": "Pharma", "CIPLA": "Pharma", "DIVISLAB": "Pharma",
    "APOLLOHOSP": "Healthcare", "LT": "Infrastructure", "ADANIPORTS": "Infrastructure", "ADANIENT": "Conglomerate",
    "ULTRACEMCO": "Cement", "GRASIM": "Cement", "TATASTEEL": "Metals", "JSWSTEEL": "Metals", "HINDALCO": "Metals",
    "NTPC": "Power", "POWERGRID": "Power", "BHARTIARTL": "Telecom", "DLF": "Realty", "GODREJPROP": "Realty",
    "ETERNAL": "Consumer Tech", "ZOMATO": "Consumer Tech", "INDIGO": "Aviation",
}
RATE_SENSITIVE = {"NBFC", "Realty", "Auto", "Infrastructure", "Cement", "Consumer Tech"}
CRUDE_SENSITIVE = {"Paints", "Aviation", "Auto"}

def sector_of(ticker: str) -> str:
    return SECTORS.get(ticker.split(".")[0].upper(), "Other")
