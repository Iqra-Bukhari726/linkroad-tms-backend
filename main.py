import os
from datetime import date
from typing import Optional
from fastapi import FastAPI, HTTPException, Security, status, Depends, Request, Response
from fastapi.security.api_key import APIKeyHeader
from fastapi.middleware.cors import CORSMiddleware
import psycopg2
from psycopg2.extras import RealDictCursor
from pydantic import BaseModel

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
)

API_KEY = os.getenv("API_SECRET_KEY", "linkroad-secure-key-2026")
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)

def verify_api_key(api_key: str = Security(api_key_header)):
    if api_key != API_KEY:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API Key"
        )
    return api_key

def get_db():
    return psycopg2.connect(os.getenv("DATABASE_URL"), cursor_factory=RealDictCursor)

# --- DATABASE MIGRATION ON STARTUP ---

@app.on_event("startup")
def migrate_db():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS loads (
            id SERIAL PRIMARY KEY,
            do_number VARCHAR(100) NOT NULL,
            customer_name VARCHAR(255) NOT NULL,
            container_number VARCHAR(100),
            container_size VARCHAR(50) DEFAULT '40HC',
            assigned_to VARCHAR(100) DEFAULT 'Aleem',
            cargo_type VARCHAR(50) DEFAULT 'IMPORT',
            pickup_terminal VARCHAR(255),
            delivery_consignee VARCHAR(255),
            status VARCHAR(100) DEFAULT 'Find Carrier',
            total_rate NUMERIC DEFAULT 0.0
        );

        CREATE TABLE IF NOT EXISTS customers (
            id SERIAL PRIMARY KEY,
            name VARCHAR(255) NOT NULL,
            contact_name VARCHAR(255),
            phone VARCHAR(50),
            email VARCHAR(100),
            credit_limit NUMERIC DEFAULT 0.0,
            payment_terms VARCHAR(50) DEFAULT 'Net 30',
            address TEXT
        );
        ALTER TABLE customers ADD COLUMN IF NOT EXISTS contact_name VARCHAR(255);
        ALTER TABLE customers ADD COLUMN IF NOT EXISTS phone VARCHAR(50);
        ALTER TABLE customers ADD COLUMN IF NOT EXISTS email VARCHAR(100);
        ALTER TABLE customers ADD COLUMN IF NOT EXISTS credit_limit NUMERIC DEFAULT 0.0;
        ALTER TABLE customers ADD COLUMN IF NOT EXISTS payment_terms VARCHAR(50) DEFAULT 'Net 30';
        ALTER TABLE customers ADD COLUMN IF NOT EXISTS address TEXT;

        CREATE TABLE IF NOT EXISTS carriers (
            id SERIAL PRIMARY KEY,
            name VARCHAR(255) NOT NULL,
            mc_number VARCHAR(50) NOT NULL,
            dot_number VARCHAR(50),
            contact_name VARCHAR(255),
            phone VARCHAR(50),
            email VARCHAR(100),
            insurance_expiry DATE,
            status VARCHAR(50) DEFAULT 'Active'
        );
        ALTER TABLE carriers ADD COLUMN IF NOT EXISTS dot_number VARCHAR(50);
        ALTER TABLE carriers ADD COLUMN IF NOT EXISTS contact_name VARCHAR(255);
        ALTER TABLE carriers ADD COLUMN IF NOT EXISTS phone VARCHAR(50);
        ALTER TABLE carriers ADD COLUMN IF NOT EXISTS email VARCHAR(100);
        ALTER TABLE carriers ADD COLUMN IF NOT EXISTS insurance_expiry DATE;
        ALTER TABLE carriers ADD COLUMN IF NOT EXISTS status VARCHAR(50) DEFAULT 'Active';
    """)
    conn.commit()
    cursor.close()
    conn.close()

# --- GLOBAL OPTIONS PREFLIGHT HANDLER ---

@app.options("/{rest_of_path:path}")
async def preflight_handler(request: Request, rest_of_path: str):
    response = Response()
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Methods"] = "POST, GET, DELETE, OPTIONS, PUT"
    response.headers["Access-Control-Allow-Headers"] = "*"
    return response

# --- PYDANTIC MODELS ---

class LoadCreate(BaseModel):
    do_number: str
    customer_name: str
    container_number: str
    container_size: str = "40HC"
    assigned_to: str = "Aleem"
    cargo_type: str = "IMPORT"
    pickup_terminal: str = ""
    delivery_consignee: str = ""
    status: str = "Find Carrier"
    total_rate: float = 0.0

class CustomerCreate(BaseModel):
    name: str
    contact_name: Optional[str] = ""
    phone: Optional[str] = ""
    email: Optional[str] = ""
    credit_limit: float = 0.0
    payment_terms: str = "Net 30"
    address: Optional[str] = ""

class CarrierCreate(BaseModel):
    name: str
    mc_number: str
    dot_number: Optional[str] = ""
    contact_name: Optional[str] = ""
    phone: Optional[str] = ""
    email: Optional[str] = ""
    insurance_expiry: date
    status: str = "Active"

# --- ROOT ---

@app.get("/")
def read_root():
    return {"status": "Linkroad TMS Backend is running successfully!"}

# --- LOAD ROUTES ---

@app.get("/api/loads", dependencies=[Depends(verify_api_key)])
def get_loads():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM loads ORDER BY id DESC;")
    loads = cursor.fetchall()
    cursor.close()
    conn.close()
    return loads

@app.post("/api/loads", dependencies=[Depends(verify_api_key)])
def create_load(load: LoadCreate):
    conn = get_db()
    cursor = conn.cursor()
    query = """
        INSERT INTO loads (do_number, customer_name, container_number, container_size, assigned_to, cargo_type, pickup_terminal, delivery_consignee, status, total_rate)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING *;
    """
    cursor.execute(query, (
        load.do_number, load.customer_name, load.container_number, load.container_size,
        load.assigned_to, load.cargo_type, load.pickup_terminal, load.delivery_consignee,
        load.status, load.total_rate
    ))
    new_load = cursor.fetchone()
    conn.commit()
    cursor.close()
    conn.close()
    return new_load

# --- CUSTOMER ROUTES ---

@app.get("/api/customers", dependencies=[Depends(verify_api_key)])
def get_customers():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM customers ORDER BY id DESC;")
    customers = cursor.fetchall()
    cursor.close()
    conn.close()
    return customers

@app.post("/api/customers", dependencies=[Depends(verify_api_key)])
def create_customer(c: CustomerCreate):
    conn = get_db()
    cursor = conn.cursor()
    query = """
        INSERT INTO customers (name, contact_name, phone, email, credit_limit, payment_terms, address)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        RETURNING *;
    """
    cursor.execute(query, (c.name, c.contact_name, c.phone, c.email, c.credit_limit, c.payment_terms, c.address))
    new_customer = cursor.fetchone()
    conn.commit()
    cursor.close()
    conn.close()
    return new_customer

@app.delete("/api/customers/{customer_id}", dependencies=[Depends(verify_api_key)])
def delete_customer(customer_id: int):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM customers WHERE id = %s;", (customer_id,))
    conn.commit()
    cursor.close()
    conn.close()
    return {"message": "Customer deleted successfully"}

# --- CARRIER ROUTES ---

@app.get("/api/carriers", dependencies=[Depends(verify_api_key)])
def get_carriers():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM carriers ORDER BY id DESC;")
    carriers = cursor.fetchall()
    cursor.close()
    conn.close()
    return carriers

@app.post("/api/carriers", dependencies=[Depends(verify_api_key)])
def create_carrier(c: CarrierCreate):
    conn = get_db()
    cursor = conn.cursor()
    query = """
        INSERT INTO carriers (name, mc_number, dot_number, contact_name, phone, email, insurance_expiry, status)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING *;
    """
    cursor.execute(query, (c.name, c.mc_number, c.dot_number, c.contact_name, c.phone, c.email, c.insurance_expiry, c.status))
    new_carrier = cursor.fetchone()
    conn.commit()
    cursor.close()
    conn.close()
    return new_carrier

@app.delete("/api/carriers/{carrier_id}", dependencies=[Depends(verify_api_key)])
def delete_carrier(carrier_id: int):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM carriers WHERE id = %s;", (carrier_id,))
    conn.commit()
    cursor.close()
    conn.close()
    return {"message": "Carrier deleted successfully"}