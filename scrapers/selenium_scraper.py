"""
Selenium-based scraper for chess.org.il
"""
import os
import re
import time
import csv
import logging
from typing import Optional, List, Tuple, Dict
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait, Select
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager

from config import config
from utils import safe_filename
from scrapers.base_scraper import BaseScraper

logger = logging.getLogger(__name__)


class LegacySeleniumScraper(BaseScraper):
    """
    Legacy Selenium-based scraper for collecting data from chess.org.il
    Use when BeautifulSoup doesn't work due to JavaScript rendering
    """

    def __init__(self):
        super().__init__()
        self.driver = None
    
    def get_page(self, url: str):
        """Fetch and parse page (Selenium implementation)"""
        if not self.driver:
            self.start_driver()
        self.driver.get(url)
        return self.driver
    
    def extract_leagues(self, year: int) -> List[Tuple[str, str]]:
        """Extract league names and URLs for a specific year (Selenium implementation)"""
        from selenium.webdriver.common.by import By
        
        if not self.driver:
            self.start_driver()
        
        self.driver.get(config.SEARCH_URL)
        self.select_by_value("ctl00_ContentPlaceHolder1_LeagueTypesDDL", config.TYPE_VALUE)
        self.select_by_value("ctl00_ContentPlaceHolder1_LeagueLevelsDDL", config.LEVEL_VALUE)
        self.select_year(year)
        
        try:
            self.wait_for((By.ID, "ctl00_ContentPlaceHolder1_LeaguesGridView"), timeout=5)
        except:
            return []
        
        league_elements = self.driver.find_elements(
            By.CSS_SELECTOR,
            "#ctl00_ContentPlaceHolder1_LeaguesGridView tbody tr td a"
        )
        
        return [(el.text.strip(), el.get_attribute("href")) for el in league_elements]
    
    def extract_teams(self, league_url: str) -> List[Tuple[str, str]]:
        """Extract team names and URLs from league page (Selenium implementation)"""
        from selenium.webdriver.common.by import By
        
        if not self.driver:
            self.start_driver()
        
        self.driver.get(league_url)
        try:
            self.wait_for((By.ID, "ctl00_ContentPlaceHolder1_LeagueTableGridView"), timeout=10)
        except:
            return []
        
        team_elements = self.driver.find_elements(
            By.CSS_SELECTOR,
            "#ctl00_ContentPlaceHolder1_LeagueTableGridView tbody tr td a"
        )
        
        return [(t.text.strip(), t.get_attribute("href")) for t in team_elements if t.text.strip()]
    
    def extract_players(self, team_url: str) -> List[Tuple[str, str]]:
        """Extract player names and URLs from team page (Selenium implementation)"""
        from selenium.webdriver.common.by import By
        
        if not self.driver:
            self.start_driver()
        
        self.driver.get(team_url)
        try:
            self.wait_for((By.ID, "ctl00_ContentPlaceHolder1_TeamPlayersGridView"), timeout=5)
        except:
            return []
        
        players = []
        rows = self.driver.find_elements(
            By.CSS_SELECTOR,
            "#ctl00_ContentPlaceHolder1_TeamPlayersGridView tbody tr"
        )
        
        for row in rows:
            try:
                name_el = row.find_element(By.CSS_SELECTOR, "td:nth-child(3) a")
                player_name = name_el.text.strip()
                player_url = name_el.get_attribute("href")
                players.append((player_name, player_url))
            except:
                continue
        
        return players

    def start_driver(self):
        """Initialize Chrome WebDriver"""
        options = Options()
        options.add_argument("--headless=new")  # Uncomment for headless mode
        options.add_argument("--start-maximized")
        options.add_experimental_option('excludeSwitches', ['enable-logging'])

        self.driver = webdriver.Chrome(
            service=Service(ChromeDriverManager().install()),
            options=options
        )
        logger.info("✅ WebDriver started successfully")
        return self.driver

    def wait_for(self, selector, timeout=20):
        """Wait for element to be present"""
        return WebDriverWait(self.driver, timeout).until(
            EC.presence_of_element_located(selector)
        )

    def select_by_value(self, element_id, value):
        """Select dropdown value"""
        try:
            sel = Select(self.wait_for((By.ID, element_id)))
            sel.select_by_value(value)
            time.sleep(1)
        except Exception as e:
            logger.error(f"Error selecting value {value} for {element_id}: {e}")

    def select_year(self, year):
        """Select specific year from dropdown"""
        try:
            sel = Select(self.wait_for((By.ID, "ctl00_ContentPlaceHolder1_YearsDDL")))
            for opt in sel.options:
                if str(year) in opt.text:
                    sel.select_by_value(opt.get_attribute("value"))
                    time.sleep(2)
                    return True
            return False
        except:
            return False

    def extract_player_profile(self, player_url: str = None, mode: str = 'search') -> Tuple[Dict, List[Dict]]:
        """Extract player profile and tournament history"""
        data = {}
        tournaments = []

        # 1. Extract player name
        try:
            data["שם שחקן"] = self.driver.find_element(
                By.CSS_SELECTOR, "div.p-profile h2"
            ).text.strip()
        except:
            data["שם שחקן"] = "Unknown"

        # 2. Extract profile fields
        fields = self.driver.find_elements(By.CSS_SELECTOR, "div.full-profile li")
        for li in fields:
            text = li.text.strip()
            if ":" in text:
                key, val = text.split(":", 1)
                key = key.strip()
                val = val.strip()

                if key.startswith("מספר שחקן פיד"):
                    try:
                        val = li.find_element(By.TAG_NAME, "a").text.strip()
                    except:
                        pass
                    data["מספר שחקן פיד"] = val
                else:
                    data[key] = val
            elif "כרטיס שחמטאי" in text:
                data["תוקף כרטיס"] = text

        # 3. Extract tournament history
        try:
            rows = self.driver.find_elements(
                By.CSS_SELECTOR,
                "#ctl00_ContentPlaceHolder1_PlayerFormView_TournamentsGridView tbody tr"
            )
            for r in rows:
                cols = r.find_elements(By.TAG_NAME, "td")
                if len(cols) >= 8:
                    tournaments.append({
                        "תאריך התחלה": cols[0].text.strip(),
                        "תאריך עדכון מד כושר": cols[1].text.strip(),
                        "תחרות": cols[2].text.strip(),
                        "משחקים": cols[3].text.strip(),
                        "נקודות": cols[4].text.strip(),
                        "רמת ביצוע": cols[5].text.strip(),
                        "תוצאה": cols[6].text.strip(),
                        "שינוי מד כושר": cols[7].text.strip()
                    })
        except Exception as e:
            logger.warning(f"Failed to extract tournaments: {e}")

        return data, tournaments

    def extract_round_games(self):
        """Extract all game data from team page"""
        all_games_data = []

        try:
            round_containers = self.driver.find_elements(
                By.XPATH, "//div[@class='s-table clearfix']/div"
            )

            for container in round_containers:
                try:
                    table = container.find_element(By.TAG_NAME, "table")
                    header_cells = table.find_elements(By.XPATH, "./thead/tr/th")

                    if len(header_cells) < 6:
                        continue

                    round_name = header_cells[0].text.strip()
                    host_team = header_cells[1].text.replace("מארחת:", "").strip()
                    host_score = header_cells[2].text.strip()
                    away_score = header_cells[4].text.strip()
                    away_team = header_cells[5].text.replace("אורחת:", "").strip()

                    rows = table.find_elements(By.XPATH, "./tbody/tr")

                    for row in rows:
                        cols = row.find_elements(By.TAG_NAME, "td")
                        if len(cols) == 6:
                            host_player_el = cols[1].find_element(By.TAG_NAME, "a")
                            away_player_el = cols[5].find_element(By.TAG_NAME, "a")

                            host_color_img = cols[1].find_element(
                                By.TAG_NAME, "img"
                            ).get_attribute("src")

                            host_is_black = "bp.png" in host_color_img
                            host_result = cols[2].text.strip()
                            away_result = cols[4].text.strip()

                            game_data = {
                                "סיבוב": round_name,
                                "מארחת": host_team,
                                "אורחת": away_team,
                                "תוצאה_מארחת_כוללת": host_score,
                                "תוצאה_אורחת_כוללת": away_score,
                                "שחקן_1": host_player_el.text.strip(),
                                "שחקן_1_קישור": host_player_el.get_attribute("href"),
                                "שחקן_2": away_player_el.text.strip(),
                                "שחקן_2_קישור": away_player_el.get_attribute("href"),
                                "צבע_שחקן_1": "שחור" if host_is_black else "לבן",
                                "צבע_שחקן_2": "לבן" if host_is_black else "שחור",
                                "נקודות_שחקן_1": host_result,
                                "נקודות_שחקן_2": away_result,
                            }
                            all_games_data.append(game_data)

                except Exception as e:
                    continue

        except Exception as e:
            logger.error(f"Failed to extract round games: {e}")

        return all_games_data

    def collect_all_data(self, years=None):
        """
        Main data collection function
        Scrapes leagues, teams, players, and games for specified years
        """
        if years is None:
            years = config.YEARS

        self.start_driver()

        try:
            os.makedirs(config.OUTPUT_DIR, exist_ok=True)

            for year in years:
                logger.info(f"\n{'=' * 60}")
                logger.info(f"PROCESSING YEAR {year}")
                logger.info(f"{'=' * 60}")

                self.driver.get(config.SEARCH_URL)

                self.select_by_value(
                    "ctl00_ContentPlaceHolder1_LeagueTypesDDL",
                    config.TYPE_VALUE
                )
                self.select_by_value(
                    "ctl00_ContentPlaceHolder1_LeagueLevelsDDL",
                    config.LEVEL_VALUE
                )

                if not self.select_year(year):
                    logger.warning(f"Year {year} not found")
                    continue

                try:
                    self.wait_for(
                        (By.ID, "ctl00_ContentPlaceHolder1_LeaguesGridView"),
                        timeout=5
                    )
                except:
                    logger.warning(f"No leagues found for year {year}")
                    continue

                league_elements = self.driver.find_elements(
                    By.CSS_SELECTOR,
                    "#ctl00_ContentPlaceHolder1_LeaguesGridView tbody tr td a"
                )

                leagues_data = [
                    (el.text.strip(), el.get_attribute("href"))
                    for el in league_elements
                ]

                if not leagues_data:
                    continue

                year_dir = os.path.join(config.OUTPUT_DIR, str(year))
                os.makedirs(year_dir, exist_ok=True)

                for league_name, league_url in leagues_data:
                    logger.info(f"\n→ League: {league_name}")
                    self.driver.get(league_url)

                    try:
                        self.wait_for(
                            (By.ID, "ctl00_ContentPlaceHolder1_LeagueTableGridView"),
                            timeout=10
                        )
                    except:
                        continue

                    team_elements = self.driver.find_elements(
                        By.CSS_SELECTOR,
                        "#ctl00_ContentPlaceHolder1_LeagueTableGridView tbody tr td a"
                    )

                    teams_data = [
                        (t.text.strip(), t.get_attribute("href"))
                        for t in team_elements if t.text.strip()
                    ]

                    for team_name, team_url in teams_data:
                        logger.info(f"   → Team: {team_name}")

                        team_dir = os.path.join(year_dir, safe_filename(team_name))
                        os.makedirs(team_dir, exist_ok=True)

                        self.driver.get(team_url)

                        try:
                            self.wait_for(
                                (By.ID, "ctl00_ContentPlaceHolder1_TeamPlayersGridView"),
                                timeout=5
                            )
                        except:
                            continue

                        # ===============================
                        # Save team games table
                        # ===============================
                        games_data = self.extract_round_games()
                        if games_data:
                            for row in games_data:
                                row["שנה"] = str(year)
                                row["ליגה"] = league_name
                                row["קבוצה"] = team_name

                            games_filename = os.path.join(team_dir, "Games_Data.csv")
                            all_keys = set().union(*(d.keys() for d in games_data))

                            with open(games_filename, "w", newline="", encoding="utf-8-sig") as f:
                                writer = csv.DictWriter(
                                    f,
                                    fieldnames=sorted(all_keys)
                                )
                                writer.writeheader()
                                writer.writerows(games_data)

                            logger.info(f"       ✅ Games saved to {games_filename}")

                        # ===============================
                        # Extract players and ratings from table
                        # ===============================
                        players_data = []

                        rows = self.driver.find_elements(
                            By.CSS_SELECTOR,
                            "#ctl00_ContentPlaceHolder1_TeamPlayersGridView tbody tr"
                        )

                        for row in rows:
                            try:
                                name_el = row.find_element(By.CSS_SELECTOR, "td:nth-child(3) a")
                                player_name = name_el.text.strip()
                                player_url = name_el.get_attribute("href")
                                player_id_el = row.find_element(By.CSS_SELECTOR, "td:nth-child(2)")
                                player_id = player_id_el.text.strip()
                                rating_el = row.find_element(By.CSS_SELECTOR, "td:nth-child(5)")
                                rating = rating_el.text.strip()

                                players_data.append({
                                    "name": player_name,
                                    "url": player_url,
                                    "rating": rating,
                                    "id": player_id
                                })
                            except:
                                continue

                        # ===============================
                        # Process players
                        # ===============================
                        for rank, pdata in enumerate(players_data, 1):
                            player_name = pdata["name"]
                            player_url = pdata["url"]
                            rating = pdata["rating"]

                            logger.info(f"       ↳ Player {rank}: {player_name}")

                            try:
                                self.driver.get(player_url)

                                try:
                                    self.wait_for((By.CSS_SELECTOR, "div.p-profile"), timeout=5)
                                except:
                                    pass

                                profile, _ = self.extract_player_profile()

                                birth_year = ""
                                club = team_name  # Use team_name (folder name) as the club for this year

                                for v in profile.values():
                                    if isinstance(v, str):
                                        m = re.search(r"\b(19|20)\d{2}\b", v)
                                        if m:
                                            birth_year = m.group(0)
                                            break

                                # Don't update club from profile - use team_name to match the folder structure

                                filename = os.path.join(
                                    team_dir,
                                    f"{rank:02d}_{safe_filename(player_name)}.csv"
                                )

                                with open(filename, "w", newline="", encoding="utf-8-sig") as f:
                                    writer = csv.DictWriter(
                                        f,
                                        fieldnames=["מספר שחקן", "שנת לידה", "מועדון", "מד כושר ישראלי", "שנת משחק"]
                                    )
                                    writer.writeheader()
                                    writer.writerow({
                                        "מספר שחקן": pdata["id"],
                                        "שנת לידה": birth_year,
                                        "מועדון": club,
                                        "מד כושר ישראלי": rating,
                                        "שנת משחק": str(year)
                                    })

                            except Exception as e:
                                logger.error(f"Error extracting {player_name}: {e}")
                                continue

        except Exception as e:
            logger.error(f"CRITICAL ERROR: {e}")
            raise

        finally:
            logger.info("🎉 Data collection completed")
            self.quit_driver()
    
    def quit_driver(self):
        """Quit the WebDriver"""
        if self.driver:
            self.driver.quit()
            logger.info("✅ WebDriver quit successfully")

