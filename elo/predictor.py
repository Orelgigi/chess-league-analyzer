"""
ELO Predictor - Main prediction class
This is a large file containing all ELO prediction logic
"""
import os
import re
import time
import csv
import logging
import math
from typing import Optional, Dict, List, Tuple
from itertools import permutations

from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from rapidfuzz import fuzz, process

from config import config
from utils import safe_filename
from scrapers.beautifulsoup_scraper import ChessScraper
from elo.models import MatchPrediction

logger = logging.getLogger(__name__)


def create_chrome_driver(headless: bool = True):
    """
    Create and return a Chrome WebDriver instance with standard configuration.
    
    This function centralizes the creation of Chrome WebDriver instances to avoid
    code duplication across the project.
    
    Args:
        headless: Whether to run in headless mode (default: True)
    
    Returns:
        Configured Chrome WebDriver instance
    
    Example:
        ```python
        driver = create_chrome_driver(headless=True)
        driver.get("https://example.com")
        # ... use driver ...
        driver.quit()
        ```
    """
    from selenium import webdriver
    from selenium.webdriver.chrome.service import Service
    from selenium.webdriver.chrome.options import Options
    from webdriver_manager.chrome import ChromeDriverManager
    
    options = Options()
    if headless:
        options.add_argument("--headless=new")
    options.add_argument("--start-maximized")
    options.add_experimental_option('excludeSwitches', ['enable-logging'])
    
    driver = webdriver.Chrome(
        service=Service(ChromeDriverManager().install()),
        options=options
    )
    
    return driver


class ELOPredictor:
    """ELO-based match prediction system"""
    
    def __init__(self, players_dir: str = config.PLAYERS_DIR, local_only: bool = False):
        self.players_dir = players_dir
        self.player_cache = {}  # Cache for loaded player data
        self.local_only = local_only
        if not local_only:
            self.scraper = ChessScraper()  # For online player search
        else:
            self.scraper = None
    
    def normalize_player_name(self, name: str) -> str:
        """Normalize player name for matching"""
        # Remove extra spaces and convert to lowercase for comparison
        return re.sub(r'\s+', ' ', name.strip())
    
    def find_player_file(self, player_name: str) -> Optional[str]:
        """Find player CSV file by trying all possible word order combinations"""
        normalized_query = self.normalize_player_name(player_name)
        
        if not os.path.exists(self.players_dir):
            logger.warning(f"Players directory {self.players_dir} does not exist!")
            return None
        
        # Get all CSV files once
        all_files = [f for f in os.listdir(self.players_dir) if f.endswith('.csv')]
        if not all_files:
            return None
        
        # Extract player names from filenames
        player_files = {}
        for filename in all_files:
            name_from_file = filename.replace('.csv', '').replace('_', ' ')
            player_files[name_from_file] = os.path.join(self.players_dir, filename)
        
        # Try exact match first
        safe_name = safe_filename(normalized_query)
        exact_path = os.path.join(self.players_dir, f"{safe_name}.csv")
        if os.path.exists(exact_path):
            return exact_path
        
        # Try all possible word order combinations for names with 2+ words
        words = normalized_query.split()
        if len(words) >= 2:
            # Generate all permutations of the words
            for perm in permutations(words):
                test_name = ' '.join(perm)
                safe_test = safe_filename(test_name)
                test_path = os.path.join(self.players_dir, f"{safe_test}.csv")
                
                if os.path.exists(test_path):
                    return test_path
                
                # Also try fuzzy match with this permutation
                matches = process.extract(
                    test_name,
                    player_files.keys(),
                    scorer=fuzz.ratio,
                    limit=1
                )
                
                if matches and matches[0][1] >= config.FUZZY_MATCH_HIGH_THRESHOLD:  # High threshold for accuracy
                    best_match = matches[0][0]
                    logger.info(f"Fuzzy match with permutation: '{player_name}' → '{best_match}' (score: {matches[0][1]})")
                    return player_files[best_match]
        
        # Last resort: try fuzzy matching with original name
        matches = process.extract(
            normalized_query,
            player_files.keys(),
            scorer=fuzz.ratio,
            limit=3
        )
        
        if matches and matches[0][1] >= config.FUZZY_MATCH_LOW_THRESHOLD:  # Lower threshold for fuzzy matching
            best_match = matches[0][0]
            logger.info(f"Fuzzy match: '{player_name}' → '{best_match}' (score: {matches[0][1]})")
            return player_files[best_match]
        
        return None
    
    def search_player_online(self, player_name: str) -> Optional[str]:
        """
        Search for player on chess.org.il and return player profile URL.
        Uses Selenium for JavaScript-based search if needed.
        Returns None if player not found.
        """
        driver = None
        try:
            logger.info(f"Searching online for player: {player_name}")
            
            # Use Selenium for search (website likely requires JavaScript)
            # Initialize driver using shared utility function
            driver = create_chrome_driver(headless=True)
            
            # Navigate to search page
            search_url = f"{config.BASE_URL}/Players/SearchPlayers.aspx"
            logger.info(f"Navigating to: {search_url}")
            driver.get(search_url)
            time.sleep(config.PAGE_LOAD_DELAY)  # Wait for page load
            
            # Find search input field by ID
            try:
                search_input = WebDriverWait(driver, 10).until(
                    EC.presence_of_element_located((By.ID, "ctl00_ContentPlaceHolder1_SearchNameBox"))
                )
                logger.info("Found search input field")
            except Exception as e:
                logger.error(f"Could not find search input field: {e}")
                return None
            
            # Enter player name and search
            try:
                search_input.clear()
                search_input.send_keys(player_name)
                logger.info(f"Entered player name: {player_name}")
                time.sleep(1)
                
                # Find and click search button by ID
                search_button = driver.find_element(By.ID, "ctl00_ContentPlaceHolder1_SearchButton")
                logger.info("Found search button")
                
                try:
                    search_button.click()
                    logger.info("Clicked search button")
                    time.sleep(config.SEARCH_RESULTS_DELAY)  # Wait for results to load
                except Exception as e:
                    logger.warning(f"Could not click search button: {e}")
                    # Try JavaScript click as fallback
                    try:
                        driver.execute_script("arguments[0].click();", search_button)
                        time.sleep(4)
                    except:
                        pass
            except Exception as e:
                logger.error(f"Error filling search form: {e}")
                return None
            
            # Look for results table by ID
            try:
                results_table = WebDriverWait(driver, 10).until(
                    EC.presence_of_element_located((By.ID, "ctl00_ContentPlaceHolder1_playersGridView"))
                )
                logger.info("Found results table")
            except Exception as e:
                logger.warning(f"Could not find results table: {e}")
                results_table = None
            
            if results_table:
                try:
                    rows = results_table.find_elements(By.TAG_NAME, "tr")[1:]  # Skip header
                    logger.info(f"Found {len(rows)} result rows")
                    
                    # Select the first link from results (instead of best match)
                    first_match = None
                    
                    for row in rows:
                        try:
                            link = row.find_element(By.TAG_NAME, "a")
                            link_text = link.text.strip()
                            if link_text:
                                # Take the first valid link
                                first_match = link
                                logger.info(f"Selected first result: '{link_text}'")
                                break
                        except:
                            continue
                    
                    if first_match:
                        player_url = first_match.get_attribute("href")
                        if not player_url.startswith("http"):
                            player_url = config.BASE_URL + player_url
                        logger.info(f"Found player online (first result): {first_match.text.strip()}")
                        print(f"   ✅ Found player online: {first_match.text.strip()}")
                        return player_url
                except Exception as e:
                    logger.warning(f"Error processing results table: {e}")
            
            # Fallback: try to find player links directly on page
            logger.info("Trying fallback: searching for player links on page...")
            try:
                player_links = driver.find_elements(By.XPATH, "//a[contains(@href, '/Players/')]")
                logger.info(f"Found {len(player_links)} player links on page")
                
                # Select the first link from results (instead of best match)
                first_match = None
                
                for link in player_links:
                    try:
                        link_text = link.text.strip()
                        if link_text:
                            # Take the first valid link
                            first_match = link
                            logger.info(f"Selected first result from fallback: '{link_text}'")
                            break
                    except:
                        continue
                
                if first_match:
                    player_url = first_match.get_attribute("href")
                    if not player_url.startswith("http"):
                        player_url = config.BASE_URL + player_url
                    logger.info(f"Found player link (first result): {first_match.text.strip()}")
                    print(f"   ✅ Found player link: {first_match.text.strip()}")
                    return player_url
            except Exception as e:
                logger.warning(f"Error in fallback search: {e}")
            
            logger.warning(f"Player not found online: {player_name}")
            return None
                
        except Exception as e:
            logger.error(f"Error searching for player online: {e}")
            import traceback
            logger.info(traceback.format_exc())
            return None
        finally:
            if driver:
                try:
                    driver.quit()
                except:
                    pass
    
    def _extract_tournaments_with_selenium(self, player_url: str, target_year: Optional[int] = None) -> List[Dict]:
        """
        Extract rating history from rating table using Selenium (for JavaScript-rendered content).
        If target_year is provided, searches for all dates from that year including pagination.
        
        The rating table has the following columns:
        - עדכון (Update): Date column (may contain text after the date)
        - מד כושר (Rating)
        - שינוי (Change)
        - רמת ביצועים (Performance level)
        - מספר משחקים (Number of games)
        - Column without header with links
        
        Args:
            player_url: URL of the player profile
            target_year: Optional year. If provided, searches for all dates from that year through all pages.
        
        Returns:
            List of rating update dictionaries. If target_year is provided, returns only matching updates from that year.
        """
        driver = None
        try:
            # Initialize driver using shared utility function
            driver = create_chrome_driver(headless=True)
            
            driver.get(player_url)
            time.sleep(config.PAGE_LOAD_DELAY)
            
            # Click on "Rating" button to switch to rating tab
            try:
                rating_button = WebDriverWait(driver, 10).until(
                    EC.presence_of_element_located((By.ID, "ctl00_ContentPlaceHolder1_PlayerFormView_ShowRatingButton"))
                )
                driver.execute_script("arguments[0].scrollIntoView(true);", rating_button)
                time.sleep(0.5)
                driver.execute_script("arguments[0].click();", rating_button)
                logger.info("Clicked on 'מד כושר' (Rating) button using JavaScript")
                time.sleep(config.RATING_BUTTON_DELAY)
            except Exception as e:
                logger.warning(f"Could not click on Rating button: {e}")
                try:
                    driver.execute_script(
                        "document.getElementById('ctl00_ContentPlaceHolder1_PlayerFormView_ShowRatingButton').click();"
                    )
                    logger.info("Clicked on 'מד כושר' button using direct JavaScript")
                    time.sleep(config.RATING_BUTTON_DELAY)
                except Exception as e2:
                    logger.warning(f"JavaScript click also failed: {e2}")
            
            tournaments = []
            found_target = False
            all_tournaments = []
            last_year_found = None
            
            # If target_year is provided, search through all pages for all dates from the target year
            if target_year:
                search_year = target_year
                logger.info(f"Searching for all rating updates from year {search_year} with pagination...")
                page_num = 1
                max_pages = config.MAX_PAGES_TO_SEARCH
                consecutive_pages_without_target = 0
                max_consecutive = config.MAX_CONSECUTIVE_PAGES_WITHOUT_TARGET
                
                while page_num <= max_pages:
                    logger.info(f"=== Processing page {page_num} ===")
                    try:
                        try:
                            table = WebDriverWait(driver, 10).until(
                                EC.presence_of_element_located((By.ID, "ctl00_ContentPlaceHolder1_PlayerFormView_RatingsRepeater_ctl00_RatingUpdatesGrid"))
                            )
                            logger.info(f"Found rating table on page {page_num}")
                        except Exception as e:
                            logger.warning(f"Rating table not found on page {page_num}: {e}")
                            try:
                                table = driver.find_element(By.CSS_SELECTOR, "table[id*='RatingUpdatesGrid']")
                                logger.info("Found rating table using alternative selector")
                            except:
                                logger.warning(f"Could not find rating table using alternative method")
                                break
                        
                        time.sleep(1)  # Short delay for table processing
                        
                        try:
                            rows = driver.find_elements(
                                By.CSS_SELECTOR,
                                "#ctl00_ContentPlaceHolder1_PlayerFormView_RatingsRepeater_ctl00_RatingUpdatesGrid tbody tr"
                            )
                            logger.info(f"Found {len(rows)} rows on page {page_num}")
                        except Exception as e:
                            logger.warning(f"Could not find table rows on page {page_num}: {e}")
                            break
                        
                        if not rows:
                            logger.info(f"No rows found in table on page {page_num}")
                            break
                        
                        page_found_match = False
                        page_min_year = None
                        row_index = 0
                        logger.info(f"Processing {len(rows)} rows on page {page_num}...")
                        for r in rows:
                            row_index += 1
                            try:
                                cols = r.find_elements(By.TAG_NAME, "td")
                                if len(cols) < 6:
                                    continue
                                
                                try:
                                    date_str = cols[0].text.strip()
                                except Exception as e:
                                    continue
                                
                                if "התחרות לא תחושב למד כושר" in date_str:
                                    continue
                                
                                date_match = re.search(r'(\d{1,2})[/-](\d{1,2})[/-](\d{4})', date_str)
                                if date_match:
                                    day, month, year = date_match.groups()
                                    day = int(day)
                                    month = int(month)
                                    year = int(year)
                                    
                                    if page_min_year is None or year < page_min_year:
                                        page_min_year = year
                                    
                                    try:
                                        rating = cols[1].text.strip() if len(cols) > 1 else ""
                                        all_tournaments.append({
                                            "עדכון": date_str,
                                            "מד כושר": rating,
                                            "שינוי": cols[2].text.strip() if len(cols) > 2 else "",
                                            "רמת ביצועים": cols[3].text.strip() if len(cols) > 3 else "",
                                            "מספר משחקים": cols[4].text.strip() if len(cols) > 4 else "",
                                            "קישורים": cols[5].text.strip() if len(cols) > 5 else "",
                                            "_year": year,
                                            "_date": (year, month, day)
                                        })
                                    except Exception as e:
                                        continue
                                    
                                    if year == search_year:
                                        try:
                                            rating = cols[1].text.strip() if len(cols) > 1 else ""
                                            performance = cols[3].text.strip() if len(cols) > 3 else ""
                                            tournaments.append({
                                                "עדכון": date_str,
                                                "מד כושר": rating,
                                                "שינוי": cols[2].text.strip() if len(cols) > 2 else "",
                                                "רמת ביצועים": performance,
                                                "מספר משחקים": cols[4].text.strip() if len(cols) > 4 else "",
                                                "קישורים": cols[5].text.strip() if len(cols) > 5 else "",
                                                "_year": year,
                                                "_date": (year, month, day)
                                            })
                                            page_found_match = True
                                            found_target = True
                                            consecutive_pages_without_target = 0
                                        except Exception as e:
                                            continue
                                else:
                                    break
                            except Exception as e:
                                continue
                        
                        if page_min_year is not None:
                            if last_year_found is None or page_min_year < last_year_found:
                                last_year_found = page_min_year
                        
                        if page_found_match:
                            consecutive_pages_without_target = 0
                        else:
                            if page_min_year is not None and page_min_year < search_year:
                                consecutive_pages_without_target += 1
                                if found_target and consecutive_pages_without_target >= max_consecutive:
                                    logger.info(f"Found target year {search_year} earlier, but now seeing years < {search_year} for {consecutive_pages_without_target} consecutive pages. Stopping search.")
                                    break
                            elif not found_target:
                                consecutive_pages_without_target = 0
                        
                        # Navigate to next page
                        page_navigated = False
                        if not found_target or (found_target and consecutive_pages_without_target < max_consecutive):
                            logger.info(f"Attempting to navigate to next page from page {page_num}...")
                            try:
                                all_rows = driver.find_elements(
                                    By.CSS_SELECTOR,
                                    "#ctl00_ContentPlaceHolder1_PlayerFormView_RatingsRepeater_ctl00_RatingUpdatesGrid tr"
                                )
                                
                                if not all_rows:
                                    break
                                
                                pagination_row = all_rows[-1]
                                tds = pagination_row.find_elements(By.TAG_NAME, "td")
                                if not tds:
                                    break
                                
                                page_links = []
                                for td in tds:
                                    try:
                                        try:
                                            inner_table = td.find_element(By.TAG_NAME, "table")
                                            inner_tds = inner_table.find_elements(By.TAG_NAME, "td")
                                            for inner_td in inner_tds:
                                                try:
                                                    link = inner_td.find_element(By.TAG_NAME, "a")
                                                    page_links.append(link)
                                                except:
                                                    continue
                                        except:
                                            try:
                                                direct_links = td.find_elements(By.TAG_NAME, "a")
                                                page_links.extend(direct_links)
                                            except:
                                                continue
                                    except:
                                        continue
                                
                                if not page_links:
                                    try:
                                        row_links = pagination_row.find_elements(By.TAG_NAME, "a")
                                        page_links.extend(row_links)
                                    except:
                                        pass
                                
                                if not page_links:
                                    break
                                
                                next_page_num = None
                                current_page_link = None
                                all_page_numbers = []
                                
                                for link in page_links:
                                    try:
                                        link_text = link.text.strip()
                                        if link_text.isdigit():
                                            link_num = int(link_text)
                                            all_page_numbers.append(link_num)
                                            
                                            try:
                                                parent = link.find_element(By.XPATH, "..")
                                                parent_tag = parent.tag_name
                                                parent_class = parent.get_attribute("class") or ""
                                                link_class = link.get_attribute("class") or ""
                                                is_disabled = "disabled" in link_class.lower() or link.get_attribute("disabled") is not None
                                                
                                                if parent_tag == "span" or "current" in parent_class.lower() or "active" in parent_class.lower() or is_disabled:
                                                    if link_num == page_num:
                                                        current_page_link = link_num
                                            except:
                                                pass
                                            
                                            if link_num > page_num:
                                                if next_page_num is None or link_num < next_page_num:
                                                    next_page_num = link_num
                                    except:
                                        continue
                                
                                if next_page_num is None:
                                    if current_page_link is not None:
                                        next_page_num = current_page_link + 1
                                    elif all_page_numbers:
                                        max_page = max(all_page_numbers)
                                        if max_page > page_num:
                                            next_page_num = page_num + 1
                                        else:
                                            break
                                    else:
                                        break
                                
                                clicked = False
                                
                                if next_page_num is not None:
                                    for link in page_links:
                                        try:
                                            link_text = link.text.strip()
                                            if link_text == str(next_page_num):
                                                link_class = link.get_attribute("class") or ""
                                                is_disabled = "disabled" in link_class.lower() or link.get_attribute("disabled") is not None
                                                if not is_disabled:
                                                    try:
                                                        link.click()
                                                        time.sleep(config.PAGINATION_DELAY)
                                                        page_num = next_page_num
                                                        clicked = True
                                                        break
                                                    except:
                                                        try:
                                                            driver.execute_script("arguments[0].click();", link)
                                                            time.sleep(config.PAGINATION_DELAY)
                                                            page_num = next_page_num
                                                            clicked = True
                                                            break
                                                        except:
                                                            pass
                                        except:
                                            continue
                                    
                                    if not clicked:
                                        for link in page_links:
                                            try:
                                                link_text = link.text.strip().lower()
                                                if link_text in ["הבא", "next", ">", "»", "→"]:
                                                    link_class = link.get_attribute("class") or ""
                                                    is_disabled = "disabled" in link_class.lower() or link.get_attribute("disabled") is not None
                                                    if not is_disabled:
                                                        try:
                                                            link.click()
                                                            time.sleep(config.PAGINATION_DELAY)
                                                            page_num += 1
                                                            clicked = True
                                                            break
                                                        except:
                                                            try:
                                                                driver.execute_script("arguments[0].click();", link)
                                                                time.sleep(config.PAGINATION_DELAY)
                                                                page_num += 1
                                                                clicked = True
                                                                break
                                                            except:
                                                                pass
                                            except:
                                                continue
                                
                                if not clicked:
                                    for link in page_links:
                                        try:
                                            link_text = link.text.strip()
                                            if link_text in ["...", "…", ". . ."] or "..." in link_text or "…" in link_text:
                                                link_class = link.get_attribute("class") or ""
                                                is_disabled = "disabled" in link_class.lower() or link.get_attribute("disabled") is not None
                                                if not is_disabled:
                                                    href = link.get_attribute("href") or ""
                                                    page_match = re.search(r"Page\$(\d+)", href)
                                                    if page_match:
                                                        target_page = int(page_match.group(1))
                                                        if target_page > page_num:
                                                            try:
                                                                link.click()
                                                                time.sleep(config.PAGINATION_DELAY)
                                                                page_num = target_page
                                                                clicked = True
                                                                page_navigated = True
                                                                break
                                                            except:
                                                                try:
                                                                    driver.execute_script("arguments[0].click();", link)
                                                                    time.sleep(config.PAGINATION_DELAY)
                                                                    page_num = target_page
                                                                    clicked = True
                                                                    page_navigated = True
                                                                    break
                                                                except:
                                                                    pass
                                        except:
                                            continue
                                
                                if clicked:
                                    page_navigated = True
                                else:
                                    break
                            except Exception as e:
                                logger.warning(f"Could not find pagination: {e}")
                                break
                        
                        if page_navigated:
                            continue
                        else:
                            break
                            
                    except Exception as e:
                        import traceback
                        logger.warning(f"Error processing page {page_num}: {e}")
                        break
                
                if not found_target:
                    if all_tournaments:
                        for tour in all_tournaments:
                            tour.pop('_year', None)
                            tour.pop('_date', None)
                        return all_tournaments
                else:
                    for tour in tournaments:
                        tour.pop('_year', None)
                        tour.pop('_date', None)
                
            else:
                # Extract all rating updates from first page only
                try:
                    try:
                        table = WebDriverWait(driver, 10).until(
                            EC.presence_of_element_located((By.ID, "ctl00_ContentPlaceHolder1_PlayerFormView_RatingsRepeater_ctl00_RatingUpdatesGrid"))
                        )
                    except:
                        table = driver.find_element(By.CSS_SELECTOR, "table[id*='RatingUpdatesGrid']")
                    
                    rows = driver.find_elements(
                        By.CSS_SELECTOR,
                        "#ctl00_ContentPlaceHolder1_PlayerFormView_RatingsRepeater_ctl00_RatingUpdatesGrid tbody tr"
                    )
                    for r in rows:
                        cols = r.find_elements(By.TAG_NAME, "td")
                        if len(cols) >= 6:
                            tournaments.append({
                                "עדכון": cols[0].text.strip(),
                                "מד כושר": cols[1].text.strip(),
                                "שינוי": cols[2].text.strip(),
                                "רמת ביצועים": cols[3].text.strip(),
                                "מספר משחקים": cols[4].text.strip(),
                                "קישורים": cols[5].text.strip() if len(cols) > 5 else ""
                            })
                except Exception as e:
                    logger.warning(f"Could not extract rating updates: {e}")
            
            return tournaments
        except Exception as e:
            logger.error(f"Error extracting tournaments with Selenium: {e}")
            return []
        finally:
            if driver:
                try:
                    driver.quit()
                except:
                    pass
    
    def get_player_elo_from_website(self, player_name: str, target_year: int) -> Optional[float]:
        """
        Get player's ELO rating from chess.org.il website.
        Searches for player and extracts ELO for the specified year.
        Uses Selenium to extract tournament history if needed.
        Also saves the found data to CSV file.
        """
        result = self.get_player_elo_from_website_with_details(player_name, target_year)
        if result:
            rating, date_str, year_found = result
            # Save to CSV - use target_year as the game year (not lookup_year)
            self.save_player_rating_to_csv(player_name, target_year, rating, date_str)
            return rating
        return None
    
    def get_player_elo_from_website_with_details(self, player_name: str, target_year: int) -> Optional[Tuple[float, str, int]]:
        """
        Get player's ELO rating from chess.org.il website with details.
        Returns tuple of (rating, date_str, year_found) or None.
        """
        try:
            # Search for player
            player_url = self.search_player_online(player_name)
            if not player_url:
                return None
            
            # Search directly for the target year (not target_year - 1)
            # If we want rating for year 2016, we search for dates from 2016
            lookup_year = target_year
            
            # Always use Selenium for thorough search through all pages
            # BeautifulSoup only shows first page which may miss the target year
            logger.info(f"Using Selenium to search for tournaments from year {lookup_year} (searching all pages)...")
            tournaments = self._extract_tournaments_with_selenium(player_url, target_year=target_year)
            
            if not tournaments:
                logger.warning(f"No tournament history found for {player_name} from year {lookup_year}")
                return None
            
            # Collect all tournaments from the lookup year and find the earliest date
            logger.info(f"Searching for ELO in {len(tournaments)} tournaments from year {lookup_year}...")
            year_tournaments = []
            
            for tournament in tournaments:
                # Try both key names (BeautifulSoup uses 'תאריך עדכון מד כושר', Selenium uses 'עדכון')
                # Note: These are Hebrew field names from the website data structure
                date_str = tournament.get('תאריך עדכון מד כושר', '') or tournament.get('עדכון', '')
                
                if not date_str:
                    logger.debug(f"Tournament has no date, skipping: {tournament}")
                    continue
                
                # Extract year from date string
                year_match = re.search(r'\d{4}', date_str)
                if not year_match:
                    logger.debug(f"Could not extract year from date: '{date_str}'")
                    continue
                
                tournament_year = int(year_match.group())
                logger.debug(f"Checking tournament from year {tournament_year}, looking for {lookup_year}")
                
                # Check if this tournament is from the lookup year
                if tournament_year == lookup_year:
                    # Extract full date (day/month/year) for sorting
                    date_match = re.search(r'(\d{1,2})[/-](\d{1,2})[/-](\d{4})', date_str)
                    if date_match:
                        day, month, year = date_match.groups()
                        day = int(day)
                        month = int(month)
                        year = int(year)
                        
                        # Use rating column - prefer performance rating if available, otherwise use Israeli rating
                        # Performance rating is closer to FIDE ELO than Israeli rating
                        performance_str = tournament.get('רמת ביצועים', '').strip()
                        rating_str = performance_str if performance_str else tournament.get('מד כושר', '').strip() or tournament.get('מד כושר ישראלי', '').strip()
                        if rating_str:
                            try:
                                rating = float(rating_str)
                                # Accept all ratings including 0 (some tournaments may have 0 rating)
                                # Store tournament with parsed date for sorting
                                year_tournaments.append({
                                    'date': (year, month, day),  # Tuple for easy sorting
                                    'date_str': date_str,
                                    'rating': rating,
                                    'tournament': tournament
                                })
                                logger.info(f"Found tournament from {lookup_year}: {day}/{month}/{year}, rating: {rating}")
                            except ValueError as e:
                                logger.warning(f"Could not convert rating '{rating_str}' to float: {e}")
                                continue
                        else:
                            logger.debug(f"Tournament from {day}/{month}/{year} has no rating, skipping")
            
            # If we found tournaments from the lookup year, find the earliest one
            if year_tournaments:
                # Sort by date (earliest first): (year, month, day)
                year_tournaments.sort(key=lambda x: x['date'])
                earliest = year_tournaments[0]
                
                logger.info(f"✓✓✓ Found earliest ELO from website for {player_name} in {lookup_year}: {earliest['rating']} (date: {earliest['date_str']}) ✓✓✓")
                # Cache the result
                cache_key = f"{player_name}_{lookup_year}"
                self.player_cache[cache_key] = earliest['rating']
                
                return (earliest['rating'], earliest['date_str'], lookup_year)
            
            # If exact year not found, try to find closest previous year
            logger.info("Exact year not found, searching for closest previous year...")
            best_year = None
            best_rating = None
            best_date = None
            best_date_tuple = None  # For sorting by date within the same year
            
            # Search through all tournaments to find the closest previous year
            for tournament in tournaments:
                # Try both key names
                date_str = tournament.get('תאריך עדכון מד כושר', '') or tournament.get('עדכון', '')
                # Use rating column - prefer performance rating if available, otherwise use Israeli rating
                # Performance rating is closer to FIDE ELO than Israeli rating
                performance_str = tournament.get('רמת ביצועים', '').strip()
                rating_str = performance_str if performance_str else tournament.get('מד כושר', '').strip() or tournament.get('מד כושר ישראלי', '').strip()
                
                if rating_str:
                    # Extract year from date
                    year_match = re.search(r'\d{4}', date_str)
                    if year_match:
                        year = int(year_match.group())
                        if year < target_year:
                            try:
                                rating = float(rating_str)
                                # Extract full date for sorting
                                date_match = re.search(r'(\d{1,2})[/-](\d{1,2})[/-](\d{4})', date_str)
                                if date_match:
                                    day, month, year_from_date = date_match.groups()
                                    date_tuple = (int(year_from_date), int(month), int(day))
                                    
                                    # Accept the value as-is, even if it's 0 (don't filter it out)
                                    # Find the year closest to target_year (but smaller)
                                    if best_year is None or (year > best_year) or (year == best_year and (best_date_tuple is None or date_tuple > best_date_tuple)):
                                        best_year = year
                                        best_rating = rating
                                        best_date = date_str
                                        best_date_tuple = date_tuple
                                        logger.info(f"Found closer previous year: {year} (date: {date_str}, rating: {rating})")
                            except ValueError as e:
                                logger.debug(f"Could not convert rating '{rating_str}' to float: {e}")
                                continue
            
            if best_rating is not None:
                logger.info(f"Using ELO from website for {player_name} from {best_year}: {best_rating} (date: {best_date})")
                cache_key = f"{player_name}_{lookup_year}"
                self.player_cache[cache_key] = best_rating
                return (best_rating, best_date or '', best_year)
            
            logger.warning(f"No ELO found on website for {player_name} in year {lookup_year} (searched through {len(tournaments)} tournaments)")
            return None
            
        except Exception as e:
            logger.error(f"Error getting ELO from website for {player_name}: {e}")
            return None
    
    def save_player_rating_to_csv(self, player_name: str, year: int, rating: float, date_str: str = ""):
        """
        Save player rating to CSV file. Creates file if it doesn't exist.
        Copies 'שנת לידה' and 'מספר שחקן' from existing row if available.
        Sets 'מועדון' to 'לא ידוע'.
        """
        try:
            # Ensure players directory exists
            os.makedirs(self.players_dir, exist_ok=True)
            
            # Get safe filename
            safe_name = safe_filename(player_name)
            filepath = os.path.join(self.players_dir, f"{safe_name}.csv")
            
            # Read existing file if it exists
            rows = []
            fieldnames = ['מד כושר ישראלי', 'מועדון', 'מספר שחקן', 'שנת לידה', 'שנת משחק']
            birth_year = ""
            player_number = ""
            
            if os.path.exists(filepath):
                try:
                    with open(filepath, 'r', encoding='utf-8-sig') as f:
                        reader = csv.DictReader(f)
                        rows = list(reader)
                        # Get fieldnames from existing file
                        if reader.fieldnames:
                            fieldnames = list(reader.fieldnames)
                            # Remove player name field if it exists (not needed in CSV)
                            if 'שם שחקן' in fieldnames:
                                fieldnames.remove('שם שחקן')
                            # Ensure all required fields exist
                            for field in ['מד כושר ישראלי', 'מועדון', 'מספר שחקן', 'שנת לידה', 'שנת משחק']:
                                if field not in fieldnames:
                                    fieldnames.append(field)
                        
                        # Get data from second row (index 1) if available, otherwise from first row
                        if len(rows) >= 2:
                            second_row = rows[1]
                            birth_year = second_row.get('שנת לידה', '').strip()
                            player_number = second_row.get('מספר שחקן', '').strip()
                        elif len(rows) >= 1:
                            first_row = rows[0]
                            birth_year = first_row.get('שנת לידה', '').strip()
                            player_number = first_row.get('מספר שחקן', '').strip()
                except Exception as e:
                    logger.warning(f"Error reading existing file {filepath}: {e}")
                    rows = []
            
            # Remove player name field from all rows if it exists
            for row in rows:
                row.pop('שם שחקן', None)
            
            # Check if this year already exists
            year_exists = False
            for row in rows:
                year_str = row.get('שנת משחק', '').strip()
                if year_str and str(year) == year_str:
                    # Update existing row
                    row['מד כושר ישראלי'] = str(int(rating)) if rating else ''
                    year_exists = True
                    logger.info(f"Updated existing row for {player_name} year {year}")
                    break
            
            # If year doesn't exist, add new row
            if not year_exists:
                new_row = {
                    'מד כושר ישראלי': str(int(rating)) if rating else '',
                    'מועדון': 'לא ידוע',
                    'מספר שחקן': player_number,
                    'שנת לידה': birth_year,
                    'שנת משחק': str(year)
                }
                rows.append(new_row)
                logger.info(f"Added new row for {player_name} year {year}")
            
            # Sort by year
            try:
                rows.sort(key=lambda x: int(x.get('שנת משחק', '0') or '0'))
            except:
                pass
            
            # Write back to file
            with open(filepath, 'w', newline='', encoding='utf-8-sig') as f:
                writer = csv.DictWriter(f, fieldnames=fieldnames)
                writer.writeheader()
                writer.writerows(rows)
            
            logger.info(f"✅ Saved rating for {player_name} year {year} to {filepath}")
            
        except Exception as e:
            logger.error(f"Error saving player rating to CSV for {player_name}: {e}")
            import traceback
            logger.error(traceback.format_exc())
    
    def get_player_elo(self, player_name: str, target_year: int, local_only: bool = False) -> Optional[float]:
        """
        Get player's ELO rating for a specific year.
        If target_year is 2022, returns ELO from 2021 (end of previous season).
        
        Args:
            player_name: Player name
            target_year: Year of the match
            local_only: If True, only search in local files (no internet)
        """
        # Get the year to look for (target_year - 1 for end of previous season)
        lookup_year = target_year - 1
        
        # Check cache first
        cache_key = f"{player_name}_{lookup_year}"
        if cache_key in self.player_cache:
            return self.player_cache[cache_key]
        
        # Find player file
        player_file = self.find_player_file(player_name)
        if not player_file:
            logger.warning(f"Player file not found locally for: {player_name}")
            if not local_only:
                logger.info(f"Attempting to search online for: {player_name}")
                # Try to get ELO from website
                online_elo = self.get_player_elo_from_website(player_name, target_year)
                if online_elo:
                    return online_elo
            return None
        
        try:
            # Read player data
            with open(player_file, 'r', encoding='utf-8-sig') as f:
                reader = csv.DictReader(f)
                rows = list(reader)
            
            # Find ELO for the lookup year
            for row in rows:
                year_str = str(row.get('שנת משחק', ''))
                try:
                    year = int(year_str)
                    if year == lookup_year:
                        # Get Israeli rating - in local mode, use it directly as ELO
                        # In non-local mode, try to get ELO (FIDE) from website first
                        israeli_rating_str = row.get('מד כושר ישראלי', '').strip()
                        if israeli_rating_str:
                            israeli_rating = float(israeli_rating_str)
                            if israeli_rating > 0:  # Valid rating
                                # In local mode, use Israeli rating directly as ELO
                                if local_only:
                                    elo = israeli_rating
                                    self.player_cache[cache_key] = elo
                                    logger.debug(f"Using Israeli rating as ELO (local mode) for {player_name} in {lookup_year}: {elo}")
                                    return elo
                                
                                # In non-local mode, try to get ELO (FIDE) from website using performance rating
                                try:
                                    # Get tournaments from website to find performance rating (closer to FIDE ELO)
                                    result = self.get_player_elo_from_website_with_details(player_name, target_year)
                                    if result:
                                        elo, date_str, year_found = result
                                        self.player_cache[cache_key] = elo
                                        logger.debug(f"Found ELO (FIDE) for {player_name} in {lookup_year}: {elo} (from website)")
                                        return elo
                                except Exception as e:
                                    logger.debug(f"Could not get ELO from website for {player_name}: {e}")
                                
                                # Fallback: use Israeli rating as ELO
                                elo = israeli_rating
                                self.player_cache[cache_key] = elo
                                logger.debug(f"Using Israeli rating as ELO for {player_name} in {lookup_year}: {elo}")
                                return elo
                except (ValueError, KeyError):
                    continue
            
            # If exact year not found, try to find closest previous year in local data
            # Sort rows by year and find the closest previous year
            available_years = []
            for row in rows:
                year_str = str(row.get('שנת משחק', ''))
                try:
                    year = int(year_str)
                    israeli_rating_str = row.get('מד כושר ישראלי', '').strip()
                    if israeli_rating_str and float(israeli_rating_str) > 0:
                        available_years.append((year, float(israeli_rating_str)))
                except (ValueError, KeyError):
                    continue
            
            # Find closest previous year
            if available_years:
                available_years.sort(reverse=True)  # Sort descending
                for year, israeli_rating in available_years:
                    if year <= lookup_year:
                        # Use Israeli rating as ELO (closest available)
                        elo = israeli_rating
                        self.player_cache[cache_key] = elo
                        logger.debug(f"Using closest available year {year} for {player_name} in {lookup_year}: {elo}")
                        return elo
            
            # If no local data found and NOT local_only, try online
            if not local_only:
                logger.warning(f"No ELO found for {player_name} in year {lookup_year}, searching for closest year...")
                # If no ELO found in local files, try online search
                logger.warning(f"No ELO data found locally for {player_name}, searching online...")
                online_elo = self.get_player_elo_from_website(player_name, target_year)
                if online_elo:
                    return online_elo
            
            logger.debug(f"No ELO data found for {player_name} in year {lookup_year}")
            return None
            
        except Exception as e:
            logger.error(f"Error reading player file {player_file}: {e}")
            return None
    
    def calculate_draw_rate(self, elo1: float, elo2: float) -> float:
        """
        Calculate expected draw rate based on average ELO and ELO difference.
        Higher rated players tend to draw more often.
        Larger ELO differences result in fewer draws.
        
        Based on actual data analysis:
        - Draw rate decreases as ELO difference increases
        - Draw rate increases as average ELO increases
        """
        avg_elo = (elo1 + elo2) / 2
        elo_diff_abs = abs(elo1 - elo2)
        
        # Base draw rate based on average ELO (smooth interpolation)
        # Data shows: 1800-2200: 32.4%, 2200-2400: 39.5%, 2400-2600: 42.6%, 2600+: 55.8%
        if avg_elo < 1800:
            base_draw_rate = 0.25
        elif avg_elo < 2200:
            # Linear interpolation between 25% (at 1800) and 32.4% (at 2200)
            base_draw_rate = 0.25 + (0.324 - 0.25) * (avg_elo - 1800) / (2200 - 1800)
        elif avg_elo < 2400:
            # Linear interpolation between 32.4% (at 2200) and 39.5% (at 2400)
            base_draw_rate = 0.324 + (0.395 - 0.324) * (avg_elo - 2200) / (2400 - 2200)
        elif avg_elo < 2600:
            # Linear interpolation between 39.5% (at 2400) and 42.6% (at 2600)
            base_draw_rate = 0.395 + (0.426 - 0.395) * (avg_elo - 2400) / (2600 - 2400)
        else:
            # For 2600+, use interpolation towards 55.8% (at 2700+)
            if avg_elo < 2700:
                base_draw_rate = 0.426 + (0.558 - 0.426) * (avg_elo - 2600) / (2700 - 2600)
            else:
                base_draw_rate = 0.558
        
        # Adjust for ELO difference
        # Data shows: 0-50: 49.9%, 50-100: 47.7%, 100-150: 43.1%, 150-200: 38.6%, 200-300: 31.3%, 300+: 15.2%
        # Use exponential decay model: draw_rate = base * exp(-k * elo_diff)
        # Fit to data points
        if elo_diff_abs < 50:
            # Small difference: minimal reduction
            reduction_factor = 1.0 - 0.0 * (elo_diff_abs / 50)
        elif elo_diff_abs < 100:
            # 50-100: reduce from 49.9% to 47.7% (about 4.4% reduction)
            reduction_factor = 1.0 - 0.044 * ((elo_diff_abs - 50) / 50)
        elif elo_diff_abs < 150:
            # 100-150: reduce from 47.7% to 43.1% (about 9.6% reduction)
            reduction_factor = 0.956 - 0.096 * ((elo_diff_abs - 100) / 50)
        elif elo_diff_abs < 200:
            # 150-200: reduce from 43.1% to 38.6% (about 10.4% reduction)
            reduction_factor = 0.860 - 0.104 * ((elo_diff_abs - 150) / 50)
        elif elo_diff_abs < 300:
            # 200-300: reduce from 38.6% to 31.3% (about 18.9% reduction)
            reduction_factor = 0.756 - 0.189 * ((elo_diff_abs - 200) / 100)
        elif elo_diff_abs < 500:
            # 300-500: reduce from 31.3% to 15.2% (about 51.4% reduction)
            # Linear interpolation
            reduction_factor = 0.567 - 0.415 * ((elo_diff_abs - 300) / 200)
        else:
            # 500+: very large difference, minimal draw rate
            reduction_factor = 0.152 * math.exp(-0.002 * (elo_diff_abs - 500))
        
        # Apply reduction factor
        draw_rate = base_draw_rate * reduction_factor
        
        # Ensure reasonable bounds (between 0.10 and 0.60)
        draw_rate = max(0.10, min(0.60, draw_rate))
        
        return draw_rate
    
    def predict_match(
        self,
        player1_name: str,
        player2_name: str,
        player1_is_white: bool,
        year: int,
        local_only: bool = False
    ) -> Optional[MatchPrediction]:
        """
        Predict match outcome based on ELO ratings.
        
        Args:
            player1_name: Name of first player
            player2_name: Name of second player
            player1_is_white: True if player1 plays white
            year: Year of the match (will use ELO from year-1)
            local_only: If True, only use local data (no internet)
        
        Returns:
            MatchPrediction with win/draw probabilities
        """
        # Get ELO ratings
        elo1 = self.get_player_elo(player1_name, year, local_only=local_only)
        elo2 = self.get_player_elo(player2_name, year, local_only=local_only)
        
        if elo1 is None or elo2 is None:
            logger.error(f"Could not find ELO for both players. Player1: {elo1}, Player2: {elo2}")
            return None
        
        # Adjust for color advantage
        if player1_is_white:
            elo1_adjusted = elo1 + config.ELO_WHITE_BONUS
            elo2_adjusted = elo2
        else:
            elo1_adjusted = elo1
            elo2_adjusted = elo2 + config.ELO_WHITE_BONUS
        
        # Calculate ELO difference
        elo_diff = elo2_adjusted - elo1_adjusted
        
        # Calculate expected score for player1 (standard ELO formula)
        expected_score_player1 = 1 / (1 + 10 ** (elo_diff / config.K_FACTOR))
        
        # Calculate draw rate
        draw_rate = self.calculate_draw_rate(elo1, elo2)
        
        # Calculate win probabilities (accounting for draws)
        # Expected score formula: E = P(win) + 0.5 * P(draw)
        # Therefore: P(win) = E - 0.5 * P(draw)
        # Minimum win probability for each player (realistic minimum)
        
        # Calculate raw win probabilities
        prob_player1_win_raw = expected_score_player1 - 0.5 * draw_rate
        prob_player2_win_raw = (1 - expected_score_player1) - 0.5 * draw_rate
        
        # Ensure minimum chance for each player (realistic minimum)
        prob_player1_win = max(config.MIN_WIN_PROB, prob_player1_win_raw)
        prob_player2_win = max(config.MIN_WIN_PROB, prob_player2_win_raw)
        prob_draw = draw_rate
        
        # Normalize to ensure probabilities sum to 1
        total = prob_player1_win + prob_player2_win + prob_draw
        if total > 0:
            prob_player1_win /= total
            prob_player2_win /= total
            prob_draw /= total
        
        return MatchPrediction(
            player1_win_prob=prob_player1_win,
            player2_win_prob=prob_player2_win,
            draw_prob=prob_draw,
            player1_elo=elo1,
            player2_elo=elo2,
            elo_difference=abs(elo_diff),
            year_used=year - 1  # Year from which ELO was taken
        )

