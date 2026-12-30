import logging
import os
import threading
import time
import random
import argparse
from datetime import datetime, timedelta
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.support.wait import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import NoSuchElementException, StaleElementReferenceException, TimeoutException
from selenium.webdriver.common.action_chains import ActionChains

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

def load_user_info(file_path=None):
    if file_path is None:
        file_path = os.path.join(os.path.dirname(__file__), 'userInfo.txt')
    user_info = {}
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            for raw_line in f:
                line = raw_line.strip()
                if not line or line.startswith("#"):
                    continue
                if ":" not in line:
                    logging.warning(f"Skipping invalid line in userInfo.txt: {line}")
                    continue
                info_type, data = line.split(":", 1)
                user_info[info_type.strip()] = data.strip()
    except FileNotFoundError:
        logging.error("userInfo.txt not found.")
        return None
    return user_info

def _strip_txt_ext(filename):
    name = filename
    while name.lower().endswith(".txt"):
        name = name[:-4]
    return name.strip()

def discover_user_profiles(base_dir=None):
    if base_dir is None:
        base_dir = os.path.dirname(__file__)
    profiles_dir = os.path.join(base_dir, "profiles")
    os.makedirs(profiles_dir, exist_ok=True)

    profiles = {}
    # 1. Scan profiles/ folder for .txt files
    for entry in sorted(os.listdir(profiles_dir), key=lambda s: s.lower()):
        if entry.startswith(".") or not entry.lower().endswith(".txt"):
            continue
        full_path = os.path.join(profiles_dir, entry)
        if os.path.isfile(full_path):
            display_name = _strip_txt_ext(entry)
            if display_name and display_name not in profiles:
                profiles[display_name] = full_path

    # 2. Scan base_dir for default userInfo.txt and userInfo_*.txt files
    base_entries = sorted(os.listdir(base_dir), key=lambda s: s.lower())
    for entry in base_entries:
        if entry.startswith("."):
            continue
        lower = entry.lower()
        full_path = os.path.join(base_dir, entry)
        if not os.path.isfile(full_path):
            continue
        if lower in ("userinfo.txt", "userinfo.txt.txt"):
            if "userInfo (default)" not in profiles:
                profiles["userInfo (default)"] = full_path
        elif lower.startswith("userinfo_") and lower.endswith(".txt"):
            suffix = _strip_txt_ext(entry[len("userInfo_"):])
            if suffix and suffix not in profiles:
                profiles[suffix] = full_path

    return profiles

class AutoRegistor:
    def __init__(self, args):
        self.monthDict = {
            1: "January", 2: "February", 3: "March", 4: "April", 5: "May", 6: "June",
            7: "July", 8: "August", 9: "September", 10: "October", 11: "November", 12: "December"
        }
        self.inv_monthDict = {self.monthDict[k]: k for k in self.monthDict.keys()}
        self.equipmentDict = {
            0: ["ProtoMAX abrasive waterjet cutting machine", "https://innowingwaterjet.ycb.me"],
            1: ["CNC milling machine", "https://innowingcncmilling.ycb.me"]
        }
        self.debug = args.debug
        self.non_headless = args.non_headless
        logging.info(f"Debug mode: {'ON' if self.debug else 'OFF'}")
        logging.info(f"Non_Headless mode: {'ON' if self.non_headless else 'OFF'}")

    def _format_time_slot(self, raw_text):
        text = raw_text.strip()
        for fmt in ("%H:%M", "%I:%M %p", "%I:%M%p"):
            try:
                candidate = text.upper() if "%p" in fmt else text
                start_dt = datetime.strptime(candidate, fmt)
                end_dt = start_dt + timedelta(hours=1)
                if "%p" in fmt:
                    end_str = end_dt.strftime("%I:%M %p").lstrip("0")
                else:
                    end_str = end_dt.strftime("%H:%M")
                return f"{text} - {end_str}"
            except ValueError:
                continue
        return text

    def _build_jump_url(self, url, date):
        date_id = f"20{date[0:2]}-{date[2:4]}-{date[4:6]}"
        base_url = url.split("?")[0]
        return date_id, base_url, f"{base_url}?jumpDate={date_id}"

    def _select_project_option(self, project_element, project_name):
        options = project_element.find_elements(By.TAG_NAME, 'option')
        if not options:
            logging.error("No project options found in dropdown.")
            return None

        target = (project_name or "").strip()
        if target:
            target_lower = target.lower()
            for opt in options:
                opt_text = opt.text.strip().lower()
                opt_value = (opt.get_attribute("value") or "").strip().lower()
                if opt_text == target_lower or opt_value == target_lower:
                    logging.info(f"Matched project option (exact): {opt.text.strip()}")
                    return opt
            for opt in options:
                if target_lower in opt.text.strip().lower():
                    logging.info(f"Matched project option (partial): {opt.text.strip()}")
                    return opt
            available = [opt.text.strip() for opt in options]
            logging.error(f"Project '{target}' not found. Available options: {available}")
            return None

        logging.warning("No 'Project' entry in userInfo.txt; falling back to option index 8. Please add 'Project: <name>' to userInfo.txt.")
        if len(options) > 8:
            return options[8]
        available = [opt.text.strip() for opt in options]
        logging.error(f"Fallback option index 8 out of range ({len(options)} options). Available options: {available}")
        return None

    def startBot(self, lastName, firstName, phoneNum, email, content, url, date, month, projectName=""):
        service = Service()
        options = webdriver.ChromeOptions()

        if not self.non_headless:
            logging.info("Running in headless mode.")
            options.add_argument("--headless=new")  # Use the new headless mode
            options.add_argument("--window-size=960,540")  # Crucial for headless
        
        # Suppress Chrome logs and warnings
        options.add_argument("--log-level=3")  # Suppress INFO, WARNING, ERROR
        options.add_argument("--disable-logging")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-extensions")
        options.add_argument("--disable-default-apps")
        options.add_argument("--disable-sync")
        options.add_argument("--disable-background-networking")
        options.add_argument("--disable-client-side-phishing-detection")
        options.add_argument("--disable-component-extensions-with-background-pages")
        options.add_argument("--disable-features=TranslateUI")
        options.add_experimental_option('excludeSwitches', ['enable-logging'])
        options.add_experimental_option('useAutomationExtension', False) # 
        options.add_experimental_option("detach", True) # Keep browser open for inspection
        
        driver = webdriver.Chrome(service=service, options=options)
        driver_closed = False
        ignored_exceptions = (NoSuchElementException, StaleElementReferenceException,)
        wait = WebDriverWait(driver, timeout=2, poll_frequency=1, ignored_exceptions=ignored_exceptions)
        cookie_consent = True  # Flag to track if cookie consent has been clicked

        def human_click(element, click = True):
            # Scroll element into view first (helps in headless)
            driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", element)
            time.sleep(0.1)
            
            if not self.non_headless:
                try:
                    element.click()
                except Exception:
                    # JS Click fallback for stubborn elements in headless
                    driver.execute_script("arguments[0].click();", element)
            else:
                try:
                    actions = ActionChains(driver)
                    actions.move_to_element(element)
                    actions.move_by_offset(random.randint(-5, 5), random.randint(-5, 5))
                    actions.pause(random.uniform(0.2, 0.5))
                    if click:
                        actions.click()
                        actions.perform()
                except Exception as e:
                    logging.warning(f"Human click failed, falling back to standard click: {e}")
                    try:
                        element.click()
                    except Exception:
                        # JS Click fallback for stubborn elements in headless
                        driver.execute_script("arguments[0].click();", element)

        def human_type(element, text):
            human_click(element)
            if not self.non_headless:
                element.send_keys(text)
            else:
                for char in text:
                    element.send_keys(char)
                    time.sleep(random.uniform(0.01, 0.1))

        date_id, base_url, target_url = self._build_jump_url(url, date)
        consecutive_failures = 0
        max_consecutive_failures = 3

        try:
            while True:
                driver.get(target_url)
                driver.implicitly_wait(10)

                if cookie_consent:
                    try:
                        wait.until(EC.presence_of_element_located((By.XPATH, "//div[@data-testid='cookie_consent']/div/p/button")))
                        cookie_btn = driver.find_element(By.XPATH, "//div[@data-testid='cookie_consent']/div/p/button")
                        human_click(cookie_btn)
                        time.sleep(0.2)
                        cookie_consent = False
                    except (NoSuchElementException, StaleElementReferenceException, TimeoutException):
                        logging.warning("Cookie consent button not found or already clicked.")
                
                # # Navigate to booking page
                # try:
                #     driver.execute_script("arguments[0].click();", wait.until(EC.element_to_be_clickable((By.XPATH, "//button[@aria-label='View month']"))))
                #     driver.implicitly_wait(1)
                # except (NoSuchElementException, TimeoutException):
                #     logging.error("Calendar element not found, quitting driver.")
                #     driver.quit()

                # # Navigate to correct month
                # while True:
                #     actual_month = driver.find_element(By.XPATH, "//div[@data-testid='monthView']/div/div/div/div/span").text.split(" ")[0]
                #     if self.inv_monthDict[actual_month] != month:
                #         if self.inv_monthDict[actual_month] < month:
                #             human_click(driver.find_element(By.XPATH, "//button[@aria-label='Next Month']"))
                #         else:
                #             human_click(driver.find_element(By.XPATH, "//button[@aria-label='Previous Month']"))
                #         driver.implicitly_wait(1)
                #         continue
                #     break

                # Select date
                for i in range(3):
                    try:
                        wait.until(EC.presence_of_element_located((By.XPATH, f"//button[@id='{date_id}']")))
                        time.sleep(1)
                        target_element = driver.find_element(By.XPATH, f"//button[@id='{date_id}']")
                        logging.info(f"Thread {date_id}: Button located for {date_id}")
                        human_click(target_element)
                        break
                    except Exception:
                        logging.warning(f"Thread {date_id}: Failed to locate button for {date_id}...")
                        if i == 2:
                            return

                # Select time slot
                try:
                    wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, 'button.avl_slot-free')))
                except Exception:
                    logging.warning(f"Thread {date_id}: Failed to find time slot for {date_id}...")
                    return

                logging.info(f"Thread {date_id}: Clicked date {date_id}")
                target_elements = driver.find_elements(By.XPATH, '//button[contains(@class, "avl_slot-free")]')
                logging.info(f"Thread {date_id}: Possible time slots: {len(target_elements)}")

                if not target_elements:
                    logging.warning(f"Thread {date_id}: No time slots available for {date_id}")
                    return

                time_slot = target_elements[0]
                time_slot_text = self._format_time_slot(time_slot.text)
                driver.execute_script("arguments[0].click();", time_slot)

                time_delay = 0.25
                
                # Select project
                try:
                    wait.until(EC.presence_of_element_located((By.XPATH, '//div/div/div[@data-testid="Q5_group"]')))
                    logging.info(f"Thread {date_id}: Found project select")
                    project = driver.find_element(By.XPATH, '//div/div/div[@data-testid="Q5_group"]')
                except TimeoutException:
                    logging.error(f"Thread {date_id}: Project select not found, quitting driver.")
                    return
                
                human_click(project)

                # Select the project option by name (or fallback if not specified)
                project_select = self._select_project_option(project, projectName)
                if project_select is None:
                    logging.error(f"Thread {date_id}: Could not select project, quitting driver.")
                    return
                time.sleep(time_delay)
                project_select.click()

                # Enter member information
                last_name_field = wait.until(EC.element_to_be_clickable((By.XPATH, "//div/input[@data-testid='LNAME']")))
                human_type(last_name_field, lastName)
                time.sleep(time_delay)

                first_name_field = wait.until(EC.element_to_be_clickable((By.XPATH, "//div/input[@data-testid='FNAME']")))
                human_type(first_name_field, firstName)
                time.sleep(time_delay)

                phone_field = wait.until(EC.element_to_be_clickable((By.XPATH, "//input[@data-testid='PHONE']")))
                human_type(phone_field, phoneNum)
                time.sleep(time_delay)

                email_field = wait.until(EC.element_to_be_clickable((By.XPATH, "//div/input[@data-testid='EMAIL']")))
                human_type(email_field, email)
                time.sleep(time_delay)

                job_field = wait.until(EC.element_to_be_clickable((By.XPATH, "//div/textarea[@data-testid='JOB']")))
                human_type(job_field, content)
                time.sleep(time_delay)

                human_click(driver.find_element(By.XPATH, "//div/div/input[@data-testid='Q8']"))
                driver.implicitly_wait(1.5)
                
                # Submit form
                submit_count = 0
                while True:
                    submit_count += 1
                    if submit_count > 4:
                        logging.error(f"Thread {date_id}: Exceeded maximum submission attempts.")
                        if not self.non_headless:
                            logging.info("Resorting to non-headless mode and retrying once.")
                            driver.quit()
                            driver_closed = True
                            self.non_headless = True
                            self.startBot(lastName, firstName, phoneNum, email, content, base_url, date, month, projectName=projectName)
                        return
                    try:
                        confirm_btn = driver.find_element(By.XPATH, "//button[@data-testid='confirm_button']")
                        human_click(confirm_btn)

                        # Check for captcha error popup
                        try:
                            refresh_button_xpath = "//button[span[contains(text(), 'Refresh the page')]]"
                            refresh_btn = WebDriverWait(driver, 2).until(EC.presence_of_element_located((By.XPATH, refresh_button_xpath)))
                            driver.implicitly_wait(1)
                            logging.warning(f"Thread {date_id}: Captcha error detected. Clicking 'Refresh the page'.")
                            human_click(refresh_btn)
                            continue  # Retry submission
                        except Exception:
                            pass

                        break
                    except Exception:
                        logging.warning(f"Thread {date_id}: Failed to click confirm button")
                        driver.implicitly_wait(0.5)

                try:
                    confirm_wait = WebDriverWait(driver, timeout=8, poll_frequency=1, ignored_exceptions=ignored_exceptions)
                    confirm_wait.until(EC.presence_of_element_located((By.XPATH, "//div[@data-testid='bookingInformation']")))
                    consecutive_failures = 0
                    logging.info(f"Thread {date_id}: Submitted successfully for {date_id} ({time_slot_text})")
                    if len(target_elements) == 1:
                        break
                except Exception:
                    consecutive_failures += 1
                    logging.warning(f"Thread {date_id}: Failed to submit for {date_id} ({time_slot_text}) (attempt {consecutive_failures}/{max_consecutive_failures})")
                    if consecutive_failures >= max_consecutive_failures:
                        logging.error(f"Thread {date_id}: Stopping after {max_consecutive_failures} consecutive failed attempts.")
                        break
        finally:
            if not self.debug and not driver_closed:
                driver.quit()
    
    def update_headless(self, non_headless):
        self.non_headless = non_headless

    def register_multiple_dates_thread(self, lastName, firstName, phoneNum, email, content, url, dates, month, projectName=""):
        threads = []
        for date in dates:
            thread = threading.Thread(
                target=self.startBot,
                args=(lastName, firstName, phoneNum, email, content, url, date, month, projectName)
            )
            threads.append(thread)
            thread.start()

        for thread in threads:
            thread.join()

    def register_multiple_dates(self, lastName, firstName, phoneNum, email, content, url, dates, month, projectName=""):
        for date in dates:
            self.startBot(lastName, firstName, phoneNum, email, content, url, date, month, projectName=projectName)

    def run_cli(self):
        # Discover and select user profile
        profiles = discover_user_profiles()
        if not profiles:
            logging.error("No user profile found. Add a .txt file to the profiles folder or userInfo.txt.")
            return

        profile_names = list(profiles.keys())
        if len(profile_names) == 1:
            selected_name = profile_names[0]
            logging.info(f"Using profile: {selected_name}")
        else:
            for idx, name in enumerate(profile_names):
                logging.info(f"[{idx}]: {name}")
            choice = -1
            while choice < 0 or choice >= len(profile_names):
                raw = input("Profile: ")
                try:
                    choice = int(raw)
                except Exception:
                    continue
            selected_name = profile_names[choice]

        # Load user info
        user_info = load_user_info(profiles[selected_name])
        if user_info is None:
            return
        for info_type, data in user_info.items():
            logging.info(f"{info_type: >15}: {data}")

        # Equipment selection
        for key in self.equipmentDict:
            logging.info(f"[{key}]: {self.equipmentDict[key][0]}")
        equipment = -1
        while equipment not in self.equipmentDict:
            equipment = input("Equipment: ")
            try:
                equipment = int(equipment)
            except Exception:
                continue

        # Date input for testing
        dates = input("Dates (comma-separated, Format: YYMMDD, e.g., 250501,250503): ").split(",")
        dates = [date.strip() for date in dates]
        month = int(dates[0][2:4].lstrip("0"))
        url = self.equipmentDict[equipment][1]

        self.register_multiple_dates(
            lastName=user_info.get("Last Name", ""),
            firstName=user_info.get("First Name", ""),
            phoneNum=user_info.get("Phone Number", ""),
            email=user_info.get("Email", ""),
            content=user_info.get("Content", ""),
            url=url,
            dates=dates,
            month=month,
            projectName=user_info.get("Project", "")
        )

def main(args):
    registrar = AutoRegistor(args)
    registrar.run_cli()

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Auto Booking Calendar Application")
    parser.add_argument('-d', '--debug', action='store_true', help='Run the application in debug mode')
    parser.add_argument( '-n', '--non_headless', action='store_true', help='Run the application in headless mode')

    main(parser.parse_args())