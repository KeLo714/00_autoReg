from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.support.wait import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import NoSuchElementException
from selenium.common.exceptions import StaleElementReferenceException
from selenium.common.exceptions import TimeoutException
import datetime
import time
from threading import Thread
import logging

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

class ReturnableThread(Thread):
    # This class is a subclass of Thread that allows the thread to return a value.
    def __init__(self, target, args):
        Thread.__init__(self)
        self.target = target
        self.args = args
        self.result = {}
    
    def run(self) -> None:
        try:
            self.result = self.target(self.args)
        except Exception as e:
            logging.exception(f"Thread execution failed: {e}")
            self.result = {}


class DataExtractor:
    def __init__(self):
        self.equipmentDict = {
            # ProtoMAX abrasive waterjet cutting machine
            0: ["ProtoMAX abrasive waterjet cutting machine", "https://innowingwaterjet.ycb.me"],
            # CNC milling machine
            1: ["CNC milling machine", "https://innowingcncmilling.ycb.me"]
        }
        self.monthDict = {
            1: "January", 2: "February", 3: "March", 4: "April", 5: "May", 6: "June",
            7: "July", 8: "August", 9: "September", 10: "October", 11: "November", 12: "December"
        }
        self.inv_monthDict = {self.monthDict[k]: k for k in self.monthDict.keys()}
        self.div_xpath = "//div[@data-testid='selectTimeScreenCalendar']/div/div/div/div/div/div"
        logging.info("Extractor initialized")

    def _create_driver(self):
        service = Service()
        options = webdriver.ChromeOptions()
        options.add_argument("--headless=new")  # Run in new headless mode
        options.add_argument("--window-size=1920,1080")
        options.add_argument("--disable-logging")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-gpu")
        options.add_argument("--disable-extensions")
        return webdriver.Chrome(service=service, options=options)

    def _find_calendar_buttons(self, driver):
        buttons = driver.find_elements(By.XPATH, self.div_xpath + "/button")
        if not buttons:
            buttons = driver.find_elements(
                By.XPATH,
                "//div[@data-testid='selectTimeScreenCalendar']//button[@aria-disabled]"
            )
        return buttons

    def _find_month_header(self, driver):
        try:
            header = driver.find_element(By.XPATH, "//div[@data-testid='monthView']/div/div/div/div/span").text.strip()
            if header and header.split()[0] in self.inv_monthDict:
                return header
        except NoSuchElementException:
            pass

        spans = driver.find_elements(
            By.XPATH,
            "//div[@data-testid='monthView']//span | //div[@data-testid='selectTimeScreenCalendar']//span"
        )
        for span in spans:
            text = span.text.strip()
            if text and text.split()[0] in self.inv_monthDict:
                return text
        raise NoSuchElementException("Month header not found on calendar.")

    def _parse_month_year(self, header_text, fallback_year=None, prev_month=None):
        parts = header_text.strip().split()
        month_num = self.inv_monthDict[parts[0]]
        if len(parts) >= 2 and parts[1].isdigit():
            year_num = int(parts[1])
        else:
            if fallback_year is not None:
                year_num = fallback_year + (1 if prev_month is not None and month_num < prev_month else 0)
            else:
                today = datetime.date.today()
                year_num = today.year + (1 if month_num < today.month else 0)
        return (year_num, month_num)

    def extractData(self, equipmentIndex=0):
        driver = self._create_driver()
        try:
            ignored_exceptions = (NoSuchElementException, StaleElementReferenceException,)
            wait = WebDriverWait(driver, timeout=10, poll_frequency=0.3, ignored_exceptions=ignored_exceptions)
            next_wait = WebDriverWait(driver, timeout=5, poll_frequency=0.3, ignored_exceptions=ignored_exceptions)

            driver.get(self.equipmentDict[equipmentIndex][1])
            logging.info(f"Loading equipment page: {self.equipmentDict[equipmentIndex][1]}")
            driver.implicitly_wait(2)

            calendar_locator = (
                By.XPATH,
                self.div_xpath + "/button/span | //div[@data-testid='selectTimeScreenCalendar']//button[@aria-disabled]"
            )

            # finding the select time calendar element and extracting the data
            try:
                wait.until(EC.presence_of_element_located(calendar_locator))
            except TimeoutException:
                try:
                    driver.execute_script("arguments[0].click();", wait.until(EC.element_to_be_clickable((By.XPATH, "//button[@aria-label='View month']"))))
                    wait.until(EC.presence_of_element_located(calendar_locator))
                except (NoSuchElementException, TimeoutException):
                    logging.error("Calendar element not found, quitting driver.")
                    return {}

            time.sleep(1.5)  # wait for the calendar to finish rendering

            calendar_data = self._find_calendar_buttons(driver)

            date_available_list = [False]
            current_header = self._find_month_header(driver)
            current_ym = self._parse_month_year(current_header)
            
            for date_div in calendar_data:
                date_available_list.append(date_div.get_attribute("aria-disabled") == "false")

            date_available_list_next_month = [False]
            next_ym = None
            try:
                driver.execute_script("arguments[0].click();", next_wait.until(EC.element_to_be_clickable((By.XPATH, "//button[@aria-label='Next Month']"))))
                time.sleep(1)  # wait for the next month calendar to load
                next_wait.until(EC.presence_of_element_located(calendar_locator))
                next_header = self._find_month_header(driver)
                next_ym = self._parse_month_year(next_header, fallback_year=current_ym[0], prev_month=current_ym[1])
                calendar_data_next_month = self._find_calendar_buttons(driver)
                for date_div in calendar_data_next_month:
                    date_available_list_next_month.append(date_div.get_attribute("aria-disabled") == "false")
            except (NoSuchElementException, TimeoutException):
                date_available_list_next_month = []
                logging.info("No next month button found, assuming end of calendar.")

            logging.info(f"Data extraction completed for {self.equipmentDict[equipmentIndex][0]}.")
            
            result = {current_ym: date_available_list}
            if next_ym:
                result[next_ym] = date_available_list_next_month
            
            return result
        except Exception as e:
            logging.exception(f"Failed to extract data for {self.equipmentDict[equipmentIndex][0]}: {e}")
            return {}
        finally:
            logging.info("Quitting Selenium driver.")
            driver.quit()
    
    def extractMultipleData(self):
        threads = []
        results = {}

        ### Thread version
        for i in range(len(self.equipmentDict)):
            logging.info(f"Starting thread for {self.equipmentDict[i][0]}...")
            thread = ReturnableThread(target=self.extractData, args=i)
            logging.info(f"Obtaining date availability for {self.equipmentDict[i][0]} from the website...")
            thread.start()
            threads.append(thread)

        # Wait for the thread to finish
        for thread in threads:
            thread.join()
        
        # Store results
        for i, thread in enumerate(threads):
            results[i] = thread.result or {}

        return results

def main():
    extractor = DataExtractor()
    extracted_data = extractor.extractMultipleData()
    logging.info("Extracted Data: %s", extracted_data)

if __name__ == "__main__":
    logging.info("Starting DataExtractor main()")
    try:
        main()
        logging.info("DataExtractor main() finished successfully.")
    except Exception as e:
        logging.exception(f"Exception occurred in DataExtractor main(): {e}")