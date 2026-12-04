from fastapi import FastAPI, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
import json
import os
import sys
sys.path.append("..")

from logger import BotLogger
from monitor import Monitor
import uvicorn

app = FastAPI(title="MT5 Trading Bot Dashboard")
templates = Jinja2Templates(directory="templates")

# Global instances (shared with main bot if running)
bot_logger = BotLogger()
monitor = None  # Will be initialized on demand

@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    """Main dashboard"""
    global monitor
    if not monitor:
        try:
            from main import load_config
            config = load_config()
            monitor = Monitor(config)
            monitor.connect()
        except:
            pass
    
    # Get recent logs
    logs = bot_logger.get_recent_logs(50)
    
    return templates.TemplateResponse("index.html", {
        "request": request, 
        "title": "MT5 Trading Bot",
        "logs": logs,
        "status": "Running" if monitor and monitor.connected else "Disconnected"
    })

@app.get("/config", response_class=HTMLResponse)
async def config_page(request: Request):
    with open("../config.json", "r") as f:
        config = json.load(f)
    return templates.TemplateResponse("config.html", {"request": request, "config": config})

@app.post("/config/save")
async def save_config(request: Request, config_data: str = Form(...)):
    try:
        new_config = json.loads(config_data)
        with open("../config.json", "w") as f:
            json.dump(new_config, f, indent=2)
        return RedirectResponse("/config", status_code=303)
    except:
        return {"error": "Invalid config"}

@app.get("/strategies", response_class=HTMLResponse)
async def strategies_page(request: Request):
    strategies_dir = "../strategies"
    files = [f for f in os.listdir(strategies_dir) if f.endswith(".py")]
    with open("../config.json", "r") as f:
        config = json.load(f)
    return templates.TemplateResponse("strategies.html", {
        "request": request, 
        "strategy_files": files,
        "config_strategies": config.get("strategies", [])
    })

@app.get("/trades", response_class=HTMLResponse)
async def trades_page(request: Request):
    trades = bot_logger.get_trade_history()
    return templates.TemplateResponse("trades.html", {"request": request, "trades": trades})

@app.get("/api/market-data/{symbol}")
async def get_market_data(symbol: str):
    global monitor
    if monitor:
        data = monitor.get_market_data(symbol)
        return data
    return {"error": "Monitor not initialized"}

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
