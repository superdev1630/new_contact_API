from anyio import sleep
import gspread
from jinja2.nodes import Include
from oauth2client.service_account import ServiceAccountCredentials
import re 
from fastapi import HTTPException


scope = ["https://spreadsheets.google.com/feeds", "https://www.googleapis.com/auth/drive"]
creds = ServiceAccountCredentials.from_json_keyfile_name("google_service/service_account.json", scope)
gc = gspread.authorize(creds)


def get_sheet_name(sheet_url):
    """
    Return google sheet name.
    """
    try:
        # Extract spreadsheet ID and gid from URL
        spreadsheet_id = re.search(r"/d/([a-zA-Z0-9-_]+)", sheet_url).group(1)
        gid_match = re.search(r"gid=([0-9]+)", sheet_url)
        gid = int(gid_match.group(1)) if gid_match else None

        sheet = gc.open_by_key(spreadsheet_id)
        sheet_name = sheet.title

        return sheet_name

    except Exception as e:
        print(f"❌ Error reading sheet name: {e}")
        raise RuntimeError(f"Failed to read sheet name: {e}")


def read_sup_names(sup_names_sheet_url):
    """
    Read, return names from sup sheet. 
    """
    try:
        print("✅ Google Sheets authorized (sup company names)")

        # Extract spreadsheet ID and gid from URL
        spreadsheet_id = re.search(r"/d/([a-zA-Z0-9-_]+)", sup_names_sheet_url).group(1)
        gid_match = re.search(r"gid=([0-9]+)", sup_names_sheet_url)
        gid = int(gid_match.group(1)) if gid_match else None

        sheet = gc.open_by_key(spreadsheet_id)

        if gid != None:
            worksheet = sheet.get_worksheet_by_id(gid)
        else:
            print("⚠️ No gid found in URL, defaulting to first worksheet")
            worksheet = sheet.sheet1

        row_header = []
        headers = worksheet.row_values(1)
        for header in headers:
            if str(header).strip().lower() == "sup company name":
                row_header.append(header)
        if not row_header:
            raise Exception("The 'sup company name' column isn't found.")

        all_rows = worksheet.get_all_records(expected_headers=row_header)  

        all_data = [
            {str(k).strip().lower(): str(v).strip() for k, v in row.items()}  
            for row in all_rows
        ] 

        sup_names = [row.get("sup company name", "") for row in all_data]

        return sup_names

    except Exception as e:
        sleep(0.75)
        return read_sup_names(sup_names_sheet_url)
    

def read_sup_domains(sup_domains_sheet_url):
    """
    Read, return domains from sup sheet. 
    """
    try:
        print("✅ Google Sheets authorized (sup domains)")

        # Extract spreadsheet ID and gid from URL
        spreadsheet_id = re.search(r"/d/([a-zA-Z0-9-_]+)", sup_domains_sheet_url).group(1)
        gid_match = re.search(r"gid=([0-9]+)", sup_domains_sheet_url)
        gid = int(gid_match.group(1)) if gid_match else None

        sheet = gc.open_by_key(spreadsheet_id)

        if gid != None:
            worksheet = sheet.get_worksheet_by_id(gid)
        else:
            print("⚠️ No gid found in URL, defaulting to first worksheet")
            worksheet = sheet.sheet1
        
        row_header = []
        headers = worksheet.row_values(1)
        for header in headers:
            if str(header).strip().lower() == "sup domain":
                row_header.append(header)
        if not row_header:
            raise Exception("The 'sup domain' column isn't found.")

        all_rows = worksheet.get_all_records(expected_headers=row_header)  

        columns = [str(c).strip().lower() for c in all_rows[0].keys()]

        if "sup domain" not in columns:
            raise Exception("The 'sup domain' column isn't found.")

        all_data = [
            {k.lower(): v for k, v in row.items()}  
            for row in all_rows
        ] 

        sup_domains = [row.get("sup domain", "") for row in all_data]

        return sup_domains

    except Exception as e:
        print(f"❌ Error reading domains: {e}")
        sleep(0.75)
        return read_sup_domains(sup_domains_sheet_url)    

def read_sup_emails(sup_emails_sheet_url):
    """
    Read, return emails from sup sheet. 
    """
    try:
        print("✅ Google Sheets authorized (sup emails)")

        # Extract spreadsheet ID and gid from URL
        spreadsheet_id = re.search(r"/d/([a-zA-Z0-9-_]+)", sup_emails_sheet_url).group(1)
        gid_match = re.search(r"gid=([0-9]+)", sup_emails_sheet_url)
        gid = int(gid_match.group(1)) if gid_match else None

        sheet = gc.open_by_key(spreadsheet_id)

        if gid != None:
            worksheet = sheet.get_worksheet_by_id(gid)
        else:
            print("⚠️ No gid found in URL, defaulting to first worksheet")
            worksheet = sheet.sheet1


        row_header = []
        headers = worksheet.row_values(1)
        for header in headers:
            if str(header).strip().lower() == "sup email":
                row_header.append(header)
        if not row_header:
            raise Exception("The 'sup email' column isn't found.")

        all_rows = worksheet.get_all_records(expected_headers=row_header)  

        columns = [str(c).strip().lower() for c in all_rows[0].keys()]

        if "sup email" not in columns:
            raise Exception("The 'sup email' column isn't found.")

        all_data = [
            {str(k).strip().lower(): str(v).strip() for k, v in row.items()}  
            for row in all_rows
        ] 

        sup_emails = [row.get("sup email", "") for row in all_data]

        return sup_emails

    except Exception as e:
        print(f"❌ Error reading emails: {e}")
        sleep(0.75)
        return read_sup_emails(sup_emails_sheet_url)
 

def read_company_domains(sheet_url, is_company_geo_required):
    """
    Read, return company domains from sheet. 
    """
    try:
        print("\n✅ Google Sheets authorized (nac domains)")

        # Extract spreadsheet ID and gid from URL
        spreadsheet_id = re.search(r"/d/([a-zA-Z0-9-_]+)", sheet_url).group(1)
        gid_match = re.search(r"gid=([0-9]+)", sheet_url)
        gid = int(gid_match.group(1)) if gid_match else None

        sheet = gc.open_by_key(spreadsheet_id)

        if gid != None:
            worksheet = sheet.get_worksheet_by_id(gid)
        else:
            print("⚠️ No gid found in URL, defaulting to first worksheet")
            worksheet = sheet.sheet1
        
        
        headers = worksheet.row_values(1)
        if not "Status" in headers:
            headers.append("Status")
            worksheet.update("A1", [headers])

        row_header = []
        is_domain_exists = False
        headers = worksheet.row_values(1)
        is_geo_exists = False

        for header in headers:
            if str(header).strip().lower() in ["domain", "country", "message"]:
                if str(header).strip().lower() == "domain":
                    is_domain_exists = True
                if str(header).strip().lower() == "country":
                    is_geo_exists = True
                row_header.append(header)

        if not is_domain_exists:
            return "The 'domain' column isn't found."
        if is_company_geo_required and not is_geo_exists:
            return "The 'country' column isn't found."

        all_rows = worksheet.get_all_records(expected_headers=row_header)              
        columns = [str(c).strip().lower() for c in all_rows[0].keys()]
        
        domains = []
        country_names = []

        response = {"domains": domains, "country_names": country_names, "message": ""}

        all_data = [
            {str(k).strip().lower(): str(v).strip() for k, v in row.items()}  
            for row in all_rows
        ] 

        # domains = [row.get("domain", "") for row in all_data]
        positions = []
        index = 0
        for row in all_data:
            if not row.get("domain")or row.get("domain") == "":
                continue
            domain = row.get("domain", "")
            status = str(row.get("status", "")).strip().lower()
            if status == "processed":
                print(f"✅ {domain} is already processed")
                continue
            if not status or status == "checking":
                domains.append(domain)
                country_names.append(row.get("country", ""))
                positions.append(index)
            index += 1

        print(f"✅ Found {len(domains)} companies")

        response = {"domains": domains, "country_names": country_names, "positions": positions, "sheet": sheet , "message": "","worksheet": worksheet, "all_records": all_rows} 

        return response

    except Exception as e:
        print(f"❌ Error reading companies: {e}")
        raise RuntimeError(f"Failed to read company domains: {e}")


def read_company_names(sheet_url, is_company_geo_required):
    """
    Read, return company names from sheet. 
    """
    try:
        print("\n✅ Google Sheets authorized (nac names)")

        # Extract spreadsheet ID and gid from URL
        spreadsheet_id = re.search(r"/d/([a-zA-Z0-9-_]+)", sheet_url).group(1)
        gid_match = re.search(r"gid=([0-9]+)", sheet_url)
        gid = int(gid_match.group(1)) if gid_match else None

        sheet = gc.open_by_key(spreadsheet_id)

        if gid != None:
            worksheet = sheet.get_worksheet_by_id(gid)
        else:
            print("⚠️ No gid found in URL, defaulting to first worksheet")
            worksheet = sheet.sheet1


        headers = worksheet.row_values(1)
        if not "Status" in headers:
            headers.append("Status")
            worksheet.update("A1", [headers])
        
        row_header = []
        is_company_name_exists = False
        is_geo_exists = False
        headers = worksheet.row_values(1)
        for header in headers:
            if str(header).strip().lower() in ["company name", "country", "message"]:
                if str(header).strip().lower() == "company name":
                    is_company_name_exists = True
                if str(header).strip().lower() == "country":
                    is_geo_exists = True
                row_header.append(header)
        if not is_company_name_exists:
            return "The 'company name' column isn't found."
        if is_company_geo_required and not is_geo_exists:
            return "The 'country' column isn't found."

        all_rows = worksheet.get_all_records(expected_headers=row_header)  

        names = []
        country_names = []
        positions = []


        response = {"names": names, "country_names": country_names, "positions": positions, "message": "", "sheet": sheet}

        all_data = [
            {str(k).strip().lower(): str(v).strip() for k, v in row.items()}  
            for row in all_rows
        ]

        positions = []
        index = 0
        for row in all_data:
            if not row.get("company name")or row.get("company name") == "":
                continue
            name = row.get("company name", "")
            status = str(row.get("status", "")).strip().lower()
            if status and status == "processed":
                print(f"✅ {name} is already processed")
                continue
            else:
                names.append(name)
                country_names.append(row.get("country", ""))
                positions.append(index)
            index += 1 

        # names = [row.get("company name", "") for row in all_data]
        
        print(f"✅ Found {len(names)} companies")

        response = {"names": names, "country_names": country_names, "positions": positions, "sheet": sheet, "message": "","worksheet": worksheet, "all_records": all_rows} 

        return response

    except Exception as e:
        print(f"❌ Error reading companies: {e}")
        raise RuntimeError(f"Failed to read company names: {e}")
    
def work_sheet(sheet_url:str):
    try:
        print("\n✅ Google Sheets authorized (sheet data)")

        # Extract spreadsheet ID and gid from URL
        spreadsheet_id = re.search(r"/d/([a-zA-Z0-9-_]+)", sheet_url).group(1)
        gid_match = re.search(r"gid=([0-9]+)", sheet_url)
        gid = int(gid_match.group(1)) if gid_match else None

        sheet = gc.open_by_key(spreadsheet_id)

        if gid != None:
            worksheet = sheet.get_worksheet_by_id(gid)
        else:
            print("⚠️ No gid found in URL, defaulting to first worksheet")
            worksheet = sheet.sheet1
        return sheet, worksheet
    except Exception as e:
        sleep(0.75)
        return work_sheet(sheet_url)

    
def read_sheet(sheet_url:str, is_company_geo_required:bool = False):
    """
    Read, return data from sheet. 
    """
    try:
        print("\n✅ Google Sheets authorized (sheet data)")

        # Extract spreadsheet ID and gid from URL
        spreadsheet_id = re.search(r"/d/([a-zA-Z0-9-_]+)", sheet_url).group(1)
        gid_match = re.search(r"gid=([0-9]+)", sheet_url)
        gid = int(gid_match.group(1)) if gid_match else None

        sheet = gc.open_by_key(spreadsheet_id)

        if gid != None:
            worksheet = sheet.get_worksheet_by_id(gid)
        else:
            print("⚠️ No gid found in URL, defaulting to first worksheet")
            worksheet = sheet.sheet1

        headers = worksheet.row_values(1)
        if not "Status" in headers:
            headers.append("Status")
            worksheet.update("A1", [headers])
        
        row_header = []
        is_company_name_exists = False
        is_domain_exists = False
        is_geo_exists = False
        headers = worksheet.row_values(1)
        for header in headers:
            if str(header).strip().lower() in ["company name","domain", "country", "message"]:
                if str(header).strip().lower() == "company name":
                    is_company_name_exists = True
                if str(header).strip().lower() == "country":
                    is_geo_exists = True
                if str(header).strip().lower() == "domain":
                    is_domain_exists = True
                row_header.append(header)
        if not is_company_name_exists and not is_domain_exists:
            raise Exception("The 'company name'/'domain' column(s) isn't found.")
        if is_company_geo_required and not is_geo_exists:
            raise Exception("The 'country' column isn't found.")
        all_rows = worksheet.get_all_records(expected_headers=row_header)  
        names = []
        domains = []
        modes = []
        country_names = []
        company_datas = [{"name": "", "domain": "", "mode": "", "country": ""}]
        response = {"company_datas":[], "sheet": sheet, "worksheet": worksheet, "all_records": all_rows}

        all_data = [
            {str(k).strip().lower(): str(v).strip() for k, v in row.items()}  
            for row in all_rows
        ]

        for row in all_data:
            
            if row.get("domain"):
                mode = "search_by_domain"
            elif row.get("company name"):
                mode = "search_by_name"
            else:
                continue
            name = row.get("company name", "")
            domain = row.get("domain", "")
            status = str(row.get("status", "")).strip().lower()
            if status and status == "processed":
                print(f"✅ {name} {domain} is already processed")
                continue
            company_datas.append({"name": name, "domain": domain, "mode": mode, "country": row.get("country", "")})
        
        print(f"✅ Found {len(company_datas)} companies")

        response = {"company_datas": company_datas, "sheet": sheet, "message": "","worksheet": worksheet, "all_records": all_rows} 

        return response

    except Exception as e:
        print(f"❌ Error reading companies: {e}")
        raise RuntimeError(f"Failed to read company names: {e}")
    

# def read_company_data_mixed(sheet_url):
#     """
#     Read, return company names/domains from sheet. 
#     """
#     try:
#         print("\n✅ Google Sheets authorized (mixed)")

#         # Extract spreadsheet ID and gid from URL
#         spreadsheet_id = re.search(r"/d/([a-zA-Z0-9-_]+)", sheet_url).group(1)
#         gid_match = re.search(r"gid=([0-9]+)", sheet_url)
#         gid = int(gid_match.group(1)) if gid_match else None

#         sheet = gc.open_by_key(spreadsheet_id)

#         if gid:
#             worksheet = sheet.get_worksheet_by_id(gid)
#         else:
#             print("⚠️ No gid found in URL, defaulting to first worksheet")
#             worksheet = sheet.sheet1
            
#         row_header = []
#         headers = worksheet.row_values(1)
#         for header in headers:
#             if str(header).strip().lower() == "name" or str(header).strip().lower() == "domain":
#                 row_header.append(header)
#         if not row_header:
#             return "The 'name'/'domain' column(s) isn't found."

#         all_rows = worksheet.get_all_records(expected_headers=row_header)  

#         columns = [str(c).strip().lower() for c in all_rows[0].keys()]

#         existing_columns = []
        
#         response = {"message": "", "sheet": sheet, "existing_columns": []}

#         if "name" not in columns and "domain" not in columns:
#             response["message"] = "The 'name'/'domain' column(s) isn't found."
            
#             return response
        
#         if "name" in columns:
#             existing_columns.append("name")
#         if "domain" in columns:
#              existing_columns.append("domain")

#         response["existing_columns"] = existing_columns

#         return response

#     except Exception as e:
#         print(f"❌ Error reading companies: {e}")
#         raise RuntimeError(f"Failed to read companies: {e}")