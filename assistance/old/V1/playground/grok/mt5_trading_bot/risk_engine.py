import pandas as pd
from datetime import datetime
import numpy as np

class RiskEngine:
    """
    Gymson Logic Layer - Advanced Risk & Position Management
    
    Responsibilities:
    - Multi-timeframe context analysis
    - Volatility & regime detection
    - Dynamic SL/TP adjustment based on market structure
    - Trade rejection based on risk rules
    - Per-strategy override support
    """
    
    def __init__(self, config):
        self.config = config
        self.daily_pnl = 0.0
        self.last_reset = datetime.now().date()
        self.position_history = {}  # For drawdown tracking
    
    def evaluate(self, signal, market_data, strategy_config=None):
        """Main risk evaluation with intelligent adjustments - flexible for reversals"""
        if not signal or signal.get('signal') not in ['BUY', 'SELL']:
            return {"approved": False, "final_sl": None, "final_tp": None, "confidence": 0.0, "reason": "invalid_signal"}
        
        symbol = market_data.get('symbol')
        current_price = market_data.get('current_price')
        if not current_price:
            return {"approved": False, "final_sl": None, "final_tp": None, "confidence": 0.0, "reason": "no_price"}
        
        # Get strategy-specific settings
        strat_cfg = strategy_config or {}
        
        # 1. Global Drawdown Protection (Kill Switch)
        if not self._check_drawdown():
            return {"approved": False, "final_sl": None, "final_tp": None, "confidence": 0.1, "reason": "daily_drawdown_exceeded"}
        
        # 2. Higher Timeframe Context - Made OPTIONAL per strategy
        higher_tf = self._analyze_higher_tf(market_data)
        require_alignment = strat_cfg.get('require_htf_alignment', True)  # Default True, set False for reversal strategies
        
        # 3. Volatility Assessment
        volatility_score = self._assess_volatility(market_data)
        if volatility_score > 0.85:  # Slightly relaxed
            return {"approved": False, "final_sl": None, "final_tp": None, "confidence": 0.2, "reason": "extreme_volatility"}
        
        # 4. Dynamic SL/TP Adjustment
        final_sl, final_tp = self._adjust_sl_tp(
            signal, current_price, higher_tf, volatility_score, strat_cfg, market_data, require_alignment
        )
        
        # 5. Risk/Reward Validation
        if not self._validate_risk_reward(final_sl, final_tp, current_price, signal['signal']):
            return {"approved": False, "final_sl": None, "final_tp": None, "confidence": 0.4, "reason": "poor_risk_reward"}
        
        confidence = self._calculate_confidence(signal, higher_tf, volatility_score, require_alignment)
        
        return {
            "approved": True,
            "final_sl": final_sl,
            "final_tp": final_tp,
            "confidence": confidence,
            "reason": "approved",
            "higher_tf": higher_tf,
            "volatility": volatility_score
        }
    
    def _check_drawdown(self):
        """Daily drawdown protection"""
        if datetime.now().date() != self.last_reset:
            self.daily_pnl = 0.0
            self.last_reset = datetime.now().date()
        return self.daily_pnl > -self.config.get('max_daily_drawdown', 0.05) * 100000  # Account balance approximation
    
    def _analyze_higher_tf(self, market_data):
        """Analyze H1 or higher for trend alignment"""
        ohlc_h1 = market_data.get('ohlc', {}).get('H1')
        if ohlc_h1 is None or len(ohlc_h1) < 20:
            return {"trend": "neutral", "strength": 0.5}
        
        # Simple trend detection
        close = ohlc_h1['close']
        ma_fast = close.rolling(10).mean()
        ma_slow = close.rolling(50).mean()
        
        if ma_fast.iloc[-1] > ma_slow.iloc[-1]:
            return {"trend": "bullish", "strength": 0.7}
        elif ma_fast.iloc[-1] < ma_slow.iloc[-1]:
            return {"trend": "bearish", "strength": 0.7}
        return {"trend": "neutral", "strength": 0.5}
    
    def _assess_volatility(self, market_data):
        """Calculate normalized volatility"""
        ohlc = market_data.get('ohlc', {}).get('M5')
        if ohlc is None or len(ohlc) < 30:
            return 0.5
        atr = self._calculate_atr(ohlc)
        current_price = market_data['current_price']
        return min(atr / current_price * 100, 1.0)  # Normalized 0-1
    
    def _adjust_sl_tp(self, signal, price, higher_tf, vol_score, strat_cfg, market_data, require_alignment=True):
        """Intelligent SL/TP adjustment - flexible for reversal strategies"""
        direction = 1 if signal['signal'] == 'BUY' else -1
        proposed_sl = signal.get('sl')
        proposed_tp = signal.get('tp')
        
        # Default based on strategy prefs or ATR
        ohlc_m5 = market_data.get('ohlc', {}).get('M5', pd.DataFrame())
        atr = self._calculate_atr(ohlc_m5)
        sl_distance = strat_cfg.get('preferred_sl_pips', 30) * 0.0001
        tp_distance = strat_cfg.get('preferred_tp_pips', 60) * 0.0001
        
        final_sl = proposed_sl or (price - direction * sl_distance * (1 + vol_score * 0.5))
        final_tp = proposed_tp or (price + direction * tp_distance * (1 - vol_score * 0.4))
        
        # Higher TF alignment boost - ONLY if strategy requires it
        if require_alignment:
            if higher_tf['trend'] == 'bullish' and signal['signal'] == 'BUY':
                final_tp *= 1.18  # Extend TP for trend confirmation
            elif higher_tf['trend'] == 'bearish' and signal['signal'] == 'SELL':
                final_tp *= 1.18
        
        # Tighten SL in high vol
        if vol_score > 0.65:
            final_sl = price - direction * (sl_distance * 0.75)
        
        # Smart extension for strong momentum
        if vol_score > 0.4 and not require_alignment:  # Allow more room for reversals
            final_tp *= 1.12
        
        return round(final_sl, 5), round(final_tp, 5)
    
    def _validate_risk_reward(self, sl, tp, price, direction):
        """Ensure minimum 1:1.5 RR"""
        if direction == 'BUY':
            risk = price - sl
            reward = tp - price
        else:
            risk = sl - price
            reward = price - tp
        return reward / risk >= 1.5 if risk > 0 else False
    
    def _calculate_confidence(self, signal, higher_tf, vol, require_alignment=True):
        """Composite confidence score - flexible for reversals"""
        base = signal.get('confidence', 0.65)
        tf_align = 1.0 
        if require_alignment:
            tf_align = 1.0 if (higher_tf['trend'] == 'bullish' and signal['signal']=='BUY') or \
                              (higher_tf['trend'] == 'bearish' and signal['signal']=='SELL') else 0.55
        vol_penalty = max(0.6, 1.0 - vol * 0.45)
        return round(base * tf_align * vol_penalty, 2)
    
    def _calculate_atr(self, df, period=14):
        if len(df) < period + 1:
            return 0.0
        high_low = df['high'] - df['low']
        high_close = abs(df['high'] - df['close'].shift())
        low_close = abs(df['low'] - df['close'].shift())
        tr = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
        atr = tr.rolling(window=period).mean()
        return atr.iloc[-1] if len(atr) > period else 0.001
