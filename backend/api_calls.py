import requests
import time
import re
from dotenv import load_dotenv
import os
import json
import unicodedata

# Load .env variables
load_dotenv()

# 🔐 ENV VARS
NINJA_API_KEY = os.getenv("EMAIL_VERIFY_NINJA_KEY")
EMAIL_FINDER_KEY = os.getenv("EMAIL_FINDER_KEY")
FIND_AND_VALIDATE_EMAIL_KEY = os.getenv("EMAIL_FINDER_AND_VALIDATE_KEY")
GOOGLE_SEARCH_API_KEY = os.getenv("GOOGLE_SEARCH_API_KEY")
DETECT_ACTIVITY_API_KEY = os.getenv("DETECT_ACTIVITY_API_KEY")


class ApiError(Exception):
    pass


def get_company_by_domain(rapidapi_key, domain, depth=1):
    """
    Get company info from API using company domain.
    """
    url = "https://web-scraping-api2.p.rapidapi.com/get-company-by-domain"
    querystring = {'domain': domain}
    headers = {
        'x-rapidapi-key': rapidapi_key,
        'x-rapidapi-host': 'web-scraping-api2.p.rapidapi.com'
    }

    try:
        response = requests.get(url, headers=headers, params=querystring)
               
        if response.status_code == 429:
            return "No more credits for domain API"
        if response.status_code == 403:
            return "Subscription is suspended"
        if response.status_code == 200:
            return response.json().get('data', {})
        else:
            print(f"Domain API request failed: {response.status_code} {response.text}", flush=True)
            return {}
    except Exception as e:
        print(f"Error fetching company data by domain: {e} - retrying...", flush=True)
        time.sleep(1)
        if depth <= 3:
            return get_company_by_domain(rapidapi_key, domain, depth+1)
        else:
            return {}


def get_company_by_url(rapidapi_key, linkedin_url, depth=1):
    """
    Get company info from API using company domain.
    """
    url = "https://web-scraping-api2.p.rapidapi.com/get-company-by-url"
    querystring = {'linkedin_url': linkedin_url}
    headers = {
        'x-rapidapi-key': rapidapi_key,
        'x-rapidapi-host': 'web-scraping-api2.p.rapidapi.com'
    }

    try:
        response = requests.get(url, headers=headers, params=querystring)
               
        if response.status_code == 429:
            return "No more credits for domain API"
        if response.status_code == 403:
            return "Subscription is suspended"
        if response.status_code == 200:
            return response.json().get('data', {})
        else:
            print(f"URL API request failed: {response.status_code} {response.text}", flush=True)
            return {}
    except Exception as e:

        print(f"Error fetching company data by url: {e} - retrying...", flush=True)
        time.sleep(1)
        if depth <= 3:
            return get_company_by_url(rapidapi_key, linkedin_url, depth+1)
        else:
            return {}
        

def search_leads(rapidapi_key, payload, depth=1):

    url = "https://web-scraping-api2.p.rapidapi.com/search-leads"

    headers = {
        "x-rapidapi-key": rapidapi_key,
        "x-rapidapi-host": "web-scraping-api2.p.rapidapi.com",
        "Content-Type": "application/json"
    }

    try:
        response = requests.post(url, json=payload, headers=headers)
        
        if response.status_code == 500 or response.status_code == 502:
            response = requests.post(url, json=payload, headers=headers)
        if response.status_code == 429:
            print(response.status_code, response.text, flush=True)
            raise ApiError("No request id for API")
        if response.status_code == 200:
            return response.json().get('request_id', {})
        else:
            print(f"Get request id API request failed: {response.status_code} {response.text}", flush=True)
            return {}
    except Exception as e:
        time.sleep(1)
        print(f"Error fetching request id: {e} - retrying...", flush=True)
        if depth <= 5:
            return search_leads(rapidapi_key, payload, depth+1)
        else:
            return {}



def check_search_status(rapidapi_key, request_id, depth=1):

    url = "https://web-scraping-api2.p.rapidapi.com/check-search-status"

    querystring = {"request_id": request_id}

    headers = { 
        "x-rapidapi-key": rapidapi_key,
        "x-rapidapi-host": "web-scraping-api2.p.rapidapi.com"
    }

    try:
        response = requests.get(url, headers=headers, params=querystring)
        if response.status_code == 429:
            print(response.status_code, response.text, flush=True)
            raise ApiError("No request id for API")
        if response.status_code == 200:
            return response.json()
            # return response.json().get('request_id', {})
        else:
            print(f"Get request id API request failed: {response.status_code} {response.text}", flush=True)
            return {}
    except Exception as e:
        time.sleep(1)
        print(f"Error fetching request id: {e} - retrying...", flush=True)
        if depth <= 3:
            return check_search_status(rapidapi_key, request_id, depth+1)
        else:
            return {}
        
    

def wait_for_results(rapidapi_key, request_id, delay, max_retries, depth=1):

    for attempt in range(max_retries):
        status_response = check_search_status(rapidapi_key, request_id)

        status = status_response.get("status")
        print(f"Attempt {attempt + 1}: Status = {status}", flush=True)

        if status == "done":
            print("✅ Search completed.")
            return status_response
        elif status == "failed":
            raise Exception("❌ Search failed.")
        elif status == "pending" or status == "processing":
            # print(f"⏳ Processing. Waiting {delay}s before next check...", flush=True)
            time.sleep(delay)
        else:
            print(f"⚠️ Unexpected status: {status}")
            break

    timeout_result = {
        "status": "Search did not complete in time." 
    }

    return timeout_result


def get_search_results(rapidapi_key, request_id, depth=1):

    url = "https://web-scraping-api2.p.rapidapi.com/get-search-results"

    querystring = {"request_id": request_id,"page": "1"}

    headers = { 
        "x-rapidapi-key": rapidapi_key,
        "x-rapidapi-host": "web-scraping-api2.p.rapidapi.com"
    }

    try:
        response = requests.get(url, headers=headers, params=querystring)
        if response.status_code == 429:
            print(response.status_code, response.text, flush=True)
            raise ApiError("No results for API")
        if response.status_code == 200:
            return response.json()
            # return response.json().get('request_id', {})
        else:
            print(f"Get request id API request failed: {response.status_code} {response.text}", flush=True)
            return {}
    except Exception as e:
        print(f"Error fetching request id: {e} - retrying...", flush=True)
        time.sleep(1)
        if depth <= 3:
            return get_search_results(rapidapi_key, request_id, depth+1)
        else:
            return {}
    


def find_email(person_data, depth=1):
    """
    Safely find email for a lead using the RapidAPI Email Finder service.
    Handles invalid responses, timeouts, and inconsistent API structures.
    """

    url = "https://email-finder7.p.rapidapi.com/email-address/find-one/"
#################
###-------------auto change on the most closest simple english letter---------------
################
    first_name = person_data.get("first_name", "").strip()
    first_name = unicodedata.normalize('NFKD', first_name)
    first_name = first_name.encode('ascii', 'ignore').decode('utf-8')  

    last_name = person_data.get("last_name", "").strip()
    last_name = unicodedata.normalize('NFKD', last_name)
    last_name = last_name.encode('ascii', 'ignore').decode('utf-8')

    domain = person_data.get("domain", "").strip()

    # --- Clean name and domain ---
    suffixes = [
        "CPA", "MD", "PhD", "JD", "RN", "CEO", "CFO", "COO", "CTO", "PMP",
        "CFA", "CFE", "CFI", "CISA", "CMA", "CSM", "Esq.", "DDS", "DO", "DVM",
        "MBA", "BSc", "MSc", "Eng.", "LLM", "ACCA", "CA", "NP", "PA", "RPh",
        "CRC", "CHRP", "MCSE", "AWS", "GCP", "CISSP","MBA",
        "MBA", "EMBA", "AMP", "MIM", "MSML", "MPA", "MPP", "DBA", "PhD", "MAcc",
"MSF", "MFE", "MSBA", "MFin", "MSCS", "MSE", "MIS", "MSIS", "JD", "LLM",
"JSD", "CPA", "CA", "ACCA", "CMA", "CGMA", "CFA", "FRM", "CAIA", "CFP",
"CIMA", "CBV", "ABV", "CVA", "CFE", "CEBS", "CCP", "CBP", "GRP", "SHRM-CP",
"SHRM-SCP", "PHR", "SPHR", "GPHR", "PMP", "PMI-ACP", "PMI-RMP", "PMI-SP", "CAPM", "CSM",
"CSPO", "SAFe SPC", "SA", "CSSGB", "CSSBB", "CMBB", "CLSSBB", "LSSBB", "LSSGB", "CQE",
"CQIA", "CISSP", "CISM", "CISA", "CCSP", "CEH", "A+", "CySA+", "PenTest+", "AWS-CP",
"AWS", "MCSA", "MCSE", "Azure Architect", "GCP-ACE", "PDE", "PCA", "CCNA", "CCNP", "CCIE",
"CSCP", "CPIM", "CLTD", "CPSM", "PCC", "ACC", "MCC", "CPCC", "CPC", "CPCU",
"ARM", "AINS", "RPLU", "MD", "DO", "RN", "NP", "PA-C", "DNP", "PharmD",
"PE", "P.Eng", "CEng", "LEED AP", "Esq.", "CCEP", "CRCM", "CAMS", "CCIM", "CPM",
"REALTOR®", "SIOR", "CSMP", "PCM", "CCXP", "MIAM", "C.Med", "Q.Med", "CArb", "FRSA",
    ]
    suffixes = set(suffixes)
    suffix_pattern = r'(\s*,\s*|\s+)?(' + '|'.join(r'\b' + re.escape(s) + r'\b' for s in suffixes) + r')(\s*,\s*|\s+)?'

    domain = re.sub(r'^(https?://)?(www\.)?', '', domain).rstrip('/')

    if first_name and not re.fullmatch(r'\b(' + '|'.join(re.escape(s) for s in suffixes) + r')\b', first_name, flags=re.IGNORECASE):
        first_name = re.sub(suffix_pattern, '', first_name, flags=re.IGNORECASE).strip()
    if last_name and not re.fullmatch(r'\b(' + '|'.join(re.escape(s) for s in suffixes) + r')\b', last_name, flags=re.IGNORECASE):
        last_name = re.sub(suffix_pattern, '', last_name, flags=re.IGNORECASE).strip()

    payload = {
        "personFirstName": first_name,
        "personLastName": last_name,
        "domain": domain
    }

    headers = {
        "x-rapidapi-key": EMAIL_FINDER_KEY,
        "x-rapidapi-host": "email-finder7.p.rapidapi.com"
    }

    try:
        response = requests.get(url, headers=headers, params=payload, timeout=10)
        # print(f"🌐 Response status: {response.status_code}")

        # --- Handle known HTTP errors ---
        if response.status_code == 429:
            print("❌ Too Many Requests (429)")
            response = requests.get(url, headers=headers, params=payload, timeout=10)

        if response.status_code == 522:
            print("❌ Server error (522)")
            response = requests.get(url, headers=headers, params=payload, timeout=10)

        # --- Only parse JSON if 200 ---
        if response.status_code == 200:
            try:
                json_response = response.json()
            except ValueError:
                print("❌ Invalid JSON in response")
                return None

            # print(f"📩 JSON response: {json_response}")

            # Handle all safe cases
            if not isinstance(json_response, dict):
                # print("⚠️ Unexpected JSON format")
                return None

            payload = json_response.get("payload", {})
            if not isinstance(payload, dict):
                # print("⚠️ Invalid 'payload' structure")
                return None

            data = payload.get("data")
            if not data:
                # print("⚠️ Empty or missing data in response")
                return None

            return data  

        # print(f"⚠️ Unexpected status code: {response.status_code}")
        return None

    except requests.Timeout:
        print("⏰ Request timed out - retrying...")
        time.sleep(1)
        if depth <= 5:
            return find_email(person_data, depth+1)
        else:
            return {}

    except requests.RequestException as e:
        print(f"🌐 Request failed: {e} - retrying...")
        time.sleep(1)
        if depth <= 5:
            return find_email(person_data, depth+1)
        else:
            return {}


def verify_email(rapidapi_key, email, depth=1):
    
    url = "https://validect-email-verification-v1.p.rapidapi.com/v1/verify"

    querystring = {"email": email}
    headers = { 
        "x-rapidapi-key": rapidapi_key,
        "x-rapidapi-host": "validect-email-verification-v1.p.rapidapi.com"
    }

    try:
        response = requests.get(url, headers=headers, params=querystring)
        if response.status_code == 429:
            print(response.status_code, response.text, flush=True)
            raise ApiError("No results for API")
        if response.status_code == 200:
            return response.json()
            # return response.json().get('request_id', {})
        else:
            print(f"Get request id API request failed: {response.status_code} {response.text}", flush=True)
            return {}
    except Exception as e:
        print(f"Error fetching request id: {e} - retrying...", flush=True)
        time.sleep(1)
        if depth <= 5:
            return verify_email(rapidapi_key, email, depth+1)
        else:
            return {}
    

def get_revenue(company, depth=1):
    """
    Get revenue of company via google search (scrape from zoominfo.com/).
    """
    headers = {"X-API-KEY": GOOGLE_SEARCH_API_KEY, "Content-Type": "application/json"}

    query = f"site:zoominfo.com/c '{company}' revenue"

    try:
        print(f"⏳ fetching revenue for {company} from serper.dev", flush=True)

        res = requests.post(
            "https://google.serper.dev/search",
            headers=headers,
            json={"q": query},
            timeout=10
        )

        try:
            data = res.json()
        except ValueError:
            print("Error decoding JSON from Serper.dev", flush=True)
            return None, None



        if "organic" not in data:
            return None, None

        for item in data["organic"]:
            snippet = item.get("snippet", "")

            # Match "revenue <5M", "revenue < $5 million", or "revenue less than $5M"
            less_match = re.search(
                r"revenue[^$0-9<]{0,10}(?:<|less\s+than)\s*(\$?\s*[0-9,.]+(?:\s?(?:million|billion|trillion|m|bn|b))?)",
                snippet,
                re.I
            )
            if less_match:
                value = less_match.group(1).strip()
                return f"less {value}", item.get("link")

            # Normal case like "revenue $5 million"
            match = re.search(
                r"revenue[^$0-9]{0,10}(\$\s*[0-9,.]+(?:\s?(?:million|billion|trillion|m|bn|b))?)",
                snippet,
                re.I
            )
            if match:
                return match.group(1).strip(), item.get("link")

        return None, None
    except Exception as e:
        print(f"Error fetching revenue data: {e} - retrying...", flush=True)
        time.sleep(1)
        if depth <= 3:
            return get_revenue(company, depth+1)
        else:
            return None, None


def get_profile_activity(linkedin_url, depth=1):
    """
    Get profile activity from API using url.
    """
    url = "https://web-scraping-api2.p.rapidapi.com/get-profile-recent-activity-time"
    
    querystring = {
        'linkedin_url': linkedin_url
    }
    
    headers = {
        'x-rapidapi-key': DETECT_ACTIVITY_API_KEY,
        "X-RapidAPI-Host": "web-scraping-api2.p.rapidapi.com"
    }

    try:
        print(f"⏳ getting email activity ")
        response = requests.get(url, headers=headers, params=querystring)
        
        if response.status_code == 429:
            return "No more credits for domain API"
        if response.status_code == 403:
            return "Subscription is suspended"
        if response.status_code == 200:
            return response.json().get('data', {})
        else:
            print(f"Activity API request failed: {response.status_code} {response.text}", flush=True)
            return {}
    except Exception as e:
        print(f"Error fetching company data by domain: {e} - retrying...", flush=True)
        time.sleep(1)
        if depth <= 3:
            return get_profile_activity(linkedin_url, depth+1)
        else:
            return {}


def get_search_results_by_serper(company_name, location="us", depth=1):

    print(f"⏳ searching {company_name} from serper.dev")

    url = "https://google.serper.dev/search"

    payload = json.dumps({
        "q": f"(site:linkedin.com/company OR site:linkedin.com/school OR site:linkedin.com/showcase) '{company_name}'",
        "gl": location,
        })
    headers = {
        'X-API-KEY': GOOGLE_SEARCH_API_KEY,
        'Content-Type': 'application/json'
    }
    try:
        response = requests.request("POST", url, headers=headers, data=payload)

        if response.status_code == 429:
            print("❌ 429 Too Many Requests from Serper.dev - retrying...")
            time.sleep(1)
            if depth <= 3:
                return get_search_results_by_serper(company_name, location, depth+1)
            else:
                return {}

        if response.status_code == 500 or response.status_code == 502:
            print("⚠️ Serper.dev server error, retrying...")
            if depth <= 3:
                return get_search_results_by_serper(company_name, location, depth+1)
            else:
                return {}
        return response.text
    except Exception as e:
        print(f"Error fetching search results: {e} - retrying...", flush=True)
        time.sleep(1)
        if depth <= 3:
            return get_search_results_by_serper(company_name, location, depth+1)
        else:
            return {}


def get_company_domain(api_key, linkedin_url, depth=1):
    """
    Get company domain using linkedin url.
    """
    url = "https://web-scraping-api2.p.rapidapi.com/get-company-by-url"
    
    querystring = {
        'linkedin_url': linkedin_url
    }
    
    headers = {
        "x-rapidapi-key": api_key,
        "x-rapidapi-host": "web-scraping-api2.p.rapidapi.com"
    }

    try:
        response = requests.get(url, headers=headers, params=querystring)
        
        if response.status_code == 429:
            return "No more credits for domain API"
        if response.status_code == 403:
            return "Subscription is suspended"
        if response.status_code == 200:
            return response.json().get('data', {})
        else:
            print(f"Domain API request failed: {response.status_code} {response.text}", flush=True)
            return {}
    except Exception as e:
        print(f"Error fetching company data by domain: {e} - retrying...", flush=True)
        time.sleep(1)
        if depth <= 3:
            return get_company_domain(api_key, linkedin_url, depth+1)
        else:
            return {}

