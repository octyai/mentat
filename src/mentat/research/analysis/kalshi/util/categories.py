"""Category grouping utilities for Kalshi market analysis.

Ported from PMA src/analysis/kalshi/util/categories.py (MIT license).
Maps event_ticker prefixes to hierarchical (group, category, subcategory).
"""

from __future__ import annotations

# (prefix, group, category, subcategory)
SUBCATEGORY_PATTERNS: list[tuple[str, str, str, str]] = [
    # Sports
    ("NFLGAME", "Sports", "NFL", "Games"),
    ("NFLSPREAD", "Sports", "NFL", "Spreads"),
    ("NFLTOTAL", "Sports", "NFL", "Totals"),
    ("NFL", "Sports", "NFL", "Other NFL"),
    ("SB", "Sports", "NFL", "Super Bowl"),
    ("NBAGAME", "Sports", "NBA", "Games"),
    ("NBASERIES", "Sports", "NBA", "Series"),
    ("NBA", "Sports", "NBA", "Other NBA"),
    ("MLBGAME", "Sports", "MLB", "Games"),
    ("MLBSERIES", "Sports", "MLB", "Series"),
    ("MLB", "Sports", "MLB", "Other MLB"),
    ("NCAAFGAME", "Sports", "NCAA Football", "Games"),
    ("NCAAF", "Sports", "NCAA Football", "Other NCAAF"),
    ("NCAAMBGAME", "Sports", "NCAA Basketball", "Games"),
    ("NCAAMB", "Sports", "NCAA Basketball", "Other NCAAMB"),
    ("NHLGAME", "Sports", "NHL", "Games"),
    ("NHL", "Sports", "NHL", "Other NHL"),
    ("UFCFIGHT", "Sports", "UFC/Boxing", "UFC Fights"),
    ("UFC", "Sports", "UFC/Boxing", "Other UFC"),
    ("F1RACE", "Sports", "Racing", "F1 Races"),
    ("F1", "Sports", "Racing", "Other F1"),
    ("EPLGAME", "Sports", "Soccer", "EPL Games"),
    ("EPL", "Sports", "Soccer", "Other EPL"),
    ("UCLGAME", "Sports", "Soccer", "UCL Games"),
    ("UCL", "Sports", "Soccer", "Other UCL"),
    ("ATPMATCH", "Sports", "Tennis", "ATP Matches"),
    ("WTAMATCH", "Sports", "Tennis", "WTA Matches"),
    ("PGATOUR", "Sports", "Golf", "PGA Tour"),
    ("PGA", "Sports", "Golf", "Other PGA"),
    # Politics
    ("PRES", "Politics", "Presidential", "General"),
    ("POPVOTE", "Politics", "Popular Vote", "Winner"),
    ("EC", "Politics", "Electoral College", "Other"),
    ("SENATE", "Politics", "Senate", "Other"),
    ("HOUSE", "Politics", "House", "Other"),
    ("GOV", "Politics", "Governor", "Other"),
    ("TRUMP", "Politics", "Trump Admin", "Other"),
    ("CABINET", "Politics", "Cabinet", "Other"),
    ("ELECTION", "Politics", "Other Elections", "Other"),
    ("VOTE", "Politics", "Other Elections", "Other"),
    ("CANADAPM", "Politics", "Canada", "PM"),
    # Crypto
    ("BTC", "Crypto", "Bitcoin", "Price"),
    ("ETH", "Crypto", "Ethereum", "Price"),
    ("DOGE", "Crypto", "Other Crypto", "Doge"),
    ("SOL", "Crypto", "Other Crypto", "Solana"),
    # Finance
    ("FEDDECISION", "Finance", "Fed", "Decisions"),
    ("FED", "Finance", "Fed", "Other"),
    ("RATECUT", "Finance", "Fed", "Rate Cut"),
    ("INX", "Finance", "S&P 500", "Other"),
    ("NASDAQ", "Finance", "NASDAQ", "General"),
    ("TNOTE", "Finance", "Bonds", "T-Note"),
    ("CPI", "Finance", "Economic Indicators", "CPI"),
    ("GDP", "Finance", "Economic Indicators", "GDP"),
    ("PAYROLLS", "Finance", "Economic Indicators", "Payrolls"),
    ("TARIFF", "Finance", "Tariffs", "General"),
    # Weather
    ("HIGH", "Weather", "High Temp", "Other"),
    ("RAIN", "Weather", "Precipitation", "Other Rain"),
    ("SNOW", "Weather", "Precipitation", "Other Snow"),
    ("TORNADO", "Weather", "Severe Weather", "Tornado"),
    # Entertainment
    ("SPOTIFY", "Entertainment", "Spotify", "Other"),
    ("RT", "Entertainment", "Movies", "Rotten Tomatoes"),
    ("OSCAR", "Entertainment", "Awards", "Other Oscar"),
    ("NETFLIX", "Entertainment", "Netflix", "Other"),
    # Science/Tech
    ("LLM", "Science/Tech", "AI", "LLM"),
    ("AI", "Science/Tech", "AI", "Other AI"),
    ("SPACEX", "Science/Tech", "Space", "SpaceX"),
]

GROUP_COLORS: dict[str, str] = {
    "Sports": "#1f77b4",
    "Politics": "#d62728",
    "Crypto": "#ff7f0e",
    "Finance": "#2ca02c",
    "Science/Tech": "#9467bd",
    "Weather": "#17becf",
    "Entertainment": "#e377c2",
    "Media": "#bcbd22",
    "World Events": "#8c564b",
    "Esports": "#7f7f7f",
    "Other": "#aaaaaa",
}


def get_hierarchy(category: str) -> tuple[str, str, str]:
    """Map a category to its (group, category, subcategory) tuple."""
    cat_upper = category.upper()
    for pattern, group, cat, subcat in SUBCATEGORY_PATTERNS:
        if pattern in cat_upper:
            return (group, cat, subcat)
    return ("Other", "Other", category)


def get_group(category: str) -> str:
    """Map a category to its high-level group."""
    group, _, _ = get_hierarchy(category)
    return group


# SQL expression to extract category from event_ticker
CATEGORY_SQL = """
CASE
    WHEN event_ticker IS NULL OR event_ticker = '' THEN 'independent'
    WHEN regexp_extract(event_ticker, '^([A-Z0-9]+)', 1) = '' THEN 'independent'
    ELSE regexp_extract(event_ticker, '^([A-Z0-9]+)', 1)
END
"""
