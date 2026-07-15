from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import Dict, Any
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
import asyncio
import httpx
import database
import json

# Konfigurasi Retry
MAX_RETRIES = 5
BACKOFF_BASE_SECONDS = 2

async def webhook_worker():
    """Worker latar belakang yang memproses antrean dan melakukan retry."""
    async with httpx.AsyncClient(timeout=5.0) as client:
        while True:
            events = database.get_due_events(limit=50)
            
            if not events:
                await asyncio.sleep(1) # Istirahat jika tidak ada antrean
                continue
            
            for event in events:
                event_id = event['id']
                target_url = event['target_url']
                payload = json.loads(event['payload'])
                retry_count = event['retry_count']
                
                try:
                    # Mencoba mengirim HTTP POST ke URL pelanggan
                    response = await client.post(target_url, json=payload)
                    response.raise_for_status()
                    
                    # Jika sukses (2xx)
                    database.update_event(
                        event_id=event_id, 
                        status='delivered', 
                        retry_count=retry_count, 
                        next_retry_at=None
                    )
                
                except (httpx.RequestError, httpx.HTTPStatusError):
                    # Jika gagal (timeout, error 500, dll)
                    new_retry_count = retry_count + 1
                    
                    if new_retry_count > MAX_RETRIES:
                        # Terminal state: menyerah setelah batas maksimum
                        database.update_event(event_id, 'failed', new_retry_count, None)
                    else:
                        # Exponential backoff (2 detik, 4 detik, 8 detik, dst)
                        delay = BACKOFF_BASE_SECONDS ** new_retry_count
                        next_retry = (datetime.utcnow() + timedelta(seconds=delay)).strftime('%Y-%m-%d %H:%M:%S')
                        database.update_event(event_id, 'retrying', new_retry_count, next_retry)
            
            await asyncio.sleep(0.5)

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Mengatur apa yang menyala saat server dijalankan dan dimatikan."""
    database.init_db()
    # Nyalakan worker latar belakang
    worker_task = asyncio.create_task(webhook_worker())
    yield
    # Matikan worker saat server dimatikan
    worker_task.cancel()

app = FastAPI(title="Webhook Delivery Service", lifespan=lifespan)

class EventPayload(BaseModel):
    customer_id: str
    target_url: str
    payload: Dict[str, Any]

@app.post("/events", status_code=202)
async def receive_event(event: EventPayload):
    """Menerima event dan memasukannya ke database (Decoupled)."""
    event_id = database.insert_event(
        customer_id=event.customer_id,
        target_url=event.target_url,
        payload=event.payload
    )
    return {
        "message": "Event diterima dan masuk antrean.",
        "event_id": event_id,
        "status_url": f"/events/{event_id}"
    }

@app.get("/events/{event_id}")
async def check_status(event_id: int):
    """Mengecek status pengiriman."""
    status_data = database.get_event_status(event_id)
    if not status_data:
        raise HTTPException(status_code=404, detail="Event tidak ditemukan")
    return status_data