from fixed_data.countries_code import country_codes
import json
from fixed_data.industries import find_matching_industry
from api_calls import get_search_results_by_serper
from rapidfuzz import fuzz, process
import re
from openai_service.test_openai import match_company


def company_best_link(company_name, links):
    """
    Find best matched linkedin link for company.
    """
    def extract_slug(url):
        match = re.search(r"/company/([^/?]+)", url)
        return str(match.group(1)).strip().lower() if match else None

    slugs = [extract_slug(url) for url in links]
    best_match, score, index = process.extractOne(
        str(company_name).strip().lower(),
        slugs,
        scorer=fuzz.partial_ratio
    )
    return {
        "company": company_name,
        "url": links[index]
    }


def get_country_code(country_name: str) -> str:
    """
    Return the 2-letter code for a given country name.
    """
    return country_codes.get(country_name.strip(), "us")


def extract_employee_range(text: str) -> str:
    """
    Extract employee range (e.g., '1-10', '11-50', '100+') from a given text.
    """
    match = re.search(r'\b\d{1,3}(?:-\d{1,3}|\+)\b', text)
    return match.group(0) if match else "-"


def extract_company_info(text):
    """
    Extract company industry and size (from both 'company size:' and 'employs ...' patterns).
    Removes commas from size but keeps '+'.
    """
    info = {}

    # --- Extract industry ---
    industry = re.search(r"industry:\s*([^;.\n]+)", text, re.IGNORECASE)
    info["industry"] = industry.group(1).strip() if industry else None

    # --- Extract company size (2 possible patterns) ---
    size = re.search(r"company size:\s*([^;.\n]+)", text, re.IGNORECASE)

    if not size:
        size = re.search(
            r"employs\s+(?:about|approximately)?\s*([\d,]+)\+?\s*(?:people|employees)?",
            text,
            flags=re.IGNORECASE
        )

    info["company_size"] = size.group(1).strip() if size else "-"

    # --- Clean up company size ---
    if info["company_size"]:
        # Remove the word 'employees' but keep '+', remove commas
        info["company_size"] = re.sub(
            r"employees?$", "", info["company_size"], flags=re.IGNORECASE
        )
        info["company_size"] = info["company_size"].replace(",", "").strip()

    return info


def title_case_except_and(text):
    if not text:
        return text
    return " ".join(
        w if w == "and" else w.capitalize()
        for w in str(text).strip().lower().split()
    )
def get_company_info_from_name(company_name, country_name):
    try:
        collected_data = {
                "status": "company not found in linkedin",
                "industry": None,  
                "subindustry": None,          
                "employees": None,
                "link": None,
                "company": company_name
            }
        country_code = get_country_code(country_name)    
        response = get_search_results_by_serper(company_name, location=country_code)
        response_data = json.loads(response)            
    except Exception as e:
        print(f"Error fetching search results for {company_name}: {e}")
        return collected_data
    if "organic" in response_data:
        best_match = None
        try:
            best_match = match_company(company_name, response_data["organic"])
            print(f"Best match for {company_name}: {best_match}")
            if best_match.get("matched_company"):
                company_info = best_match["matched_company"]
                formatted_subindustry = title_case_except_and(company_info["industry"])
                matched_industry = find_matching_industry(formatted_subindustry)
                industries = matched_industry if matched_industry != "Unknown" else company_info["industry"]
                subindustry = formatted_subindustry if company_info["industry"] != "Unknown" else formatted_subindustry
                collected_data = {
                    "status":"",
                    "industry": industries,  
                    "subindustry": subindustry,          
                    "employees": company_info["company_size"],
                    "link": company_info["link"],
                    "HQ": company_info["headquarters"],
                    "company": company_name
                }
                print(f"search by company name: {company_name}----{collected_data["link"]}")
                return collected_data
            else:
                collected_data = {
                    "status": "company not found in linkedin",
                    "industry": None,  
                    "subindustry": None,          
                    "employees": None,
                    "link": None,
                    "headquarters": None,
                    "company": company_name
                }
                print(f"search by company name: {company_name}---{collected_data["status"]}")
            return collected_data
        except Exception as e:
            print(f"Error in matching company for {company_name}: {e}")
            collected_data = {
                    "status": "company not found in linkedin",
                    "industry": None,  
                    "subindustry": None,          
                    "employees": None,
                    "link": None,
                    "headquarters": None,
                    "company": company_name
                }
            return collected_data

