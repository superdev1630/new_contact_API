from openai import OpenAI, RateLimitError, APIError, APIConnectionError, AuthenticationError
from fastapi import HTTPException
import os
from dotenv import load_dotenv
import re



load_dotenv()  

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))


def translate_title(title: str):
    """
    Detects if the title is in a foreign language.
    If yes → returns translated English title.
    If already English → returns False.
    """
    prompt = f"""
    Detect the language of this job title: "{title}".
    If it is English, reply with "ENGLISH_ONLY".
    If it is not English, translate it to English and return only the translated title.
    """

    response = client.chat.completions.create(
        model="gpt-4o-mini",  # or gpt-4o / gpt-5 depending on tier
        messages=[{"role": "user", "content": prompt}],
        temperature=0
    )

    result = response.choices[0].message.content.strip()

    if result == "ENGLISH_ONLY":
        return False
    
    return result



manual_map = {
    'Lead': ['Leader', 'Team Lead', 'Manager', 'Chief'],
    'Senior Manager': ['Senior Team Leader', 'Senior Team Lead', 'Sr Mgr', 'SrMngr', 'Sr.Mngr', 'Sr.'],
    'Assistant Director': ['Associate Director'],
    'Product Owner': ['Applicatons Owner', 'Business Owner'],
    'Analyst': ['Specialist', 'Consultant', 'Planner', 'Lawyer', 'Attorney', 'Auditor', 'Defender', 'Buyer', 'Scientist', 'Operator', 'Instructor', 'Expeditor', 'Coordinator', 'Accountant', 'Representative', 'Recruiter', 'Designer', 'Inspector', 'MD (Medical Doctor)', 'Officer', 'Secretary', 'Merchandiser', 'Trainer', 'Agent', 'Developer', 'Strategist', 'Expert', 'Technician', 'Writer', 'Professor', 'Programmer', 'Producer', 'Master', 'Associate'],
    'Director': ['Head', 'Principal', 'General manager', 'Executive Director', 'Managing Director', 'MD', 'GM', 'Controller', 'Comptroller', 'Treasurer', 'Counsel', 'Deputy director'],
    'AVP': ['Associate Vice President', 'Assistant Vice President'],
    'VP': ['Vice President'],
    'SVP': ['Senior Vice President'],
    'EVP': ['Executive Vice President'],
    'CIO': ['Chief Information Officer'],
    'CISO': ['Chief Information Security Officer'],
    'CSO': ['Chief Security Officer'],
    'CTO': ['Chief Technology Officer','Chief Talent Officer'],
    'COO': ['Chief Operations Officer'],
    'CEO': ['Chief Executive Officer'],
    'CHRO': ['Chief Human Resources Officer'],
    'CFO': ['Chief Finance Officer'],
    'CMO': ['Chief Marketing Officer'],
    'CPO': ['Chief Product Officer'],
    'CDO': ['Chief Demand Officer', 'Chief Development Officer', 'Chief Digital Officer', 'Chief Data Officer'],
    'Owner': ['Founder', 'Shareholder', 'Co-founder', 'Partner', 'Board Member', 'Chair', 'Advisor', 'Counsel']
}


def ai_format_keywords(text: str) -> str:
        
    # 1. Remove prefix like "keywords :"
    text = re.sub(r"\s*keywords\s*:\s*", ",", text, flags=re.I)

    # 2. Replace parentheses, slashes, and multiple spaces with commas
    text = re.sub(r"[()/.]", ",", text)
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"[\"\'“”‘’]", ",", text)
    text = re.sub(r",+", ",", text)  
    text = text.strip(", ")
    # 3. Split into items
    parts = re.split(r",|\s{2,}", text)
    cleaned = []
    for p in parts:
        p = p.strip()
        if not p:
            continue
        
        # Title Case

        # Apply abbreviation replacements
        for k, v in manual_map.items():
            if p in v:
                p = k
        
        cleaned.append(p)

    # 4. Remove duplicates while keeping order
    final_list = list(dict.fromkeys(cleaned))

    # 5. Output clean comma-separated string
    output = ", ".join(final_list)
    return output