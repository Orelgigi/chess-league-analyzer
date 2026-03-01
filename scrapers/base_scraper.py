"""
Base scraper class for chess.org.il
"""
import logging
from abc import ABC, abstractmethod
from typing import List, Tuple, Dict

logger = logging.getLogger(__name__)


class BaseScraper(ABC):
    """
    Abstract base class defining the interface for all web scrapers.
    All scrapers must implement these methods to extract data from chess.org.il
    """
    
    def __init__(self):
        """Initialize the scraper with a logger instance"""
        self.logger = logger
    
    @abstractmethod
    def get_page(self, url: str):
        """
        Fetch and parse a web page from the given URL.
        
        Args:
            url: URL of the page to fetch
            
        Returns:
            Parsed page object (implementation-specific)
        """
        pass
    
    @abstractmethod
    def extract_leagues(self, year: int) -> List[Tuple[str, str]]:
        """
        Extract all league names and URLs for a specific year.
        
        Args:
            year: Year to extract leagues for
            
        Returns:
            List of tuples: [(league_name, league_url), ...]
        """
        pass
    
    @abstractmethod
    def extract_teams(self, league_url: str) -> List[Tuple[str, str]]:
        """
        Extract all team names and URLs from a league page.
        
        Args:
            league_url: URL of the league page
            
        Returns:
            List of tuples: [(team_name, team_url), ...]
        """
        pass
    
    @abstractmethod
    def extract_players(self, team_url: str) -> List[Tuple[str, str]]:
        """
        Extract all player names and URLs from a team page.
        
        Args:
            team_url: URL of the team page
            
        Returns:
            List of tuples: [(player_name, player_url), ...]
        """
        pass
    
    @abstractmethod
    def extract_player_profile(self, player_url: str = None, mode: str = 'search') -> Tuple[Dict, List[Dict]]:
        """
        Extract player profile information and tournament history.
        
        Args:
            player_url: URL of the player profile page
            mode: 'search' to extract tournaments, otherwise return only profile
            
        Returns:
            Tuple of (profile_dict, tournaments_list)
        """
        pass

