import MetaTrader5 as mt5
from datetime import datetime
from typing import List, Optional
from .base import Broker, AccountInfo, Position, Order, OrderResult, Tick, Rate

class MT5Broker(Broker):
    def __init__(self, path: str = None, login: int = 0, password: str = "", server: str = "", timeout: int = 30000):
        self.path = path
        self.login = login
        self.password = password
        self.server = server
        self.timeout = timeout
        self._connected = False

    def connect(self) -> bool:
        if self.path:
            mt5.initialize(path=self.path, timeout=self.timeout)
        else:
            mt5.initialize(timeout=self.timeout)
        if self.login:
            authorized = mt5.login(self.login, password=self.password, server=self.server)
            if not authorized:
                print(f"MT5 login failed for {self.login}")
                return False
        self._connected = True
        return True

    def disconnect(self):
        mt5.shutdown()
        self._connected = False

    def is_connected(self) -> bool:
        return self._connected and mt5.terminal_info() is not None

    def get_account_info(self) -> AccountInfo:
        info = mt5.account_info()
        if not info:
            raise ConnectionError("Not connected to MT5")
        return AccountInfo(
            login=info.login, balance=info.balance, equity=info.equity,
            margin=info.margin, margin_free=info.margin_free, leverage=info.leverage,
            currency=info.currency, server=info.server, name=info.name,
        )

    def get_positions(self) -> List[Position]:
        positions = mt5.positions_get()
        if not positions:
            return []
        result = []
        for p in positions:
            result.append(Position(
                ticket=p.ticket, symbol=p.symbol,
                type="buy" if p.type == 0 else "sell",
                volume=p.volume, open_price=p.price_open,
                current_price=p.price_current, stop_loss=p.sl,
                take_profit=p.tp, profit=p.profit,
                open_time=datetime.fromtimestamp(p.time),
                comment=p.comment,
            ))
        return result

    def send_order(self, order: Order) -> OrderResult:
        order_type_map = {
            "buy": mt5.ORDER_TYPE_BUY, "sell": mt5.ORDER_TYPE_SELL,
            "buy_limit": mt5.ORDER_TYPE_BUY_LIMIT, "sell_limit": mt5.ORDER_TYPE_SELL_LIMIT,
            "buy_stop": mt5.ORDER_TYPE_BUY_STOP, "sell_stop": mt5.ORDER_TYPE_SELL_STOP,
        }
        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": order.symbol,
            "volume": order.volume,
            "type": order_type_map.get(order.type, mt5.ORDER_TYPE_BUY),
            "price": order.price,
            "sl": order.stop_loss,
            "tp": order.take_profit,
            "deviation": 10,
            "magic": order.magic,
            "comment": order.comment,
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": mt5.ORDER_FILLING_IOC,
        }
        result = mt5.order_send(request)
        return OrderResult(
            ticket=result.order if result else 0,
            retcode=result.retcode if result else -1,
            comment=result.comment if result else "",
            volume=order.volume,
            price=order.price,
        )

    def get_ticks(self, symbol: str, count: int = 1000) -> List[Tick]:
        ticks = mt5.copy_ticks_from(symbol, datetime.now(), count)
        if ticks is None:
            return []
        result = []
        for t in ticks:
            result.append(Tick(
                symbol=symbol, time=datetime.fromtimestamp(t[0]),
                bid=t[1], ask=t[2], last=t[3], volume=t[4],
            ))
        return result

    def get_rates(self, symbol: str, timeframe: str, count: int = 100) -> List[Rate]:
        tf_map = {"1m": mt5.TIMEFRAME_M1, "5m": mt5.TIMEFRAME_M5, "15m": mt5.TIMEFRAME_M15,
                  "30m": mt5.TIMEFRAME_M30, "1h": mt5.TIMEFRAME_H1, "4h": mt5.TIMEFRAME_H4,
                  "1d": mt5.TIMEFRAME_D1, "1w": mt5.TIMEFRAME_W1}
        tf = tf_map.get(timeframe, mt5.TIMEFRAME_M1)
        rates = mt5.copy_rates_from_pos(symbol, tf, 0, count)
        if rates is None:
            return []
        result = []
        for r in rates:
            result.append(Rate(
                symbol=symbol, timeframe=timeframe,
                time=datetime.fromtimestamp(r[0]),
                open=r[1], high=r[2], low=r[3], close=r[4],
                tick_volume=r[5], spread=r[6], real_volume=r[7],
            ))
        return result

    def modify_position(self, ticket: int, stop_loss: float = 0, take_profit: float = 0) -> bool:
        request = {
            "action": mt5.TRADE_ACTION_SLTP,
            "position": ticket,
            "sl": stop_loss,
            "tp": take_profit,
        }
        result = mt5.order_send(request)
        return result.retcode == mt5.TRADE_RETCODE_DONE if result else False

    def close_position(self, ticket: int) -> bool:
        pos = mt5.positions_get(ticket=ticket)
        if not pos:
            return False
        pos = pos[0]
        order_type = mt5.ORDER_TYPE_SELL if pos.type == 0 else mt5.ORDER_TYPE_BUY
        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": pos.symbol,
            "volume": pos.volume,
            "type": order_type,
            "position": ticket,
            "price": mt5.symbol_info_tick(pos.symbol).ask if order_type == mt5.ORDER_TYPE_SELL else mt5.symbol_info_tick(pos.symbol).bid,
            "deviation": 10,
            "magic": pos.magic,
            "comment": "close by system",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": mt5.ORDER_FILLING_IOC,
        }
        result = mt5.order_send(request)
        return result.retcode == mt5.TRADE_RETCODE_DONE if result else False
