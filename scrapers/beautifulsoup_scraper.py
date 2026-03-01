"""
BeautifulSoup-based scraper for chess.org.il
"""
import requests
from bs4 import BeautifulSoup
from typing import List, Tuple, Dict
import logging
import time
from functools import wraps

from config import config
from scrapers.base_scraper import BaseScraper

logger = logging.getLogger(__name__)


def retry_on_failure(max_attempts: int = 3):
    """
    Decorator that automatically retries a function on failure.
    Uses exponential backoff between retry attempts.
    
    Args:
        max_attempts: Maximum number of retry attempts (default: 3)
        
    Returns:
        Decorator function that wraps the original function with retry logic
    """
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            for attempt in range(max_attempts):
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    if attempt == max_attempts - 1:
                        # Last attempt failed, raise the exception
                        logger.error(f"Failed after {max_attempts} attempts: {e}")
                        raise
                    # Wait before retrying with exponential backoff (2^attempt seconds)
                    logger.warning(f"Attempt {attempt + 1} failed, retrying...")
                    time.sleep(2 ** attempt)
            return None
        return wrapper
    return decorator


class ChessScraper(BaseScraper):
    """
    Fast web scraper using requests library and BeautifulSoup parser.
    Suitable for static HTML pages that don't require JavaScript rendering.
    """

    def __init__(self):
        """Initialize scraper with HTTP session and user agent header"""
        super().__init__()
        self.session = requests.Session()
        # Set user agent to mimic a real browser
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        })

    @retry_on_failure()
    def get_page(self, url: str) -> BeautifulSoup:
        """
        Fetch HTML page and parse it with BeautifulSoup.
        Automatically retries on failure using the retry decorator.
        
        Args:
            url: URL to fetch
            
        Returns:
            BeautifulSoup object representing the parsed HTML
        """
        response = self.session.get(url, timeout=config.REQUEST_TIMEOUT)
        response.raise_for_status()  # Raise exception for HTTP errors
        return BeautifulSoup(response.content, 'html.parser')

    def extract_leagues(self, year: int) -> List[Tuple[str, str]]:
        """Extract league names and URLs for a specific year"""
        soup = self.get_page(config.SEARCH_URL)
        leagues = []

        # Find the leagues table by its ID
        table = soup.find('table', id='ctl00_ContentPlaceHolder1_LeaguesGridView')
        if table:
            # Iterate through table rows, skipping the header row (index 0)
            for row in table.find_all('tr')[1:]:
                link = row.find('a')
                if link:
                    # Extract league name and construct full URL
                    leagues.append((link.text.strip(), config.BASE_URL + link['href']))

        return leagues

    def extract_teams(self, league_url: str) -> List[Tuple[str, str]]:
        """Extract team names and URLs from league page"""
        soup = self.get_page(league_url)
        teams = []

        table = soup.find('table', id='ctl00_ContentPlaceHolder1_LeagueTableGridView')
        if table:
            for link in table.find_all('a'):
                if link.text.strip():
                    teams.append((link.text.strip(), config.BASE_URL + link['href']))

        return teams

    def extract_players(self, team_url: str) -> List[Tuple[str, str]]:
        """Extract player names and URLs from team page"""
        soup = self.get_page(team_url)
        players = []

        table = soup.find('table', id='ctl00_ContentPlaceHolder1_TeamPlayersGridView')
        if table:
            for row in table.find_all('tr')[1:]:
                cells = row.find_all('td')
                if len(cells) >= 2:
                    link = cells[1].find('a')
                    if link:
                        players.append((link.text.strip(), config.BASE_URL + link['href']))

        return players

    def extract_player_profile(self, player_url: str, mode: str = 'search') -> Tuple[Dict, List[Dict]]:
        """
        Extract player profile and tournament history
        
        Args:
            player_url: URL of the player profile
            mode: 'search' to extract tournaments, otherwise return only profile
        
        Returns:
            Tuple of (profile_dict, tournaments_list)
        """
        soup = self.get_page(player_url)
        profile = {}
        tournaments = []

        # Extract profile header
        header = soup.find('div', class_='p-profile')
        if header:
            h2 = header.find('h2')
            if h2:
                profile['שם שחקן'] = h2.text.strip()

        # Extract profile fields
        profile_list = soup.find('div', class_='full-profile')
        if profile_list:
            for li in profile_list.find_all('li'):
                text = li.text.strip()
                if ':' in text:
                    key, val = text.split(':', 1)
                    profile[key.strip()] = val.strip()

        # Extract tournament history only if mode is 'search'
        # Tournament table contains: start date, rating update date, tournament name,
        # games played, points, performance rating, result, rating change
        if mode == 'search':
            tourney_table = soup.find('table', id='ctl00_ContentPlaceHolder1_PlayerFormView_TournamentsGridView')
            if tourney_table:
                # Skip header row and extract data from each tournament row
                for row in tourney_table.find_all('tr')[1:]:
                    cols = row.find_all('td')
                    if len(cols) >= 8:  # Ensure we have all required columns
                        tournaments.append({
                            'תאריך התחלה': cols[0].text.strip(),  # Start date
                            'תאריך עדכון מד כושר': cols[1].text.strip(),  # Rating update date
                            'תחרות': cols[2].text.strip(),  # Tournament name
                            'משחקים': cols[3].text.strip(),  # Games played
                            'נקודות': cols[4].text.strip(),  # Points
                            'רמת ביצוע': cols[5].text.strip(),  # Performance rating
                            'תוצאה': cols[6].text.strip(),  # Result
                            'שינוי מד כושר': cols[7].text.strip()  # Rating change
                        })

        return profile, tournaments

