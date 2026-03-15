import logging

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

def compute_atr(high: pd.Series, low: pd.Series, close: pd.Series, window: int = 14) -> pd.Series:
    tr1 = high - low
    tr2 = (high - close.shift(1)).abs()
    tr3 = (low - close.shift(1)).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)

    # Wilder's smoothing
    atr = np.zeros_like(tr)
    atr[window] = tr[1:window+1].mean()
    for i in range(window + 1, len(tr)):
        atr[i] = (atr[i-1] * (window - 1) + tr.iloc[i]) / window
    # replace 0s before window with NaN
    atr = pd.Series(atr, index=tr.index)
    atr.iloc[:window] = np.nan
    return atr

def compute_adx(high: pd.Series, low: pd.Series, close: pd.Series, window: int = 14) -> pd.Series:
    up = high - high.shift()
    down = low.shift() - low

    pos_dm = np.where((up > down) & (up > 0), up, 0.0)
    neg_dm = np.where((down > up) & (down > 0), down, 0.0)

    pos_dm = pd.Series(pos_dm, index=high.index)
    neg_dm = pd.Series(neg_dm, index=low.index)

    atr = compute_atr(high, low, close, window)

    def wilder_smooth(s: pd.Series, w: int) -> pd.Series:
        smoothed = np.zeros_like(s)
        smoothed[w] = s[1:w+1].mean()
        for i in range(w + 1, len(s)):
            smoothed[i] = (smoothed[i-1] * (w - 1) + s.iloc[i]) / w
        res = pd.Series(smoothed, index=s.index)
        res.iloc[:w] = np.nan
        return res

    pos_di = 100 * wilder_smooth(pos_dm, window) / atr
    neg_di = 100 * wilder_smooth(neg_dm, window) / atr

    dx = 100 * (pos_di - neg_di).abs() / (pos_di + neg_di)
    adx = wilder_smooth(dx, window)
    return adx

def compute_rsi(close: pd.Series, window: int = 14) -> pd.Series:
    delta = close.diff()
    up, down = delta.copy(), delta.copy()
    up[up < 0] = 0
    down[down > 0] = 0
    down = down.abs()

    # Exponential moving average used for standard RSI
    roll_up = up.ewm(com=window - 1, min_periods=window).mean()
    roll_down = down.ewm(com=window - 1, min_periods=window).mean()

    rs = roll_up / roll_down
    rsi = 100.0 - (100.0 / (1.0 + rs))
    return rsi

def compute_hurst(prices: pd.Series, max_lag: int = 128) -> pd.Series:
    """Approximation of rolling Hurst exponent via R/S analysis on returns."""
    # This is compute-heavy for pandas rolling. For simplicity, we implement a fast vectorized approximation
    # or just use standard deviations over different lags.
    # We will use an optimized sliding variance approach.
    def hurst_calc(p: np.ndarray) -> float:
        lags = range(2, 20)
        tau = [np.sqrt(np.std(np.subtract(p[lag:], p[:-lag]))) for lag in lags]
        # linear fit
        try:
            poly = np.polyfit(np.log(lags), np.log(tau), 1)
            return poly[0] * 2.0
        except Exception:
            return 0.5

    # As rolling on python is slow, we use a simpler rolling hurst approximation if needed.
    # For now, we apply it.
    res = prices.rolling(window=max_lag, min_periods=max_lag).apply(hurst_calc, raw=True)
    return res

def feature_pipeline(df_ohlcv: pd.DataFrame, is_daily: bool = True) -> pd.DataFrame:
    """
    Computes regime features from an OHLCV dataframe.
    Expected columns: open, high, low, close, volume (indexed by time).
    """
    logger.info("indicator pipeline input shape=%s is_daily=%s", df_ohlcv.shape, is_daily)
    df = df_ohlcv.copy()

    periods_in_day = 1 if is_daily else 6 # 6 4-hour periods in a day

    # 24h returns & RV
    df['ret'] = df['close'].pct_change()

    # RV (Realized Volatility). If daily, standard dev of 30 days * sqrt(365)
    rv_window = 30 * periods_in_day
    df['rv_24h'] = df['ret'].rolling(window=rv_window).std() * np.sqrt(365 * periods_in_day) * 100

    # RV Percentile (5y lookback is approx 1825 days)
    pctl_window = 1825 * periods_in_day
    df['rv_pctl'] = df['rv_24h'].rolling(window=pctl_window, min_periods=180*periods_in_day).apply(
        lambda x: pd.Series(x).rank(pct=True).iloc[-1] * 100, raw=False
    )

    # ADX(14)
    adx_window = 14 * periods_in_day
    df['adx_14'] = compute_adx(df['high'], df['low'], df['close'], window=adx_window)

    # RSI(14)
    df['rsi_14'] = compute_rsi(df['close'], window=adx_window)

    # Volume Z-score (30d)
    vol_mean = df['volume'].rolling(window=30 * periods_in_day).mean()
    vol_std = df['volume'].rolling(window=30 * periods_in_day).std()
    df['volume_z'] = (df['volume'] - vol_mean) / vol_std

    # BB Width
    bb_window = 20 * periods_in_day
    bb_mean = df['close'].rolling(window=bb_window).mean()
    bb_std = df['close'].rolling(window=bb_window).std()
    bb_upper = bb_mean + 2 * bb_std
    bb_lower = bb_mean - 2 * bb_std
    df['bb_width'] = (bb_upper - bb_lower) / bb_mean * 100

    # Drawdown 30d
    roll_max = df['high'].rolling(window=30 * periods_in_day).max()
    df['drawdown_30d'] = (df['close'] / roll_max - 1) * 100

    # Hurst Exponent
    df['hurst'] = compute_hurst(df['close'], max_lag=128 * periods_in_day)

    # Trend Slope 1D
    # Percentage point change over the last day (or using linear regression slope)
    def slope_1d(x: np.ndarray) -> float:
        # returns slope per day in percentage
        y = x / x[0] - 1  # normalize
        x_idx = np.arange(len(y))
        b = np.polyfit(x_idx, y, 1)[0]
        return b * len(y) * 100

    df['trend_slope_1d'] = df['close'].rolling(window=30 * periods_in_day).apply(slope_1d, raw=True)

    # Mock some unavailable features commonly used in regimes if they don't exist
    if 'funding' not in df.columns:
        df['funding'] = 0.0
    if 'spread_pct' not in df.columns:
        df['spread_pct'] = 0.005 # dummy stable spread
    if 'funding_flip_rapid' not in df.columns:
        df['funding_flip_rapid'] = False

    # Derived trends for definitions
    df['bb_width_trend'] = np.where(df['bb_width'].diff(periods=3*periods_in_day) > 1, 'expanding', 'stable')
    df['adx_trend'] = np.where(df['adx_14'].diff(periods=3*periods_in_day) > 2, 'rising', 'stable')
    df['rv_pctl_trend'] = np.where(df['rv_pctl'].diff(periods=3*periods_in_day) < -2, 'declining',
                            np.where(df['rv_pctl'].diff(periods=3*periods_in_day) < 2, 'stabilizing', 'rising'))
    df['candle_4h_pct_abs'] = df['ret'].abs() * 100 * (1 if not is_daily else 0.25)

    logger.info("indicator pipeline output shape=%s", df.shape)
    return df
