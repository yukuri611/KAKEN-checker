import time
from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.chrome.options import Options
import requests
from bs4 import BeautifulSoup
import csv
from urllib.parse import urlparse, urljoin, parse_qs
import re

# --- Seleniumのオプション設定 ---
chrome_options = Options()

chrome_options.add_argument("--headless") 
chrome_options.add_argument("--no-sandbox")
chrome_options.add_argument("--disable-dev-shm-usage")
CHROME_USER_AGENT = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/100.0.4896.127 Safari/537.36'
chrome_options.add_argument(f'user-agent={CHROME_USER_AGENT}')

# --- requests用のヘッダー ---
REQUESTS_HEADERS = {
    'User-Agent': CHROME_USER_AGENT
}

# ===================================================================
#東工大サイトから「教授名」と「STAR SearchのURL」のペアを取得する関数 (Selenium+BS4)
# ===================================================================

def get_professor_starsearch_with_selenium(url):
    print(f"Attempting to fetch {url} using Selenium...")
    
    # driverのセットアップ
    service = Service(ChromeDriverManager().install())
    driver = webdriver.Chrome(service=service, options=chrome_options)

    professor_list = []
    professor_name = set()
    try:
        driver.get(url)

        print("Waiting 5 seconds for JavaScript to load content...")
        time.sleep(5) 

        html_content = driver.page_source
        print("Successfully fetched HTML after JavaScript execution.")

        with open("titech_faculty_page.html", "w", encoding="utf-8") as f:
            f.write(html_content)
        soup = BeautifulSoup(html_content, 'html.parser')

        faculty_list_uls = soup.find_all('ul', class_='ul_faculty01')
        if not faculty_list_uls:
            print("Error: Could not find main list 'ul_faculty01'.")
            return []

        all_lis = []
        for ul in faculty_list_uls:
            all_lis.extend(ul.find_all('li', recursive=False))
        
        print(f"Found {len(all_lis)} total professor <li> entries.")
        
        for li_container in all_lis:
            name_tag = li_container.find('p', class_='name')

            star_link_li = li_container.find('li', class_='ss_link')
            star_link_tag = None 
            if star_link_li:
                star_link_tag = star_link_li.find('a')

            if name_tag and star_link_tag:
                name = name_tag.get_text(strip=True)
                star_url = star_link_tag.get('href')
                if star_url.startswith('/'):
                    star_url = "https://educ.titech.ac.jp" + star_url

                if(name in professor_name):
                    continue
                professor_name.add(name)
                professor_list.append({
                    "name": name,
                    "star_search_url": star_url
                })
            else:
                print(f"Warning: Skipping an entry. Name or STAR link not found.")
        
        return professor_list
        
    except Exception as e:
        print(f"An error occurred during Selenium execution: {e}")
        return []
        
    finally:
        driver.quit()

# ===================================================================
# STAR Searchサイトから「KAKEN NRID URL」を取得する関数
# ===================================================================

def get_kaken_nrid_from_star(star_url, prof_name):
    print(f"{prof_name} のSTAR Searchページに (Seleniumで) アクセス中...")
    
    service = Service(ChromeDriverManager().install())
    driver = webdriver.Chrome(service=service, options=chrome_options)
    
    try:
        driver.get(star_url)
        print("  JS読み込みのため5秒待機...")
        time.sleep(5) 

        html_content = driver.page_source
        
    except Exception as e:
        print(f" Selenium error at function get_kaken_nrid_from_star: {e}")
        return None
    finally:
        driver.quit()

    try:
        soup = BeautifulSoup(html_content, 'html.parser')

        OuterRelatedLinks = soup.find('span', id='OuterRelatedLinks')
        if not OuterRelatedLinks:
            print(f" error: could not find 'OuterRelatedLinks' span.")
            return None
        
        kaken_link_tag = OuterRelatedLinks.find('a', href=re.compile(r'Kaken\.database', re.IGNORECASE))
        if not kaken_link_tag:
            print(f" error: could not find KAKEN link in 'OuterRelatedLinks'.")
            return None
        
        redirect_href = kaken_link_tag.get('href')
        absolute_redirect_url = urljoin(star_url, redirect_href)
        if not absolute_redirect_url:
            print(f"  -> could not resolve absolute URL from href: {redirect_href}")
            return None

        final_response = requests.get(absolute_redirect_url, headers=REQUESTS_HEADERS, allow_redirects=True, timeout=10)
        final_url = final_response.url
        
        parsed_url = urlparse(final_url)
        query_params = parse_qs(parsed_url.query)
                
        if 'qm' in query_params:
            kaken_id = query_params['qm'][0]
            if kaken_id.isdigit():
                return kaken_id
            else:
                print(f" error: extracted 'qm' parameter is not numeric: {kaken_id}")
                return None
        else:
            print(f" error: could not find 'qm' parameter in final URL: {final_url}")
            return None

    except requests.exceptions.Timeout:
        print(f"  ステップ2でタイムアウトエラー: リダイレクト先の応答がありません。")
        return None
    except requests.exceptions.RequestException as e:
        print(f"  ステップ2でHTTPエラー: {e}")
        return None
    except Exception as e:
        print(f"  ステップ2でエラー: {e}")
        return None

# ===================================================================
# KAKENからプロジェクト情報を取得する関数 (Requests + BS4)
# ===================================================================
WAIT_TIME_SEC = 1

def scrape_projects(url, professor_name):
    headers = {
        'User-Agent': 'MyScraper/1.0 (my-email@example.com; for academic research)'
    }
    try:
        print(f"  Fetching KAKEN data for: {professor_name} (URL: {url})")
        response = requests.get(url, headers=headers)
        response.raise_for_status()
        time.sleep(WAIT_TIME_SEC)
        print(f"Successfully fetched {url}")

        soup = BeautifulSoup(response.text, 'html.parser')

        target_tab_content = soup.find('div', id='tab1')
        if not target_tab_content:
            print("Error: Could not find the target tab content container (e.g., id='tab1').")
            print("Please check the tag name and ID in your browser's developer tools.")
            return []

        project_containers = target_tab_content.find_all('div', class_='accordion-body')

        if not project_containers:
            print(f"No projects found for {professor_name}.")
            return []

        print(f"Found {len(project_containers)} projects on the page.")

        professor_projects = []

        for container in project_containers:

            investigator = "Not Found"
            period = "Not Found"
            category = "Not Found"

            try:
                label_inv = container.find(['h5', 'strong'], string=lambda text: '研究代表者' in text.strip())
                if label_inv:
                    value_div = label_inv.find_next_sibling('div')
                    if value_div:
                        investigator = value_div.get_text(strip=True)

                label_period = container.find(['h5', 'strong'], string=lambda text: '研究期間' in text.strip())
                if label_period:
                    value_div = label_period.find_next_sibling('div')
                    if value_div:
                        value_span = value_div.find('span')
                        if value_span:
                            period = value_span.get_text(strip=True)

                label_cat = container.find(['h5', 'strong'], string=lambda text: '研究種目' in text.strip())
                if label_cat:
                    value_div = label_cat.find_next_sibling('div')
                    if value_div:
                        value_a = value_div.find('a')
                        if value_a:
                            category = value_a.get_text(strip=True)
                        
            except Exception as e:
                print(f"Error processing one container: {e}")

            project_data = {
                "professor_name": professor_name,
                "researcher": investigator,
                "period": period,
                "category": category
            }
            professor_projects.append(project_data)
            
        print(f"    Found {len(professor_projects)} projects for {professor_name}.")
        return professor_projects            
    except requests.exceptions.RequestException as e:
        print(f"  HTTP Request Error for {professor_name}: {e}")
        return []
    except Exception as e:
        print(f"  An error occurred scraping KAKEN for {professor_name}: {e}")
        return []

# ===================================================================
# CSV保存関数
# ===================================================================
def save_to_csv(data_list, filename="all_kaken_projects.csv"):
    if not data_list:
        print("No data to save.")
        return

    fieldnames = ["professor_name", "researcher", "period", "category"]
    
    try:
        with open(filename, mode='w', newline='', encoding='utf-8-sig') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader() 
            writer.writerows(data_list)
        print(f"\nSuccessfully saved all data to {filename}")
    except Exception as e:
        print(f"Error saving to CSV: {e}")

# # ===================================================================
# メインの実行ブロック
# ===================================================================
if __name__ == "__main__":

    # 教授名リストを取得
    titech_faculty_url = "https://educ.titech.ac.jp/cs/faculty/"
    professor_list = get_professor_starsearch_with_selenium(titech_faculty_url)
    
    if not professor_list:
        print("No professor found. Exiting.")
    else:
        print(f"\n--- Starting KAKEN scraping for {len(professor_list)} professors ---")

        # 取得したすべてのプロジェクト情報を保存するリスト
        all_kaken_data = []

        for prof in professor_list:
            prof_name = prof.get("name")
            star_search_url = prof.get("star_search_url")

            kaken_id = get_kaken_nrid_from_star(star_search_url, prof_name)
            if( not kaken_id):
                print(f"  -> KAKEN ID not found for {prof_name}, skipping.")
                continue

            kaken_url = "https://nrid.nii.ac.jp/ja/nrid/10000" + kaken_id + "/"

            projects = scrape_projects(kaken_url, prof_name)

            if projects:
                all_kaken_data.extend(projects)
        
        save_to_csv(all_kaken_data)




    
    