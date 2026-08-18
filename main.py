import os
from datetime import date, datetime, timedelta, timezone
from typing import Optional
from fastapi import FastAPI, HTTPException, Security, status, Depends, Request, Response
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from fastapi.security.api_key import APIKeyHeader
from fastapi.middleware.cors import CORSMiddleware
import jwt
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

# --- SECURITY CONFIGURATION ---
API_KEY = os.getenv("API_SECRET_KEY", "linkroad-secure-key-2026")
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)

JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "linkroad-super-secret-jwt-key-2026-secure")
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "1440"))

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)

def verify_api_key(api_key: str = Security(api_key_header)):
    if api_key != API_KEY:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API Key"
        )
    return api_key

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (expires_delta or timedelta(minutes=15))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)

def get_current_user(
    token: Optional[str] = Depends(oauth2_scheme),
    api_key: Optional[str] = Security(api_key_header)
):
    if api_key and api_key == API_KEY:
        return "api_user"

    if token:
        try:
            payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
            username: str = payload.get("sub")
            if username:
                return username
        except jwt.PyJWTError:
            pass

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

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
            customer_via VARCHAR(255) DEFAULT '',
            container_number VARCHAR(100),
            container_size VARCHAR(50) DEFAULT '40HC',
            assigned_to VARCHAR(100) DEFAULT 'Aleem',
            cargo_type VARCHAR(50) DEFAULT 'IMPORT',
            pickup_terminal VARCHAR(255),
            delivery_consignee VARCHAR(255),
            status VARCHAR(100) DEFAULT 'Find Carrier',
            total_rate NUMERIC DEFAULT 0.0
        );
        ALTER TABLE loads ADD COLUMN IF NOT EXISTS customer_via VARCHAR(255) DEFAULT '';
        ALTER TABLE loads ALTER COLUMN customer_via DROP NOT NULL;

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
    customer_via: Optional[str] = ""
    container_number: Optional[str] = ""
    container_size: str = "40HC"
    assigned_to: str = "Aleem"
    cargo_type: str = "IMPORT"
    pickup_terminal: Optional[str] = ""
    delivery_consignee: Optional[str] = ""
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

# --- ROOT & AUTH ROUTES ---

@app.get("/")
def read_root():
    return {"status": "Linkroad TMS Backend is running successfully!"}

@app.post("/api/auth/login")
def login(form_data: OAuth2PasswordRequestForm = Depends()):
    if form_data.username != "adminx" or form_data.password != "admin123":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Incorrect username or password"
        )
    
    access_token = create_access_token(
        data={"sub": form_data.username},
        expires_delta=timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    return {"access_token": access_token, "token_type": "bearer"}

# --- LOAD ROUTES ---

@app.get("/api/loads", dependencies=[Depends(get_current_user)])
def get_loads():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM loads ORDER BY id DESC;")
    loads = cursor.fetchall()
    cursor.close()
    conn.close()
    return loads

@app.post("/api/loads", dependencies=[Depends(get_current_user)])
def create_load(load: LoadCreate):
    conn = get_db()
    cursor = conn.cursor()
    query = """
        INSERT INTO loads (do_number, customer_name, customer_via, container_number, container_size, assigned_to, cargo_type, pickup_terminal, delivery_consignee, status, total_rate)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING *;
    """
    cursor.execute(query, (
        load.do_number,
        load.customer_name,
        load.customer_via or "",
        load.container_number or "",
        load.container_size,
        load.assigned_to,
        load.cargo_type,
        load.pickup_terminal or "",
        load.delivery_consignee or "",
        load.status,
        load.total_rate
    ))
    new_load = cursor.fetchone()
    conn.commit()
    cursor.close()
    conn.close()
    return new_load

# --- CUSTOMER ROUTES ---

@app.get("/api/customers", dependencies=[Depends(get_current_user)])
def get_customers():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM customers ORDER BY id DESC;")
    customers = cursor.fetchall()
    cursor.close()
    conn.close()
    return customers

@app.post("/api/customers", dependencies=[Depends(get_current_user)])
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

@app.delete("/api/customers/{customer_id}", dependencies=[Depends(get_current_user)])
def delete_customer(customer_id: int):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM customers WHERE id = %s;", (customer_id,))
    conn.commit()
    cursor.close()
    conn.close()
    return {"message": "Customer deleted successfully"}

# --- CARRIER ROUTES ---

@app.get("/api/carriers", dependencies=[Depends(get_current_user)])
def get_carriers():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM carriers ORDER BY id DESC;")
    carriers = cursor.fetchall()
    cursor.close()
    conn.close()
    return carriers

@app.post("/api/carriers", dependencies=[Depends(get_current_user)])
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

@app.delete("/api/carriers/{carrier_id}", dependencies=[Depends(get_current_user)])
def delete_carrier(carrier_id: int):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM carriers WHERE id = %s;", (carrier_id,))
    conn.commit()
    cursor.close()
    conn.close()
    return {"message": "Carrier deleted successfully"}