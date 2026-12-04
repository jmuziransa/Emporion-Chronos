from backend.services.config import load_config
from backend.storage.metadata import load_symbol_map
from backend.services.database import get_connection

def get_config():
    return load_config()

def get_symbol_map():
    return load_symbol_map()

def get_db():
    conn = get_connection()
    try:
        yield conn
    finally:
        conn.close()
