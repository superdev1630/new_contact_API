import os
from fastapi import FastAPI, Request, Form, Depends, HTTPException, Cookie, status, BackgroundTasks
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware
from fastapi.security import OAuth2PasswordBearer
from fastapi.encoders import jsonable_encoder
from dotenv import load_dotenv
from core.jwt import verify_token, create_access_token
from api_calls import *
from fixed_data.list_of_industries import INDUSTRIES
from fixed_data.functions import valid_functions
from fixed_data.levels import updated_level_map
from fixed_data.countries_id import country_ids
from google_service.utils import *
from datetime import datetime
from sqlalchemy.orm import Session
from models import init_db, SessionLocal, ProcessEntry, ProcessItem, ProcessLeads
import uuid
from sqlalchemy import String, text, case, func, desc
from sqlalchemy import inspect
from process.run_process import process_entry_logic
from cache_manager import get_processed_data, cleanup_old_cache_entries
import asyncio

from middlware.input_validation import validate_input
from middlware.input_validation import validate_admin_password

from openai_service.ai_cleaner   import ai_format_keywords

load_dotenv()

init_db()

# 🔐 ENV VARS
SESSION_SECRET_KEY = os.getenv("SESSION_SECRET_KEY")
LOGIN_PASSWORD = os.getenv("LOGIN_PASSWORD")

# 🧠 OpenAI Client

# 📒 FastAPI setup
app = FastAPI()
templates = Jinja2Templates(directory="templates")
app.mount("/static", StaticFiles(directory="static"), name="static")
app.add_middleware(SessionMiddleware, secret_key=SESSION_SECRET_KEY)
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/login")


def migration(db: Session):
    try:
        add_column_if_not_exists(db, "process_entries", "id", "VARCHAR PRIMARY KEY")
        add_column_if_not_exists(db, "process_entries", "name", "VARCHAR")
        add_column_if_not_exists(db, "process_entries", "url", "VARCHAR")
        add_column_if_not_exists(db, "process_entries", "status", "VARCHAR")
        add_column_if_not_exists(db, "process_entries", "is_stopped", "BOOLEAN DEFAULT FALSE")
        add_column_if_not_exists(db, "process_entries", "last_processed_row", "INTEGER DEFAULT 0")
        add_column_if_not_exists(db, "process_entries", "updated_at", "TIMESTAMP DEFAULT CURRENT_TIMESTAMP")
        add_column_if_not_exists(db, "process_entries", "error_message", "TEXT")
        add_column_if_not_exists(db, "process_entries", "input_data", "TEXT")
        print("✅ Migration completed successfully", flush=True)

        add_column_if_not_exists(db, "process_items", "id", "INTEGER PRIMARY KEY")
        add_column_if_not_exists(db, "process_items", "entry_id", "VARCHAR FOREIGN KEY REFERENCES process_entries(id)")
        add_column_if_not_exists(db, "process_items", "company_name", "VARCHAR")
        add_column_if_not_exists(db, "process_items", "domain", "VARCHAR")
        add_column_if_not_exists(db, "process_items", "mode", "VARCHAR")
        add_column_if_not_exists(db, "process_items", "country", "VARCHAR")
        add_column_if_not_exists(db, "process_items", "employees", "VARCHAR")
        print("✅ Migration for process_items1 completed successfully", flush=True)

        add_column_if_not_exists(db, "process_items", "employees_prooflink", "VARCHAR")
        add_column_if_not_exists(db, "process_items", "subindustry", "VARCHAR")
        add_column_if_not_exists(db, "process_items", "industry", "VARCHAR")
        add_column_if_not_exists(db, "process_items", "revenue", "VARCHAR")
        add_column_if_not_exists(db, "process_items", "revenue_prooflink", "VARCHAR")
        add_column_if_not_exists(db, "process_items", "status", "VARCHAR")
        add_column_if_not_exists(db, "process_items", "HQ", "VARCHAR")
        add_column_if_not_exists(db, "process_items", "company_id", "VARCHAR")
        add_column_if_not_exists(db, "process_items", "process_status", "VARCHAR DEFAULT 'unprocessed'")
        print("✅ Migration for process_items2 completed successfully", flush=True)

        add_column_if_not_exists(db, "process_leads", "id", "INTEGER PRIMARY KEY")
        add_column_if_not_exists(db, "process_leads", "entry_id", "VARCHAR FOREIGN KEY REFERENCES process_entries(id)")
        add_column_if_not_exists(db, "process_leads", "company_id", "VARCHAR")
        add_column_if_not_exists(db, "process_leads", "first_name", "VARCHAR")
        add_column_if_not_exists(db, "process_leads", "last_name", "VARCHAR")
        add_column_if_not_exists(db, "process_leads", "job_title", "VARCHAR")
        add_column_if_not_exists(db, "process_leads", "linkedin_url", "VARCHAR")
        add_column_if_not_exists(db, "process_leads", "location", "VARCHAR")
        add_column_if_not_exists(db, "process_leads", "email", "VARCHAR")
        add_column_if_not_exists(db, "process_leads", "email_status", "VARCHAR")
        add_column_if_not_exists(db, "process_leads", "last_activity", "VARCHAR")
        add_column_if_not_exists(db, "process_leads", "process_status", "VARCHAR DEFAULT 'unprocessed'")
        print("✅ Migration for process_leads completed successfully", flush=True)
    except Exception as e:
        raise e

# ✅ Second startup event - Cache cleanup (NEW)
@app.on_event("startup")
async def startup_cache_cleanup():
    """
    Start the cache cleanup background task
    """
    print("🚀 Starting cache cleanup background task", flush=True)
    asyncio.create_task(cleanup_old_cache_entries())
    db = SessionLocal()
    try:
        migration(db)
    except Exception as e:
        print(f"❌ Manual migration failed: {e}", flush=True)
    finally:
        db.close()

# def add_column_if_not_exists(db, table_name, column_name, column_type):
#     inspector = inspect(db.bind)
#     columns = [col["name"] for col in inspector.get_columns(table_name)]
#     if column_name not in columns:
#         conn = db.connection()
#         conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_type}"))

def add_column_if_not_exists(db, table_name, column_name, column_type):
    inspector = inspect(db.bind)
    columns = [col["name"] for col in inspector.get_columns(table_name)]
    if column_name in columns:
        return  # Already exists

    try:
        db.execute(
            text(f'ALTER TABLE "{table_name}" ADD COLUMN "{column_name}" {column_type}')
        )
        db.commit()
        print(f"⚙️ Added column {column_name} to {table_name}", flush=True)
    except Exception as e:
        print(f"❌ Failed adding column {column_name}: {e}", flush=True)
        db.rollback()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ✅ Auth Helpers
def get_current_user(access_token: str = Cookie(None)):
    payload = verify_token(access_token)
    if payload is None:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    return payload


@app.get("/", response_class=HTMLResponse)
def password_page(request: Request):
    return templates.TemplateResponse("password.html", {"request": request})


@app.post("/login")
def login(request: Request, password: str = Form(...)):

    if password == LOGIN_PASSWORD:
        token = create_access_token({"sub": "admin"})
        response = RedirectResponse(url="/dashboard", status_code=303)
        response.set_cookie("access_token", token, httponly=True)
        return response
    return templates.TemplateResponse("password.html", {"request": request, "error": "Invalid password"})


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard(
    request: Request, 
    user: dict = Depends(get_current_user),
    db: Session = Depends(get_db)
    ):

    error = request.query_params.get("error")

    status_priority = case(
        (func.lower(func.trim(ProcessEntry.status)) == "in progress", 1),
        else_=0
    )

    entries = (
        db.query(ProcessEntry)
        .order_by(desc(ProcessEntry.updated_at))
        .all()
    )
    
    all_countries = list(country_ids.keys())

    return templates.TemplateResponse(
        "index.html",
        {
            "request": request,
            "entries": entries,
            "industries": INDUSTRIES,
            "functions": valid_functions,
            "levels": updated_level_map,
            "all_countries": all_countries,
            "cache_bust": datetime.now().timestamp(),
            "message": "The access for editing is needed." if error == "no_edit" else None,
            "status": "warning" if error == "no_edit" else None
        }
    )


@app.post("/process")
async def process_sheet(request: Request, db: Session = Depends(get_db), background_tasks: BackgroundTasks = None,):
    """
    Process the start action.
    """
    data = await request.json()
    is_valid_input = validate_input(data)
    if is_valid_input !=True:
        return is_valid_input

    sheet_url = data.get("sheet_url")

    try:
        sheet_name = get_sheet_name(sheet_url)
    except RuntimeError:
        return JSONResponse(
            status_code=400,
            content={"error": "no_edit"}
        )
        
    entry_id = uuid.uuid4().hex

    entry = ProcessEntry(
    id=entry_id,
    name=sheet_name,
    url=sheet_url,
    status="In Progress",
    last_processed_row=1,
    input_data={
        "geo": data.get("geo"),
        "exclude_keywords": data.get("exclude_keywords"),
        "sheet_url": data.get("sheet_url"),
        "company_geo": data.get("company_geo"),
        "sup_emails_sheet_url": data.get("sup_emails_sheet_url"),
        "sup_domains_sheet_url": data.get("sup_domains_sheet_url"),
        "sup_names_sheet_url": data.get("sup_names_sheet_url"),
        "goal": data.get("goal"),
        "lpc": data.get("lpc"),
        "size": data.get("size"),
        "industry": data.get("industry"),
        "revenue": data.get("revenue"),
        "requirements": data.get("requirements"),
        "process_type": data.get("process_type"),
        }
    )

    db.add(entry)
    db.commit()
    
    # db.refresh(entry)

    def run_main_logic(entry_id: str):
        """
        Run main process.
        """  
        process_entry_logic(entry_id)

    background_tasks.add_task(run_main_logic, entry_id)

    return JSONResponse(content={
        "success": True,
        "entry_id": entry_id,
        "message": "Processing started"
    })


@app.get("/api/entries")
def api_entries(request: Request, access_token: str = Cookie(None), db: Session = Depends(get_db)):
    """
    Update UI table via DB content.
    """
    if not access_token or verify_token(access_token) is None:
        if "text/html" in request.headers.get("accept", ""):
            return RedirectResponse(url="/", status_code=302)
        return JSONResponse(status_code=401, content={"error": "Unauthorized"})

    entries = db.query(ProcessEntry).order_by(desc(ProcessEntry.updated_at)).all()

    return JSONResponse(content=jsonable_encoder([{
        "id": entry.id,
        "name": entry.name,
        "url": entry.url,
        "status": entry.status,
        "input_data": entry.input_data,
        "error_message": entry.error_message,

    } for entry in entries]))


@app.post("/stop/{entry_id}")
def stop_entry(entry_id: str, user: dict = Depends(get_current_user)):
    db = SessionLocal()
    try:
        entry = db.query(ProcessEntry).filter_by(id=entry_id).first()
        if entry:
            entry.is_stopped = True
            entry.status = "Stopped"
            db.commit()
            return {"success": True, "status": entry.status}  
        return {"success": False, "error": "Entry not found"}
    finally:
        db.close()


@app.post("/resume/{entry_id}")
def resume_process(entry_id: str, background_tasks: BackgroundTasks):
    """
    Continue process if failed or stopped.
    """
    db = SessionLocal()
    try:
        entry = db.query(ProcessEntry).filter_by(id=entry_id).first()
        if not entry:
            return {"error": "Entry not found"}

        # Only resume if stopped or 
        temp_entry = db.query(ProcessEntry).filter_by(id=entry_id).first()
        if temp_entry.status in ["Stopped", "Failed"]:
            temp_entry.is_stopped = False
            temp_entry.status = "In Progress"
            db.commit()
            db.refresh(temp_entry)

        # Schedule processing in background
        background_tasks.add_task(process_entry_logic, entry_id)

        return {"message": "Resuming process in background"}

    except Exception as e:
        db.rollback()
        if entry:
            entry.status = "Failed"
            entry.error_message = str(e)
            db.commit()
        return {"error": f"Resume failed: {e}"}

    finally:
        db.close()


@app.post("/delete/{sheet_id}")
def delete_sheet(sheet_id: str, user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    row = db.query(ProcessEntry).filter_by(id=sheet_id).first()
    company_datas = db.query(ProcessItem).filter_by(entry_id=sheet_id).all()
    lead_datas = db.query(ProcessLeads).filter_by(entry_id=sheet_id).all()
    if row:
        db.delete(row)
    for company_data in company_datas:
        db.delete(company_data)
    for lead_data in lead_datas:
        db.delete(lead_data)
    db.commit()
    return RedirectResponse(url="/dashboard", status_code=303)


# @app.post("/api/delete-all", status_code=status.HTTP_200_OK)
# def delete_all_entries(db: Session = Depends(get_db)):
#     db.query(ProcessEntry).delete()
#     db.commit()
#     return {"detail": "All entries deleted"}


@app.post("/api/delete-all", status_code=status.HTTP_200_OK)
def delete_all_entries(db: Session = Depends(get_db)):
    entries = db.query(ProcessEntry).all()
    company_datas = db.query(ProcessItem).all()
    lead_datas = db.query(ProcessLeads).all()

    for entry in entries:
        db.delete(entry)  # ORM delete → cascades to ProcessItem
    for company_data in company_datas:
        db.delete(company_data)
    for lead_data in lead_datas:
        db.delete(lead_data)
    db.commit()
    return {"detail": "All entries and related items deleted"}


@app.get("/api/process-data/{entry_id}")
async def get_process_data(entry_id: str, request: Request):
    """
    Get processed data for frontend display
    """
    access_token = request.cookies.get("access_token")
    if not access_token or verify_token(access_token) is None:
        return JSONResponse(status_code=401, content={"error": "Unauthorized"})
    
    data = get_processed_data(entry_id)

    if not data:
        return JSONResponse(status_code=404, content={"error": "Process data not found or expired"})
    
    return JSONResponse(content={
        "success": True,
        "data": {
            "entry_id": entry_id,
            "entry_name": data.get("entry_name", "Unknown Entry"),
            "job_levels": data.get("job_levels", []),
            "job_functions": data.get("job_functions", []),
            "keywords": data.get("keywords", []),
            "geo_locations": data.get("geo_locations", []),
            "processed_at": data.get("timestamp", ""),
            "status": "processed"
        }
    })

@app.post("/api/autoformating")
async def keywords_formatting(request: Request):
    """
    Format keywords for frontend display
    """
    data = await request.json()
    keywords = data.get("keywords")
    formatted_keywords = ai_format_keywords(keywords)
    return JSONResponse(content={"formatted_keywords": formatted_keywords})