"""
Web scrapers package for chess.org.il
"""
from .beautifulsoup_scraper import ChessScraper
from .selenium_scraper import LegacySeleniumScraper

__all__ = ['ChessScraper', 'LegacySeleniumScraper']

