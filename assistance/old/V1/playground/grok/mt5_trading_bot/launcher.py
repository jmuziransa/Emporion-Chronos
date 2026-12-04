import subprocess
import time
import webbrowser
import threading
import sys
import os
from datetime import datetime

def run_core_bot():
    """Run the main 24/7 trading bot"""
    print("🚀 Starting Core Trading Bot (Monitor → Strategy → Risk → Execution)...")
    try:
        subprocess.run([sys.executable, "main.py"], check=True)
    except KeyboardInterrupt:
        print("Core bot stopped by user.")
    except Exception as e:
        print(f"Core bot error: {e}")

def run_web_dashboard():
    """Start the Web Dashboard"""
    print("🌐 Starting Web Dashboard on http://localhost:8000")
    try:
        subprocess.run([
            sys.executable, "-m", "uvicorn", 
            "website.main:app", 
            "--host", "0.0.0.0", 
            "--port", "8000"
        ], check=True)
    except KeyboardInterrupt:
        print("Dashboard stopped.")
    except Exception as e:
        print(f"Dashboard error: {e}")

def main():
    print("=" * 70)
    print("🎯 MT5 TRADING BOT - UNIVERSAL LAUNCHER")
    print("Local Testing Mode | Everything runs on your machine")
    print("=" * 70)
    print(f"Start Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")

    # Start Core Trading Bot in background
    bot_thread = threading.Thread(target=run_core_bot, daemon=True)
    bot_thread.start()

    # Give the bot a few seconds to initialize MT5 connection
    time.sleep(4)

    # Start Web Dashboard
    dashboard_thread = threading.Thread(target=run_web_dashboard, daemon=True)
    dashboard_thread.start()

    time.sleep(3)

    # Auto open browser
    try:
        webbrowser.open("http://localhost:8000")
        print("✅ Browser opened automatically!")
    except:
        print("⚠️ Could not open browser automatically. Go to: http://localhost:8000")

    print("\n✅ ALL SYSTEMS RUNNING!")
    print("   • Core Trading Bot → Running")
    print("   • Web Dashboard   → http://localhost:8000")
    print("\nPress Ctrl + C to stop everything")

    try:
        while True:
            time.sleep(10)
    except KeyboardInterrupt:
        print("\n\n🛑 Shutting down all components...")
        print("Goodbye! See you later 👋")

if __name__ == "__main__":
    main()