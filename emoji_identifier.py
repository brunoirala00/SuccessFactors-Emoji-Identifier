import requests
from requests.auth import HTTPBasicAuth
import configparser
import os
import re
from bs4 import BeautifulSoup
import urllib3
from datetime import datetime, timedelta

# --- HELPER FUNCTIONS ---

def fetch_all_requisitions(base_url, username, password, filter_str="", sample_size=0):
    """
    Fetches Job Requisitions, applying the $top parameter for samples.
    """
    all_records = []
    
    expand_query = "jobReqLocale"
    
    # Builds the final URL based on filters
    if filter_str:
        api_url = f"{base_url}/JobRequisition?$format=json&$expand={expand_query}&$filter={filter_str}"
    else:
        api_url = f"{base_url}/JobRequisition?$format=json&$expand={expand_query}"
    
    # Performance Improvement: Adds the $top parameter if it's a sample
    if sample_size > 0:
        api_url += f"&$top={sample_size}"
        print(f"\n  Sample mode activated. Fetching only the first {sample_size} records.")
        
    print(f"\n  Starting collection of Job Requisitions from the API...")
    print(f"  Filter used: {filter_str if filter_str else 'None'}")

    while api_url:
        try:
            response = requests.get(
                api_url,
                auth=HTTPBasicAuth(username, password),
                headers={"Accept": "application/json"},
                verify=False
            )
            response.raise_for_status()
            
            data = response.json().get("d", {})
            results = data.get("results", [])
            all_records.extend(results)
            
            # Performance Improvement: If it's a sample ($top was used), we don't need the next page.
            if sample_size > 0:
                break

            api_url = data.get("__next")
            if api_url:
                print(f"  Collecting next page ({len(all_records)} records so far)")

        except requests.exceptions.RequestException as e:
            print(f"❌ Critical error connecting to the API: {e}")
            return None

    print(f"  Collection finished. Total of {len(all_records)} Job Requisitions found.")
    return all_records

def clean_text(html_content):
    """Extracts clean text from HTML content."""
    if not html_content: return ''
    soup = BeautifulSoup(str(html_content), 'html.parser')
    return soup.get_text()

# --- MAIN SCRIPT LOGIC ---

if __name__ == "__main__":
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    
    print("--- Starting Emoji Identifier Script for Job Descriptions ---")
    
    try:
        script_dir = os.path.dirname(os.path.abspath(__file__))
        config_path = os.path.join(script_dir, 'config.ini')
        config = configparser.ConfigParser()
        if not os.path.exists(config_path):
            raise FileNotFoundError(f"'config.ini' file not found.")
        config.read(config_path)
    except Exception as e:
        print(f"❌ Error configuring the script: {e}"); exit()

    # --- INTERACTIVE PROMPTS IN THE CONSOLE ---

    # Ask for the instance
    while True:
        instance_input = input("Which instance do you want to run on? (PROD / QAS): ").strip().upper()
        if instance_input in ["PROD", "QAS"]:
            INSTANCE = f"SF_{instance_input}"
            break
        else:
            print("Invalid option. Please enter 'PROD' or 'QAS'.")
    
    # Ask for the requisition status
    while True:
        status_input = input("Analyze OPEN, CLOSED, or ALL requisitions? ").strip().upper()
        if status_input in ["OPEN", "CLOSED", "ALL"]:
            break
        else:
            print("Invalid option. Please enter OPEN, CLOSED, or ALL.")
    
    # Ask for the execution mode
    while True:
        mode_input = input("Full analysis or sample? (FULL / SAMPLE): ").strip().upper()
        if mode_input in ["FULL", "SAMPLE"]:
            break
        else:
            print("Invalid option. Please enter 'FULL' or 'SAMPLE'.")

    sample_size = 0
    if mode_input == "SAMPLE":
        while True:
            try:
                sample_size = int(input("Enter the number of requisitions for the sample: ").strip())
                if sample_size > 0:
                    break
                else:
                    print("Please enter a number greater than zero.")
            except ValueError:
                print("Invalid input. Please enter a number.")

    # Load credentials for the chosen instance
    try:
        BASE_URL = config[INSTANCE]['BASE_URL']
        USERNAME = config[INSTANCE]['USERNAME']
        PASSWORD = config[INSTANCE]['PASSWORD']
        print(f"\nConfigurations loaded for instance: {INSTANCE}")
    except KeyError:
        print(f"❌ Error: Section '{INSTANCE}' not found in 'config.ini'."); exit()
    
    # --- LOGIC TO BUILD THE API FILTER ---
    
    status_filter_str = ""
    if status_input == "OPEN":
        status_filter_str = "closedDateTime eq null"
        print("Status filter activated: fetching only OPEN requisitions.")
    elif status_input == "CLOSED":
        status_filter_str = "closedDateTime ne null"
        print("Status filter activated: fetching only CLOSED requisitions.")

    # Optional date filter (can be enabled by uncommenting)
    # date_limit = datetime.now() - timedelta(days=365)
    # date_filter_str = f"lastModifiedDateTime ge datetime'{date_limit.isoformat(timespec='seconds')}Z'"
    # print(f"Date filter activated: fetching requisitions modified since {date_limit.strftime('%Y-%m-%d')}.")
    date_filter_str = "" 
    
    # Combine filters
    final_filter_parts = []
    if status_filter_str: final_filter_parts.append(status_filter_str)
    if date_filter_str: final_filter_parts.append(date_filter_str)
    final_filter_str = " and ".join(final_filter_parts)

    # Combined regex for a single pass
    emoji_pattern_str = ("["
        "\U0001F600-\U0001F64F"
        "\U0001F300-\U0001F5FF"
        "\U0001F680-\U0001F6FF"
        "\U0001F1E0-\U0001F1FF"
        "\U00002700-\U000027BF"
        "\U0001F900-\U0001F9FF"
        "\U00002600-\U000026FF"
        "\U000024C2-\U0001F251"
        "]+")
    emoticon_pattern_str = r"(?:(?:[:;=Xx8][-^]?[)\]DPS/\\|])|<3>)"
    combined_pattern = re.compile(f"{emoji_pattern_str}|{emoticon_pattern_str}", flags=re.UNICODE)

    # 1. Fetch data via API
    requisitions = fetch_all_requisitions(BASE_URL, USERNAME, PASSWORD, final_filter_str, sample_size=sample_size)
    if requisitions is None:
        print("\nExiting script due to API error.")
        exit()

    requisitions_to_process = requisitions

    # 2. Analyze the data
    found_any = False
    total_reqs = len(requisitions_to_process)
    print(f"\n🔎 Scanning for emojis in {total_reqs} Job Requisitions...\n")

    for i, req in enumerate(requisitions_to_process):
        job_id = req.get('jobReqId')
        print(f"--- Analyzing Job Requisition {i+1}/{total_reqs} (ID: {job_id}) ---")
        locales = req.get('jobReqLocale', {}).get('results', [])
        for locale_data in locales:
            fields_to_check = {
                "Internal Description": locale_data.get('jobDescription'),
                "External Description": locale_data.get('externalJobDescription'),
                "Internal Footer": locale_data.get('intJobDescFooter'),
                "External Footer": locale_data.get('extJobDescFooter')
            }
            for field_name, raw_html in fields_to_check.items():
                print(f"  -> Checking field: '{field_name}'...")
                text = clean_text(raw_html)
                if not text:
                    continue
                
                matches = combined_pattern.findall(text)
                
                if matches:
                    found_any = True
                    match = matches[0]
                    try:
                        ctx = re.search(r'.{0,30}' + re.escape(match) + r'.{0,30}', text)
                        snippet = ctx.group(0) if ctx else text[:60]
                    except re.error:
                        snippet = text[:60]
                    
                    print(f"\n  ⚠️  EMOJI DETECTED!")
                    print(f"    ➡️  Job Requisition ID: {job_id}")
                    print(f"       📍 Field: {field_name}")
                    print(f"       ❗ Found: {match}")
                    print(f"       📝 Context: ...{snippet.strip()}...\n")

    if not found_any:
        print("\n✅ No emojis or emoticons were detected in the analyzed job descriptions.")
    
    print("\n--- Analysis Complete ---")