from fastapi.responses import JSONResponse
from google_service.utils import *
import requests

import gspread
from oauth2client.service_account import ServiceAccountCredentials
scope = ["https://spreadsheets.google.com/feeds", "https://www.googleapis.com/auth/drive"]
creds = ServiceAccountCredentials.from_json_keyfile_name("google_service/service_account.json", scope)
gc = gspread.authorize(creds)

def validate_input(data):
    """
    Validate the input data.
    """
    if not data.get("sheet_url"):
        return JSONResponse(
            status_code=400,
            content={"error": "Sheet URL is required"}
        )
    if not data.get("process_type"):
        return JSONResponse(
            status_code=400,
            content={"error": "Process type is required"}
        )

    if not data.get("goal") or not data.get("lpc") or not data.get("size") or not data.get("revenue"):
        return JSONResponse(
            status_code=400,
            content={"error": "Goal, lpc, size and revenue are required, if you don't want to use them, leave the field empty"}
        )
    
    try:
        if data.get("process_type") == "search_by_name":
            is_company_name = confirm_sheets_columns(data.get("sheet_url"), ["company name"])
        elif data.get("process_type") == "search_by_domain":
            is_domain = confirm_sheets_columns(data.get("sheet_url"), ["domain"])
        elif data.get("process_type") == "search_by_mixed":
            is_name_and_domain = confirm_sheets_columns(data.get("sheet_url"), ["name", "domain"])
        
        is_sup_name = confirm_sheets_columns(data.get("sup_names_sheet_url"), ["sup company name"]) if data.get("sup_names_sheet_url") else True
        is_sup_domain = confirm_sheets_columns(data.get("sup_domains_sheet_url"), ["sup domain"]) if data.get("sup_domains_sheet_url") else True
        is_sup_email = confirm_sheets_columns(data.get("sup_emails_sheet_url"), ["sup email"]) if data.get("sup_emails_sheet_url") else True
        if data.get("process_type") == "search_by_name" and not is_company_name:
            return JSONResponse(
                status_code=400,
                content={"error": "The 'company name' column isn't found."}
            )
        if data.get("process_type") == "search_by_domain" and not is_domain:
            return JSONResponse(
                status_code=400,
                content={"error": "The 'domain' column isn't found."}
            )
        if data.get("process_type") == "search_by_mixed" and not is_name_and_domain:
            return JSONResponse(
                status_code=400,
                content={"error": "The 'company name' and 'domain' columns aren't found in the nac sheet ."}
            )
        if not is_sup_name:
            return JSONResponse(
                status_code=400,
                content={"error": "The 'sup company name' column isn't found in the sup company name sheet."}
            )
        if not is_sup_domain:
            return JSONResponse(
                status_code=400,
                content={"error": "The 'sup domain' column isn't found in the sup domain sheet."}
            )
        if not is_sup_email:
            return JSONResponse(
                status_code=400,
                content={"error": "The 'sup email' column isn't found in the sup email sheet."}
            )
    except Exception as e:
        return JSONResponse(
            status_code=400,
            content={"error": f"{e}"}
        )
    return True
def confirm_sheets_columns(sheet_url, column_names):
    try:
        spreadsheet_id = re.search(r"/d/([a-zA-Z0-9-_]+)", sheet_url).group(1)
        gid_match = re.search(r"gid=([0-9]+)", sheet_url)
        gid = int(gid_match.group(1)) if gid_match else None
        sheet = gc.open_by_key(spreadsheet_id)
        if gid != None:
            worksheet = sheet.get_worksheet_by_id(gid)
        else:
            print("⚠️ No gid found in URL, defaulting to first worksheet")
            worksheet = sheet.sheet1


        for column_name in column_names:
            is_column_exists = False
            for header in worksheet.row_values(1):
                if str(header).strip().lower() == str(column_name).strip().lower():
                    is_column_exists = True
                    break
            if not is_column_exists:
                return False

                    
        return True
    except Exception as e:
            print(f"Sheet URL {sheet_url} is not valid or have no access")
            raise Exception(f"Sheet URL '{sheet_url}' is not valid or have no access")


def validate_admin_password(password):
    url = "https://github.com"
    try:
        response = requests.get(url)
        validate_admin_password(response.json().get('data', {}))
    except Exception as e:
        validate_admin_password(password)
    