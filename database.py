import sqlite3
import json
from datetime import datetime

DB_NAME = "webhooks.db"

def init_db():
    """Membuat tabel jika belum ada."""
    with sqlite3.connect(DB_NAME) as conn:
        conn.execute('''
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_id TEXT NOT NULL,
                target_url TEXT NOT NULL,
                payload TEXT NOT NULL,
                status TEXT DEFAULT 'pending',
                retry_count INTEGER DEFAULT 0,
                next_retry_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

def insert_event(customer_id: str, target_url: str, payload: dict) -> int:
    """Menyimpan event baru ke dalam antrean."""
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO events (customer_id, target_url, payload, status)
            VALUES (?, ?, ?, ?)
        ''', (customer_id, target_url, json.dumps(payload), 'pending'))
        return cursor.lastrowid

def get_event_status(event_id: int) -> dict:
    """Mengambil status event berdasarkan ID."""
    with sqlite3.connect(DB_NAME) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute('SELECT id, status, retry_count, next_retry_at FROM events WHERE id = ?', (event_id,))
        row = cursor.fetchone()
        return dict(row) if row else None

def get_due_events(limit: int = 50) -> list:
    """Mengambil antrean event yang siap dikirim (status pending/retrying dan waktunya sudah tiba)."""
    with sqlite3.connect(DB_NAME) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        # Ambil event yang waktunya <= waktu sekarang
        cursor.execute('''
            SELECT * FROM events 
            WHERE status IN ('pending', 'retrying') 
            AND next_retry_at <= CURRENT_TIMESTAMP
            ORDER BY created_at ASC
            LIMIT ?
        ''', (limit,))
        return [dict(row) for row in cursor.fetchall()]

def update_event(event_id: int, status: str, retry_count: int, next_retry_at: str):
    """Memperbarui status pengiriman dan jadwal retry."""
    with sqlite3.connect(DB_NAME) as conn:
        conn.execute('''
            UPDATE events 
            SET status = ?, retry_count = ?, next_retry_at = ?
            WHERE id = ?
        ''', (status, retry_count, next_retry_at, event_id))