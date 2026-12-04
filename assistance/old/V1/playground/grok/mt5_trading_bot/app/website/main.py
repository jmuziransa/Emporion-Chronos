from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
import json
import uvicorn
from datetime import datetime

app = FastAPI(title="MT5 Trading Bot Dashboard")
templates = Jinja2Templates(directory="templates")

app.mount("/static", StaticFiles(directory="static"), name="static")

@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse("index.html", {"request": request, "title": "MT5 Bot Dashboard"})

@app.get("/config", response_class=HTMLResponse)
async def config_page(request: Request):
    with open("../config.json") as f:
        config = json.load(f)
    return templates.TemplateResponse("config.html", {"request": request, "config": config})

# Add more endpoints as needed
if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)