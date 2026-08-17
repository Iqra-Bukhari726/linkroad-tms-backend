from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional, List
import psycopg2
from psycopg2.extras import RealDictCursor
import os
from dotenv import load_dotenv

load_dotenv()

app = FastAPI(title="Linkroad TMS API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

def get_db():
    return psycopg2.connect(os.getenv("DATABASE_URL"), cursor_factory=RealDictCursor)

class LoadCreate(BaseModel):
    do_number: str
    assigned_to: str
    customer_name: str
    customer_via: str
    container_number: str
    container_size: str
    ocean_bol: str
    seal_number: Optional[str] = "N/A"
    cargo_weight: str
    pickup_terminal: str
    delivery_consignee: str
    eta_date: str
    lfd_date: str
    rate_specs: str
    comments: Optional[str] = ""
    total_rate: float

@app.get("/")
def read_root():
    return {"status": "Linkroad TMS Backend is running successfully!"}

@app.get("/api/loads")
def get_loads():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM loads ORDER BY id DESC")
    records = cur.fetchall()
    cur.close()
    conn.close()
    return records

@app.post("/api/loads", status_code=201)
def add_load(load: LoadCreate):
    conn = get_db()
    cur = conn.cursor()
    query = """
        INSERT INTO loads (
            do_number, assigned_to, customer_name, customer_via,
            container_number, container_size, ocean_bol, seal_number,
            cargo_weight, pickup_terminal, delivery_consignee,
            eta_date, lfd_date, rate_specs, comments, total_rate
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING *;
    """
    cur.execute(query, (
        load.do_number, load.assigned_to, load.customer_name, load.customer_via,
        load.container_number, load.container_size, load.ocean_bol, load.seal_number,
        load.cargo_weight, load.pickup_terminal, load.delivery_consignee,
        load.eta_date, load.lfd_date, load.rate_specs, load.comments, load.total_rate
    ))
    new_record = cur.fetchone()
    conn.commit()
    cur.close()
    conn.close()
    return new_record
