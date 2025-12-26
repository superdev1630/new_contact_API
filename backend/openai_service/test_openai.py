from openai import OpenAI
from fixed_data.levels import all_level_map
from dotenv import load_dotenv
import json
import os

load_dotenv()  

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))


from openai import OpenAI
import json
client = OpenAI(api_key="")

def match_company(user_query: str, search_results: dict):
    """
    Select the correct company from search results and extract key fields.
    """

    system_prompt = """
    You are a company-matching engine.
    Your job:
    1. Determine which search result best matches the user's intended company.
    2. Use name similarity, industry relevance, location, and snippet content.
    3. If none of the results appear to reference the user's intended company,
       return:
       {
         "matched_company": null,
         "reason": "No strong match found."
       }
    4. Extract the following fields ONLY from the provided search results:
       - title
       - link
       - industry (if it is not in the search results, return "-")
       - company_size (only number range for example "10-20", no units, if it is not in the search results, return "-")
       - headquarters (if it is not in the search results, return "-")
    5. If a field is missing in the snippet, return "unknown".
    6. Output only valid JSON.
    """

    user_prompt = f"""
    User searched for: "{user_query}"

    Here are the search results (JSON):
    {json.dumps(search_results)}
    """
    try:
        response = client.chat.completions.create(
            model="gpt-4.1-mini",
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ]
        )
         
        data = json.loads(response.choices[0].message.content)
        return data
    except Exception as e:
        print(f"Error in match_company: {e}")
    

def city_in_country(city, countries):
    prompt = f"""
    Answer only true or false.
    Is the city "{city}" located in these countries "{countries}"?
    """

    response = client.chat.completions.create(
        model="gpt-4.1-mini",
        messages=[{"role": "user", "content": prompt}]
    )
    
    answer = response.choices[0].message.content.strip().lower()
    return answer == "true"


job_functions = [
"Accounting",
    "Administrative",
    "Arts and Design",
    "Business Development",
    "Community and Social Services",
    "Consulting",
    "Education",
    "Engineering",
    "Entrepreneurship",
    "Finance",
    "Healthcare Services",
    "Human Resources",
    "Information Technology",
    "Legal",
    "Marketing",
    "Media and Communication",
    "Military and Protective Services",
    "Operations",
    "Product Management",
    "Purchasing",
    "Quality Assurance",
    "Real Estate",
    "Research",
    "Sales",
    "Customer Success and Support"
]


def level_match(job_title, levels, functions):
    prompt = f"""
    1.translate the job_title in english
    2.give me the most similar standard level from job_title to follow  job level range.
    3.give me the most similar standard function from job_title to follow job function range.
    Allowed job level keywords:
    {all_level_map}
    Allowed job functions:
    {job_functions}

    Job Title:
    "{job_title}"

    Output JSON only:
    {{
    "job_title": "",
    "translated_title": "",
    "standard_level": "",
    "standard_function":""
    }}
    """

    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            temperature=0,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": "You are a strict job title standard engine."},
                {"role": "user", "content": prompt}
            ]
        )
        
        result = response.choices[0].message.content.strip()
        result = json.loads(result)
        is_level = False
        is_function = False
        if result.get("standard_level") in levels:
            is_level = True
        if result.get("standard_function") in functions:
            is_function = True

        return is_level, is_function, result.get("translated_title")
    except Exception as e:
        print(str(e))