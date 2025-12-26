from google_service.sheet_processor import write_results_in_tab, flush_all_buffers, register_flush_on_exit, mark_status_one_row, _ensure_worksheet_and_header, _append_rows_with_retries
from utils.utils import *
from utils.search_by_name import get_company_info_from_name
from openai_service.test_openai import city_in_country, level_match
import json
import random
from api_calls import *
from fixed_data.industries import find_matching_industry
from fixed_data.list_of_industries import INDUSTRIES as all_industries
from fixed_data.countries_id import country_ids
from fixed_data.countries_code import country_codes
from google_service.utils import *
from typing import Dict, Any
from cache_manager import store_processed_data, delete_processed_data
from models import SessionLocal, ProcessEntry, ProcessItem, ProcessLeads
from fastapi.responses import JSONResponse
from fixed_data.levels import *

# Load .env variables
import os
from dotenv import load_dotenv
load_dotenv()

# ENV VARS
API_KEY = os.getenv("RAPIDAPI_KEY")
API_KEY_VERIFY = os.getenv("RAPIDAPI_KEY_VERIFY")

def write_results_to_sheet(sheet,tab_name,company_data=None, lead_data=None, depth=0):
    try:
        if company_data.company_name.strip() == "" and company_data.domain.strip() == "":
            return
        is_suitable = True if tab_name == "result" else False
        status = company_data.status
        if tab_name == "h activity":
            status = "h activity"
        if lead_data:
            if tab_name == "h title":
                status = lead_data.email_status
                lead_data.email_status = "-"
                
            first_name = lead_data.first_name
            last_name = lead_data.last_name
            title = lead_data.job_title
            prooflink = lead_data.linkedin_url
            location = lead_data.location
            email = lead_data.email
            email_status = lead_data.email_status
            last_activity = lead_data.last_activity
        else:
            first_name = "-"
            last_name = "-"
            title = "-"
            prooflink = "-"
            location = "-"
            email = "-"
            email_status = "-"
            last_activity = "-"

        results = {
            "Company Name": company_data.company_name,
            "domain": company_data.domain,
            "employees": company_data.employees,
            "employees_prooflink": company_data.employees_prooflink,
            "subindustry": company_data.subindustry,
            "industry": company_data.industry,
            "revenue": company_data.revenue,
            "revenue_prooflink": company_data.revenue_prooflink,
            "headquarters": company_data.HQ,
            "first_name": first_name,
            "last_name": last_name,
            "title": title,
            "prooflink": prooflink,
            "location": location,
            "status":status,
            "email": email,
            "email_status": email_status,
            "last_activity": last_activity,

            "company_id": company_data.company_id,
        }

        header = ['Company Name', 'domain', 'employees', 'employees_prooflink', 'subindustry', 'industry', 'revenue', 'revenue_prooflink', 'headquarters', 'first_name', 'last_name', 'title', 'prooflink', 'location', 'status', 'email', 'email_status', 'last_activity', 'company_id']
        row = list([str(value) for value in results.values()])
        work_sheet = _ensure_worksheet_and_header(sheet, tab_name, header)
        _append_rows_with_retries(work_sheet, [row])


    except Exception as e:
        print(f"WARN::: Error writing results to sheet: {e} .......retrying.....")
        if depth < 3:
            write_results_to_sheet(sheet, tab_name, company_data, lead_data,depth+1)
        else:
            print("❌: Max retries reached for writing to sheet.")




def process_entry_logic(entry_id: str):
    db = SessionLocal()
        
    try:
        print(f"🚀 Starting processing for entry: {entry_id}")
        worksheet = None
        sheet = None
        all_records = None
        mark_headers = None
        entry = db.query(ProcessEntry).filter_by(id=entry_id).first()
        if not entry:
            print(f"❌ ProcessEntry with id {entry_id} not found.")
            raise Exception(f"ProcessEntry with id {entry_id} not found.")
        user_input_data = entry.input_data
        if isinstance(user_input_data, str) or isinstance(user_input_data, bytes) or isinstance(user_input_data, bytearray):
            user_input_data = json.loads(user_input_data)
        if "select_all_countries" in user_input_data["geo"]:
            user_input_data["geo"] = list(country_ids.keys())
        goal=user_input_data["goal"]
        level1 = user_input_data["requirements"][0]["level1"]
        if level1:
            level1= str(level1).split(",")
        else:
            level1=[]
        for map_title in updated_level_map.keys():
            if map_title in level1:
                level1.remove(map_title)
                for sub_level in updated_level_map[map_title]:
                    level1.append(sub_level)

        # level2 = user_input_data["requirements"][0]["level2"]
        # level3 = user_input_data["requirements"][0]["level3"]
        levels = get_job_levels(level1, [], [])
        if "all" in levels:
            levels.remove("all")
        print(f"🔍 Job levels determined")
        functions = user_input_data["requirements"][0]["job_function"]
        functions = normalize_functions(functions)



        
        try:
            if user_input_data["sup_names_sheet_url"]:
                sup_names = read_sup_names(user_input_data["sup_names_sheet_url"])
            else:
                sup_names = []
            if user_input_data["sup_domains_sheet_url"]:
                sup_domains = read_sup_domains(user_input_data["sup_domains_sheet_url"])
            else:
                sup_domains = []
            if user_input_data["sup_emails_sheet_url"]:
                sup_emails = read_sup_emails(user_input_data["sup_emails_sheet_url"])
            else:
                sup_emails = []

            print("✅ Sup sheets loaded")
        except Exception as e:
            print(f"{e}")
        
        try:
            sheet, worksheet = work_sheet(user_input_data["sheet_url"])
            row_header=[]
            ex_headers = worksheet.row_values(1)
            for header in ex_headers:
                if str(header).strip().lower() in ["company name","domain", "country", "message"]:
                    if str(header).strip().lower() == "company name":
                        is_company_name_exists = True
                    if str(header).strip().lower() == "country":
                        is_geo_exists = True
                    if str(header).strip().lower() == "domain":
                        is_domain_exists = True
                    row_header.append(header)
            all_records = worksheet.get_all_records(expected_headers=row_header)
            
            mark_headers = worksheet.row_values(1)
        except Exception as e:
            print(f"{e}")
            raise Exception(f"Failed to read worksheet: {e}")
        if db.query(ProcessItem).filter_by(entry_id=entry_id).count() != 0:
            print("♻️ Resuming from previous state")
            
        else:
            read_sheet_response = read_sheet(user_input_data["sheet_url"], user_input_data["company_geo"])
            print("✅ Sheet read successfully")
            sheet_company_datas = read_sheet_response["company_datas"]
            random.shuffle(sheet_company_datas)
            company_datas = []
            for sheet_company_data in sheet_company_datas:
                if sheet_company_data["name"]=="" and sheet_company_data["domain"]=="":
                    continue
                temp_company_data = {
                    "company_name": sheet_company_data["name"],
                    "domain": sheet_company_data["domain"],
                    "mode": sheet_company_data["mode"],
                    "country": sheet_company_data["country"],
                    "employees": "",
                    "employees_prooflink": "",
                    "subindustry": "",
                    "industry": "",
                    "revenue": "",
                    "revenue_prooflink": "",
                    "status": "",
                    "HQ": "",
                    "company_id": "",
                    "process_status": "unprocessed",
                }
                company_datas.append(temp_company_data)
                add_temp_item = ProcessItem(entry_id=entry_id, **temp_company_data)
                db.add(add_temp_item)
            db.commit()

            # delete duplicate and store at sheet
        temp_unique_company_datas =[]
        companies_to_process=db.query(ProcessItem).filter_by(entry_id=entry_id, process_status="unprocessed")

        for company_entry_item in companies_to_process:
            if entry.is_stopped:
                print("🛑 Process {entry_id} has been stopped by the user.")
                return
            if company_entry_item.mode == "search_by_name" and company_entry_item.company_name:
                if not company_entry_item.company_name in temp_unique_company_datas:
                    temp_unique_company_datas.append(company_entry_item.company_name)
                else:
                    company_entry_item.status = "duplicate"
                    company_entry_item.process_status = "processed"

                    is_marked, all_records = mark_status_one_row(worksheet, "search_by_name", company_entry_item.company_name, "processed", all_records,mark_headers)
                    write_results_to_sheet(sheet, "unsuitable company", company_entry_item, None)

            elif company_entry_item.mode == "search_by_domain" and company_entry_item.domain:
                if not company_entry_item.domain in temp_unique_company_datas:
                    temp_unique_company_datas.append(company_entry_item.domain)
                else:
                    company_entry_item.status = "duplicate"
                    company_entry_item.process_status = "processed"

                    is_marked, all_records = mark_status_one_row(worksheet, "search_by_domain", company_entry_item.domain, "processed", all_records,mark_headers)
                    write_results_to_sheet(sheet, "unsuitable company", company_entry_item, None)
        db.commit()

        print("✅step 1: duplicates removed")
        for company_entry_item in companies_to_process:
            if entry.is_stopped:
                print("🛑 Process {entry_id} has been stopped by the user.")
                return
            if company_entry_item.mode == "search_by_name":
                if company_entry_item.company_name in sup_names and company_entry_item.company_name:
                    company_entry_item.status = "sup company name"
                    company_entry_item.process_status = "processed" 
                    is_marked, all_records = mark_status_one_row(worksheet, "search_by_name", company_entry_item.company_name, "processed", all_records,mark_headers)
                    write_results_to_sheet(sheet, "unsuitable company", company_entry_item, None)
            elif company_entry_item.mode == "search_by_domain":
                if company_entry_item.domain in sup_domains and company_entry_item.domain:
                    company_entry_item.status = "sup domain"
                    company_entry_item.process_status = "processed"
                    is_marked, all_records = mark_status_one_row(worksheet, "search_by_domain", company_entry_item.domain, "processed", all_records,mark_headers)
                    write_results_to_sheet(sheet, "unsuitable company", company_entry_item, None)
        db.commit()
        print("✅step 2: sup names/domains removed")

        
        process_number=0
        company_bundle_for_leads =[]
        company_count_for_leads = 0
        total_count = companies_to_process.count()
        for company_entry_item in companies_to_process:
            if entry.is_stopped:
                print("🛑 Process {entry_id} has been stopped by the user.")
                return
            process_number+=1
            print(f"🔄 Processing company {process_number}/{total_count}: {company_entry_item.company_name if company_entry_item.mode == 'search_by_name' else company_entry_item.domain}")
            company_data_from_linkedin = None
            if company_entry_item.mode == "search_by_name":
                company_short_data = get_company_info_from_name(company_entry_item.company_name,company_entry_item.country)
                if company_short_data["status"] == "company not found in linkedin":
                    company_entry_item.status = "company not found in linkedin"
                    company_entry_item.process_status = "processed"
                    is_marked, all_records = mark_status_one_row(worksheet, "search_by_name", company_entry_item.company_name, "processed", all_records,mark_headers)
                    write_results_to_sheet(sheet, "unsuitable company", company_entry_item, None)
                    continue
                else:
                    company_entry_item.employees_prooflink = company_short_data["link"]
                    company_data_from_linkedin = get_company_by_url(API_KEY, company_short_data["link"])
            elif company_entry_item.mode == "search_by_domain":
                if re.search(r"\d", company_entry_item.domain):
                    company_entry_item.status = "bad data"
                    company_entry_item.process_status = "processed"
                    is_marked, all_records = mark_status_one_row(worksheet, "search_by_domain", company_entry_item.domain, "processed", all_records,mark_headers)
                    write_results_to_sheet(sheet, "unsuitable company", company_entry_item, None)
                    continue
                temp_clean_domain = get_clean_domain(company_entry_item.domain)
                if not temp_clean_domain:
                    company_entry_item.status = "invalid domain"
                    company_entry_item.process_status = "processed"
                    is_marked, all_records = mark_status_one_row(worksheet, "search_by_domain", company_entry_item.domain, "processed", all_records,mark_headers)
                    write_results_to_sheet(sheet, "unsuitable company", company_entry_item, None)
                    continue
                company_data_from_linkedin = get_company_by_domain(API_KEY, get_clean_domain(company_entry_item.domain))

            if not company_data_from_linkedin:
                company_entry_item.status = "company not found in linkedin"
                company_entry_item.process_status = "processed"
                company_entry_item.company_id = ""
                company_entry_item.employees = "-"
                company_entry_item.employees_prooflink = "-"
                company_entry_item.industry = "-"
                company_entry_item.subindustry = "-"
                company_entry_item.revenue = "-"
                company_entry_item.revenue_prooflink = "-"
                write_results_to_sheet(sheet, "unsuitable company", company_entry_item, None)
                if company_entry_item.mode == "search_by_domain":
                    is_marked, all_records = mark_status_one_row(worksheet, "search_by_domain", company_entry_item.domain, "processed", all_records,mark_headers)
                elif company_entry_item.mode == "search_by_name":
                    is_marked, all_records = mark_status_one_row(worksheet, "search_by_name", company_entry_item.company_name, "processed", all_records,mark_headers)
                continue

            if company_entry_item.mode == "search_by_name":
                company_entry_item.domain = company_data_from_linkedin.get("domain", "-")
            elif company_entry_item.mode == "search_by_domain":
                company_entry_item.company_name = company_data_from_linkedin.get("company_name", "-")

            print("✅step3: company search in linkedin completed")
            company_entry_item.employees = company_data_from_linkedin.get("employee_range", "-") if company_data_from_linkedin.get("employee_count") else "-"
            company_entry_item.employees_prooflink = company_data_from_linkedin.get("linkedin_url", "-")
            company_entry_item.subindustry = company_data_from_linkedin.get("industries",["-"])[0] if company_data_from_linkedin.get("industries")  else '-'
            company_entry_item.industry = find_matching_industry(company_data_from_linkedin.get("industries", ["-"])[0]if company_data_from_linkedin.get("industries")  else '-') 
            company_entry_item.revenue = company_data_from_linkedin.get("revenue", "-")
            company_entry_item.revenue_prooflink = company_data_from_linkedin.get("revenue_prooflink", "-")
            company_entry_item.company_id = company_data_from_linkedin.get("company_id", "-")
            company_entry_item.HQ = company_data_from_linkedin.get("hq_country", "-")

            input_industry = user_input_data["industry"]
            input_size = user_input_data["size"]

            scraped_industry = company_data_from_linkedin.get("industries")[0] if company_data_from_linkedin.get("industries")  else "-"
            scraped_industry = find_matching_industry(scraped_industry) if find_matching_industry(scraped_industry)!="Unknown" else scraped_industry
            scraped_size = company_data_from_linkedin.get("employee_range", "-")
            compared_data_info = compare_data({"input_industry": input_industry, "input_size": input_size}, {"industry": scraped_industry, "employees": scraped_size})
            if not compared_data_info["is_valid"]:
                company_entry_item.status = compared_data_info["status"]
                company_entry_item.process_status = "processed"
                write_results_to_sheet(sheet, "unsuitable company", company_entry_item, None)
                if company_entry_item.mode == "search_by_name":
                    is_marked, all_records = mark_status_one_row(worksheet, "search_by_name", company_entry_item.company_name, "processed", all_records,mark_headers)
                elif company_entry_item.mode == "search_by_domain":
                    is_marked, all_records = mark_status_one_row(worksheet, "search_by_domain", company_entry_item.domain, "processed", all_records,mark_headers)
                continue            
            print("✅step4: industry and revenue comparing completed")

            scraped_HQ_info = company_data_from_linkedin.get("hq_country", "-")
            input_geo_list = user_input_data["geo"]
            temp_geo_list = []
            for input_geo in input_geo_list:
                temp_geo_list.append(country_codes.get(input_geo))
            input_geo_list = temp_geo_list
            if user_input_data["company_geo"]:
                if str(scraped_HQ_info).strip().lower() not in input_geo_list:
                    company_entry_item.status = "hq"
                    company_entry_item.process_status = "processed"
                    write_results_to_sheet(sheet, "unsuitable company", company_entry_item, None)
                    if company_entry_item.mode == "search_by_name":
                        is_marked, all_records = mark_status_one_row(worksheet, "search_by_name", company_entry_item.company_name, "processed", all_records,mark_headers)
                    elif company_entry_item.mode == "search_by_domain":
                        is_marked, all_records = mark_status_one_row(worksheet, "search_by_domain", company_entry_item.domain, "processed", all_records,mark_headers)
                    continue
                print("✅step5: company HQ checked")
            scraped_revenue_info =get_revenue(company_entry_item.domain)
            scraped_revenue = scraped_revenue_info[0] if scraped_revenue_info[0] else "-"
            scraped_revenue_prooflink = scraped_revenue_info[1] if scraped_revenue_info[0] else "-"

            company_entry_item.revenue = scraped_revenue
            company_entry_item.revenue_prooflink = scraped_revenue_prooflink
            
            input_revenue = user_input_data["revenue"]
            compared_revenue_info = compare_revenue_data({"input_revenue": input_revenue}, {"revenue": scraped_revenue})
            if not compared_revenue_info["is_valid"]:
                company_entry_item.status = compared_revenue_info["status"]
                company_entry_item.process_status = "processed"
                write_results_to_sheet(sheet, "unsuitable company", company_entry_item, None)
                if company_entry_item.mode == "search_by_name":
                    is_marked, all_records = mark_status_one_row(worksheet, "search_by_name", company_entry_item.company_name, "processed", all_records,mark_headers)
                elif company_entry_item.mode == "search_by_domain":
                    is_marked, all_records = mark_status_one_row(worksheet, "search_by_domain", company_entry_item.domain, "processed", all_records,mark_headers)
                continue
            company_entry_item.process_status = "email"

            db.commit()
            db.refresh(company_entry_item)
            print("✅step6: company search in linkedin completed")
        
            # -------------------leads searching section-------------------
        

            temp_key_words = user_input_data["requirements"][0]["keywords"]
            if temp_key_words: 
                temp_key_words = str(temp_key_words).split(",")
            else:
                temp_key_words = []
            user_input_data_for_lead = {
                "lpc": user_input_data["lpc"],
                "keywords": temp_key_words,
                "functions": functions,
                "geo": user_input_data["geo"],
            }

            # user_input_data["keywords"] =clean_keywords(user_input_data["keywords"])
  
            user_input_data_for_lead["geo_codes"] = [country_ids[country] for country in user_input_data_for_lead["geo"]][:20]

            company_bundle_for_leads.append(company_entry_item)
            company_count_for_leads += 1
            if len(company_bundle_for_leads) < 10 and process_number < total_count:
                continue
            
            request_data_to_search_leads = {
                "current_company_ids": [item.company_id for item in company_bundle_for_leads],
                "title_keywords": temp_key_words[:20],
                "functions": user_input_data_for_lead["functions"],
                "geo_codes": user_input_data_for_lead["geo_codes"][:10],
                "title_keywords_exclude": user_input_data["exclude_keywords"],
                "limit": len(company_bundle_for_leads) * 2 * int(user_input_data_for_lead["lpc"])
            }

            request_id = search_leads(API_KEY, request_data_to_search_leads)
            print("✅step7: request search leads")
            if not request_id:
                print("❌ No request_id returned.")
                for item in company_bundle_for_leads:
                    item.status = "search failed"
                    item.process_status = "processed"
                    write_results_to_sheet(sheet, "unsuitable company", item, None)
                    if item.mode == "search_by_name":
                        is_marked, all_records = mark_status_one_row(worksheet, "search_by_name", item.company_name, "processed", all_records,mark_headers)
                db.commit()  
                company_bundle_for_leads = []
                continue

            check_search_data = wait_for_results(API_KEY, request_id, delay=20, max_retries=25)
            print("⏳... step8: waiting for search leads results")
            if check_search_data["status"] != "done":
                print("❌ Timed out waiting for result.")
                for item in company_bundle_for_leads:
                    item.status = "search failed"
                    item.process_status = "processed"
                    write_results_to_sheet(sheet, "unsuitable company", item, None)

                db.commit()
                company_bundle_for_leads = []
                continue

            lead_count = check_search_data.get("total_count", 0)
            print(f"---------------found lead: {lead_count}---------------")
            if not lead_count or lead_count <1:
                for item in company_bundle_for_leads:
                    item.status = "no leads found"
                    item.process_status = "processed"
                    write_results_to_sheet(sheet, "no leads", item, None)
                    if item.mode == "search_by_name":
                        is_marked, all_records = mark_status_one_row(worksheet, "search_by_name", item.company_name, "processed", all_records,mark_headers)
                    elif item.mode == "search_by_domain":
                        is_marked, all_records = mark_status_one_row(worksheet, "search_by_domain", item.domain, "processed", all_records,mark_headers)
                db.commit()
                company_bundle_for_leads = []
                continue

            leads_data = get_search_results(API_KEY, request_id)
            for lead in leads_data.get("data", []):
                lead_data = {
                    "first_name": lead.get("first_name", "-"),
                    "last_name": lead.get("last_name", "-"),
                    "job_title": lead.get("job_title", "-"),
                    "linkedin_url": lead.get("linkedin_url", "-"),
                    "location": lead.get("location", "-"),
                    "company_id": lead.get("company_id", "-"),
                    "email": "-",
                    "email_status": "-",
                    "last_activity": "-",
                    "process_status":"unprocessed"
                }
                temp_lead_data = ProcessLeads(entry_id=entry_id, **lead_data)
                db.add(temp_lead_data)
            db.commit()

            last_processed_item = None
            for company_item in company_bundle_for_leads:
                if entry.is_stopped:
                    print("🛑 Process {entry_id} has been stopped by the user.")
                    return
                if last_processed_item:
                    company_item.process_status = "processed"
                    if last_processed_item.mode == "search_by_name":
                        is_marked, all_records = mark_status_one_row(worksheet, "search_by_name", company_item.company_name, "processed", all_records,mark_headers)
                    elif last_processed_item.mode == "search_by_domain":
                        is_marked, all_records = mark_status_one_row(worksheet, "search_by_domain", company_item.domain, "processed", all_records,mark_headers)
                last_processed_item = company_item

                leads_data_for_company = db.query(ProcessLeads).filter_by(entry_id=entry_id, company_id=company_item.company_id, process_status="unprocessed")

                lpc_count = 0

                for lead_of_company in leads_data_for_company:
                    if entry.is_stopped:
                        print("🛑 Process {entry_id} has been stopped by the user.")
                        return
                    is_valid_title,is_valid_function,translated_level = level_match(lead_of_company.job_title, levels,functions)
                    
                    if translated_level:
                        lead_of_company.job_title = translated_level

                    if not is_valid_title:
                        lead_of_company.email_status = "h title(level)"
                        lead_of_company.process_status = "processed"
                        write_results_to_sheet(sheet, "h title", company_item, lead_of_company)
                        continue
                    if not is_valid_function:
                        lead_of_company.email_status = "h title(function)"
                        lead_of_company.process_status = "processed"
                        write_results_to_sheet(sheet, "h title", company_item, lead_of_company)
                        continue
                    if user_input_data_for_lead["keywords"]:
                        lowercase_list_of_keywords = [str(item).strip().lower() for item in user_input_data_for_lead["keywords"]]
                        compared_keywords = any(str(word).strip().lower() in str(lead_of_company.job_title).strip().lower() for word in lowercase_list_of_keywords)
                        if not compared_keywords:
                            lead_of_company.email_status = "h title(keywords)"
                            lead_of_company.process_status = "processed"
                            write_results_to_sheet(sheet, "h title", company_item, lead_of_company)
                            continue
                    
                    if user_input_data["company_geo"]:
                        if not city_in_country(lead_of_company.location, [company_item.HQ]):
                            lead_of_company.email_status = "h geo"
                            lead_of_company.process_status = "processed"
                            write_results_to_sheet(sheet, "h geo", company_item, lead_of_company)
                            continue
                    if "?" in lead_of_company.first_name or "?" in lead_of_company.last_name:
                        lead_of_company.email_status = "email not found"
                        lead_of_company.process_status = "processed"
                        write_results_to_sheet(sheet, "h email", company_item, lead_of_company)
                        continue

                    person_data_for_email_finder ={
                        "first_name": lead_of_company.first_name,
                        "last_name": lead_of_company.last_name,
                        "domain": company_item.domain,
                    }
                    find_email_response = find_email(person_data_for_email_finder)
                    is_valid_email = False
                    email_status = ""
                    email=""
                    if find_email_response and find_email_response.get("address") and find_email_response.get("address") != "email not found":
                        if check_suspicious_email(person_data_for_email_finder["first_name"], person_data_for_email_finder["last_name"], person_data_for_email_finder["domain"],str(find_email_response.get("address"))):
                            email = find_email_response.get("address")
                            verify_email_response = verify_email(API_KEY_VERIFY, email)
                            if verify_email_response.get("status") == "valid" :
                                email = email
                                email_status = verify_email_response.get("status")
                                is_valid_email = True
                        else:
                            print(f"--------------{find_email_response} -- SUSPICIOUS EMAIL")
                            
                    if not is_valid_email:
                        patterns = [
                                f"{person_data_for_email_finder["first_name"]}.{person_data_for_email_finder["last_name"]}@{person_data_for_email_finder["domain"]}",
                                f"{person_data_for_email_finder["first_name"][0]}.{person_data_for_email_finder["last_name"]}@{person_data_for_email_finder["domain"]}",
                                f"{person_data_for_email_finder["first_name"][0]}{person_data_for_email_finder["last_name"]}@{person_data_for_email_finder["domain"]}",
                            ]
                        for email_guess in patterns:
                            verify_email_response = verify_email(API_KEY_VERIFY, email_guess)
                            print(f"--------------{email_guess} -- VERIFY EMAIL RESPONSE: {verify_email_response}")
                            if verify_email_response.get("status") == "valid":
                                email = email_guess
                                email_status = verify_email_response.get("status")
                                print(f"--------------{email_guess} -- VALID EMAIL --: {email}")
                                is_valid_email = True
                                break
                        if verify_email_response.get("status")!="valid":
                            email_status = verify_email_response.get("status")
                            is_valid_email = False

                    email = email.lower()
                    if is_valid_email:
                            # Check email in sub list
                        if sup_emails:
                            if email in sup_emails:
                                
                                email_status = "sup email"
                                lead_of_company.email = email
                                lead_of_company.email_status = "sup email"
                                lead_of_company.process_status = "processed"
                                write_results_to_sheet(sheet, "h email", company_item, lead_of_company)
                                continue
                            else:
                                email_status = email_status
                        else:
                            email_status = email_status
                    
                    if email_status != "invalid" and email_status != "valid" and email_status != "accept_all" and email_status != "unknown":
                        email_status = "email not found"
                        lead_of_company.email_status = "email not found"
                        lead_of_company.process_status = "processed"
                        write_results_to_sheet(sheet, "h email", company_item, lead_of_company)
                        continue

                    if not email:
                        email_status = "email not found"
                        lead_of_company.email_status = "email not found"
                        lead_of_company.process_status = "processed"
                        write_results_to_sheet(sheet, "h email", company_item, lead_of_company)
                        continue
                    if email_status != "valid":
                        lead_of_company.email = email
                        lead_of_company.email_status = email_status
                        lead_of_company.process_status = "processed"
                        write_results_to_sheet(sheet, "h email", company_item, lead_of_company)
                        continue

                    lead_of_company.email = email
                    lead_of_company.email_status = email_status
                    last_activity = "-"
                    if not lead_of_company.linkedin_url or lead_of_company.linkedin_url == "-":
                        lead_of_company.last_activity = "-"
                        lead_of_company.email_status = "suspicious lead"
                        lead_of_company.process_status = "processed"
                        write_results_to_sheet(sheet, "h email", company_item, lead_of_company)
                        continue

                    profile_activity = get_profile_activity(lead_of_company.linkedin_url)
                    if profile_activity == "No more credits for profile API" or profile_activity == "Subscription is suspended":
                        entry.status = "Failed"
                        entry.is_stopped = True
                        entry.error_message = "No more credits for profile API or Subscription is suspended"
                        db.commit()

                        print(f"❌ ProcessEntry with id {entry_id} not found.")
                        raise Exception("No more credits for profile API or Subscription is suspended")

                    last_activity = profile_activity.get("recent_activity_time", "-")
                    if not last_activity or last_activity == "-":
                        lead_of_company.last_activity = "-"
                        lead_of_company.process_status = "processed"
                        write_results_to_sheet(sheet, "h activity", company_item, lead_of_company)
                        continue
                    if "yr" in str(last_activity).strip().lower():
                        lead_of_company.process_status = "processed"
                        lead_of_company.last_activity = last_activity
                        write_results_to_sheet(sheet, "h activity", company_item, lead_of_company)
                        continue

                    if lpc_count < int(user_input_data['lpc']):
                        lpc_count = lpc_count + 1
                        lead_of_company.last_activity = last_activity
                        lead_of_company.process_status = "result"
                        write_results_to_sheet(sheet, "result", company_item, lead_of_company)
                    else:
                        lpc_count = lpc_count + 1
                        lead_of_company.last_activity = last_activity
                        lead_of_company.process_status = "lpc"
                        write_results_to_sheet(sheet, "lpc", company_item, lead_of_company)
                    if db.query(ProcessLeads).filter_by(entry_id=entry_id,process_status="result").count() >= int(goal):
                        entry.error_message = ""
                        entry.status = "Done"
                        db.commit()
                        if company_item.mode == "search_by_name":
                            is_marked, all_records = mark_status_one_row(worksheet, "search_by_name", company_item.company_name, "processed", all_records,mark_headers)
                        elif company_item.mode == "search_by_domain":
                            is_marked, all_records = mark_status_one_row(worksheet, "search_by_domain", company_item.domain, "processed", all_records,mark_headers)
                        
                        return
                if company_item.mode == "search_by_name":
                    is_marked, all_records = mark_status_one_row(worksheet, "search_by_name", company_item.company_name, "processed", all_records,mark_headers)
                elif company_item.mode == "search_by_domain":
                    is_marked, all_records = mark_status_one_row(worksheet, "search_by_domain", company_item.domain, "processed", all_records,mark_headers)
                
            company_bundle_for_leads = []
            if last_processed_item:
                last_processed_item.process_status = "processed"
                db.refresh(last_processed_item)
                if last_processed_item.mode == "search_by_name":
                    is_marked, all_records = mark_status_one_row(worksheet, "search_by_name", company_item.company_name, "processed", all_records,mark_headers)
                elif last_processed_item.mode == "search_by_domain":
                    is_marked, all_records = mark_status_one_row(worksheet, "search_by_domain", company_item.domain, "processed", all_records,mark_headers)
        

        while company_bundle_for_leads:
            
            request_data_to_search_leads = {
                "current_company_ids": [item.company_id for item in company_bundle_for_leads],
                "title_keywords": temp_key_words[:20],
                "functions": user_input_data_for_lead["functions"],
                "geo_codes": user_input_data_for_lead["geo_codes"][:10],
                "title_keywords_exclude": user_input_data["exclude_keywords"],
                "limit": len(company_bundle_for_leads) * 2 * int(user_input_data_for_lead["lpc"])
            }

            request_id = search_leads(API_KEY, request_data_to_search_leads)
            print("✅step7: request search leads")
            if not request_id:
                print("❌ No request_id returned.")
                for item in company_bundle_for_leads:
                    item.status = "search failed"
                    item.process_status = "processed"
                    write_results_to_sheet(sheet, "unsuitable company", item, None)
                    if item.mode == "search_by_name":
                        is_marked, all_records = mark_status_one_row(worksheet, "search_by_name", item.company_name, "processed", all_records,mark_headers)
                db.commit()  
                company_bundle_for_leads = []
                continue

            check_search_data = wait_for_results(API_KEY, request_id, delay=20, max_retries=25)
            print("⏳... step8: waiting for search leads results")
            if check_search_data["status"] != "done":
                print("❌ Timed out waiting for result.")
                for item in company_bundle_for_leads:
                    item.status = "search failed"
                    item.process_status = "processed"
                    write_results_to_sheet(sheet, "unsuitable company", item, None)

                db.commit()
                company_bundle_for_leads = []
                continue

            lead_count = check_search_data.get("total_count", 0)
            print(f"---------------found lead: {lead_count}---------------")
            if not lead_count or lead_count <1:
                for item in company_bundle_for_leads:
                    item.status = "no leads found"
                    item.process_status = "processed"
                    write_results_to_sheet(sheet, "no leads", item, None)
                    if item.mode == "search_by_name":
                        is_marked, all_records = mark_status_one_row(worksheet, "search_by_name", item.company_name, "processed", all_records,mark_headers)
                    elif item.mode == "search_by_domain":
                        is_marked, all_records = mark_status_one_row(worksheet, "search_by_domain", item.domain, "processed", all_records,mark_headers)
                db.commit()
                company_bundle_for_leads = []
                continue

            leads_data = get_search_results(API_KEY, request_id)
            for lead in leads_data.get("data", []):
                lead_data = {
                    "first_name": lead.get("first_name", "-"),
                    "last_name": lead.get("last_name", "-"),
                    "job_title": lead.get("job_title", "-"),
                    "linkedin_url": lead.get("linkedin_url", "-"),
                    "location": lead.get("location", "-"),
                    "company_id": lead.get("company_id", "-"),
                    "email": "-",
                    "email_status": "-",
                    "last_activity": "-",
                    "process_status":"unprocessed"
                }
                temp_lead_data = ProcessLeads(entry_id=entry_id, **lead_data)
                db.add(temp_lead_data)
            db.commit()

            last_processed_item = None
            for company_item in company_bundle_for_leads:
                if entry.is_stopped:
                    print("🛑 Process {entry_id} has been stopped by the user.")
                    return
                if last_processed_item:
                    company_item.process_status = "processed"
                    if last_processed_item.mode == "search_by_name":
                        is_marked, all_records = mark_status_one_row(worksheet, "search_by_name", company_item.company_name, "processed", all_records,mark_headers)
                    elif last_processed_item.mode == "search_by_domain":
                        is_marked, all_records = mark_status_one_row(worksheet, "search_by_domain", company_item.domain, "processed", all_records,mark_headers)
                last_processed_item = company_item

                leads_data_for_company = db.query(ProcessLeads).filter_by(entry_id=entry_id, company_id=company_item.company_id, process_status="unprocessed")

                lpc_count = 0

                for lead_of_company in leads_data_for_company:
                    if entry.is_stopped:
                        print("🛑 Process {entry_id} has been stopped by the user.")
                        return
                    is_valid_title, is_valid_function, translated_level = level_match(lead_of_company.job_title, levels, functions)
                    
                    if translated_level:
                        lead_of_company.job_title = translated_level

                    if not is_valid_title:
                        lead_of_company.email_status = "h title(level)"
                        lead_of_company.process_status = "processed"
                        write_results_to_sheet(sheet, "h title", company_item, lead_of_company)
                        continue
                    if not is_valid_function:
                        lead_of_company.email_status = "h title(function)"
                        lead_of_company.process_status = "processed"
                        write_results_to_sheet(sheet, "h title", company_item, lead_of_company)
                        continue
                    if user_input_data_for_lead["keywords"]:
                        lowercase_list_of_keywords = [str(item).strip().lower() for item in user_input_data_for_lead["keywords"]]
                        compared_keywords = any(str(word).strip().lower() in str(lead_of_company.job_title).strip().lower() for word in lowercase_list_of_keywords)
                        if not compared_keywords:
                            lead_of_company.email_status = "h title(keywords)"
                            lead_of_company.process_status = "processed"
                            write_results_to_sheet(sheet, "h title", company_item, lead_of_company)
                            continue
                    
                    if user_input_data["company_geo"]:
                        if not city_in_country(lead_of_company.location, [company_item.HQ]):
                            lead_of_company.email_status = "h geo"
                            lead_of_company.process_status = "processed"
                            write_results_to_sheet(sheet, "h geo", company_item, lead_of_company)
                            continue
                    if "?" in lead_of_company.first_name or "?" in lead_of_company.last_name:
                        lead_of_company.email_status = "email not found"
                        lead_of_company.process_status = "processed"
                        write_results_to_sheet(sheet, "h email", company_item, lead_of_company)
                        continue

                    person_data_for_email_finder ={
                        "first_name": lead_of_company.first_name,
                        "last_name": lead_of_company.last_name,
                        "domain": company_item.domain,
                    }
                    find_email_response = find_email(person_data_for_email_finder)
                    is_valid_email = False
                    email_status = ""
                    email=""
                    if find_email_response and find_email_response.get("address") and find_email_response.get("address") != "email not found":
                        if check_suspicious_email(person_data_for_email_finder["first_name"], person_data_for_email_finder["last_name"], person_data_for_email_finder["domain"],str(find_email_response.get("address"))):
                            email = find_email_response.get("address")
                            verify_email_response = verify_email(API_KEY_VERIFY, email)
                            if verify_email_response.get("status") == "valid" :
                                email = email
                                email_status = verify_email_response.get("status")
                                is_valid_email = True
                        else:
                            print(f"--------------{find_email_response} -- SUSPICIOUS EMAIL")
                            
                    if not is_valid_email:
                        patterns = [
                                f"{person_data_for_email_finder["first_name"]}.{person_data_for_email_finder["last_name"]}@{person_data_for_email_finder["domain"]}",
                                f"{person_data_for_email_finder["first_name"][0]}.{person_data_for_email_finder["last_name"]}@{person_data_for_email_finder["domain"]}",
                                f"{person_data_for_email_finder["first_name"][0]}{person_data_for_email_finder["last_name"]}@{person_data_for_email_finder["domain"]}",
                            ]
                        for email_guess in patterns:
                            verify_email_response = verify_email(API_KEY_VERIFY, email_guess)
                            print(f"--------------{email_guess} -- VERIFY EMAIL RESPONSE: {verify_email_response}")
                            if verify_email_response.get("status") == "valid":
                                email = email_guess
                                email_status = verify_email_response.get("status")
                                print(f"--------------{email_guess} -- VALID EMAIL --: {email}")
                                is_valid_email = True
                                break
                        if verify_email_response.get("status")!="valid":
                            email_status = verify_email_response.get("status")
                            is_valid_email = False

                    email = email.lower()
                    if is_valid_email:
                            # Check email in sub list
                        if sup_emails:
                            if email in sup_emails:
                                
                                email_status = "sup email"
                                lead_of_company.email = email
                                lead_of_company.email_status = "sup email"
                                lead_of_company.process_status = "processed"
                                write_results_to_sheet(sheet, "h email", company_item, lead_of_company)
                                continue
                            else:
                                email_status = email_status
                        else:
                            email_status = email_status
                    
                    if email_status != "invalid" and email_status != "valid" and email_status != "accept_all" and email_status != "unknown":
                        email_status = "email not found"
                        lead_of_company.email_status = "email not found"
                        lead_of_company.process_status = "processed"
                        write_results_to_sheet(sheet, "h email", company_item, lead_of_company)
                        continue

                    if not email:
                        email_status = "email not found"
                        lead_of_company.email_status = "email not found"
                        lead_of_company.process_status = "processed"
                        write_results_to_sheet(sheet, "h email", company_item, lead_of_company)
                        continue
                    if email_status != "valid":
                        lead_of_company.email = email
                        lead_of_company.email_status = email_status
                        lead_of_company.process_status = "processed"
                        write_results_to_sheet(sheet, "h email", company_item, lead_of_company)
                        continue

                    lead_of_company.email = email
                    lead_of_company.email_status = email_status
                    last_activity = "-"
                    if not lead_of_company.linkedin_url or lead_of_company.linkedin_url == "-":
                        lead_of_company.last_activity = "-"
                        lead_of_company.email_status = "suspicious lead"
                        lead_of_company.process_status = "processed"
                        write_results_to_sheet(sheet, "h email", company_item, lead_of_company)
                        continue

                    profile_activity = get_profile_activity(lead_of_company.linkedin_url)
                    if profile_activity == "No more credits for profile API" or profile_activity == "Subscription is suspended":
                        entry.status = "Failed"
                        entry.is_stopped = True
                        entry.error_message = "No more credits for profile API or Subscription is suspended"
                        db.commit()

                        print(f"❌ ProcessEntry with id {entry_id} not found.")
                        raise Exception("No more credits for profile API or Subscription is suspended")

                    last_activity = profile_activity.get("recent_activity_time", "-")
                    if not last_activity or last_activity == "-":
                        lead_of_company.last_activity = "-"
                        lead_of_company.process_status = "processed"
                        write_results_to_sheet(sheet, "h activity", company_item, lead_of_company)
                        continue
                    if "yr" in str(last_activity).strip().lower():
                        lead_of_company.process_status = "processed"
                        lead_of_company.last_activity = last_activity
                        write_results_to_sheet(sheet, "h activity", company_item, lead_of_company)
                        continue

                    if lpc_count < int(user_input_data['lpc']):
                        lpc_count = lpc_count + 1
                        lead_of_company.last_activity = last_activity
                        lead_of_company.process_status = "result"
                        write_results_to_sheet(sheet, "result", company_item, lead_of_company)
                    else:
                        lpc_count = lpc_count + 1
                        lead_of_company.last_activity = last_activity
                        lead_of_company.process_status = "lpc"
                        write_results_to_sheet(sheet, "lpc", company_item, lead_of_company)
                    if db.query(ProcessLeads).filter_by(entry_id=entry_id,process_status="result").count() >= int(goal):
                        entry.error_message = ""
                        entry.status = "Done"
                        db.commit()
                        if company_item.mode == "search_by_name":
                            is_marked, all_records = mark_status_one_row(worksheet, "search_by_name", company_item.company_name, "processed", all_records,mark_headers)
                        elif company_item.mode == "search_by_domain":
                            is_marked, all_records = mark_status_one_row(worksheet, "search_by_domain", company_item.domain, "processed", all_records,mark_headers)
                        
                        return
                if company_item.mode == "search_by_name":
                    is_marked, all_records = mark_status_one_row(worksheet, "search_by_name", company_item.company_name, "processed", all_records,mark_headers)
                elif company_item.mode == "search_by_domain":
                    is_marked, all_records = mark_status_one_row(worksheet, "search_by_domain", company_item.domain, "processed", all_records,mark_headers)
                
            company_bundle_for_leads = []
            if last_processed_item:
                last_processed_item.process_status = "processed"
                db.refresh(last_processed_item)
                if last_processed_item.mode == "search_by_name":
                    is_marked, all_records = mark_status_one_row(worksheet, "search_by_name", company_item.company_name, "processed", all_records,mark_headers)
                elif last_processed_item.mode == "search_by_domain":
                    is_marked, all_records = mark_status_one_row(worksheet, "search_by_domain", company_item.domain, "processed", all_records,mark_headers)
        entry.status = "Done"
        entry.error_message = ""
        db.commit()
        db.refresh(entry)
    except Exception as e:
        temp_entry = db.query(ProcessEntry).filter_by(id=entry_id).first()
        temp_entry.status = "Failed"
        temp_entry.is_stopped = True
        temp_entry.error_message = str(e)
        db.commit()
        db.refresh(temp_entry)
        print(f"❌ Error in process {entry_id}: {e}")
        return Exception(str(e))
    finally:
        db.close()