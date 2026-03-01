"""
Configuration settings for Chess League Data Collector
"""
from dataclasses import dataclass, field


@dataclass
class Config:
    """Global configuration settings for the Chess League Analyzer"""
    
    # Website URLs
    BASE_URL: str = "https://www.chess.org.il"  # Base URL of the chess website
    SEARCH_URL: str = "https://www.chess.org.il/Tournaments/SearchLeagues.aspx"  # League search page
    
    # Data directories
    OUTPUT_DIR: str = "National_League"  # Directory where scraped league data is saved
    PLAYERS_DIR: str = "ChessPlayers"  # Directory with consolidated player data (one CSV per player)
    
    # Data collection settings
    YEARS: range = range(2015, 2026)  # Years to collect data for (2015-2025)
    TYPE_VALUE: str = "1"  # League type: "1" = Adults
    LEVEL_VALUE: str = "1"  # League level: "1" = National
    
    # Network and retry settings
    REQUEST_TIMEOUT: int = 30  # HTTP request timeout in seconds
    RETRY_ATTEMPTS: int = 3  # Number of retry attempts for failed requests
    
    # ELO prediction settings
    ELO_WHITE_BONUS: int = 48  # ELO bonus points for playing white pieces (typically 0-50)
    K_FACTOR: int = 400  # ELO calculation constant (standard value is 400)
    DEFAULT_ELO: int = 1300  # Default ELO rating used when player rating is not found
    MIN_WIN_PROB: float = 0.01  # Minimum win probability for each player (realistic minimum)
    
    # Validation and output directories
    VALIDATION_OUTPUT_DIR: str = "ELO_Validation_Results"  # Directory for validation results
    VALIDATION_SUMMARY_FILE: str = "validation_summary.csv"  # Validation summary filename
    LEAGUE_PREDICTIONS_FILE: str = "league_predictions.csv"  # League predictions filename
    
    # ELO validation settings
    MIN_YEAR_TO_PROCESS: int = 2016  # Minimum year to process (skip earlier years)
    ELO_DIFF_BIN_START: int = -500  # Start of ELO difference bins for validation
    ELO_DIFF_BIN_END: int = 501  # End of ELO difference bins for validation
    ELO_DIFF_BIN_STEP: int = 50  # Step size for ELO difference bins
    
    # White advantage validation (negative = bonus for black, positive = bonus for white)
    WHITE_BONUS_TEST_VALUES: list = field(default_factory=lambda: [-32, -16, 0, 16, 32, 48, 64])  # Test values from negative to positive
    
    # Fuzzy matching thresholds
    FUZZY_MATCH_HIGH_THRESHOLD: int = 85  # High threshold for fuzzy name matching (85%)
    FUZZY_MATCH_LOW_THRESHOLD: int = 80  # Lower threshold for fuzzy name matching (80%)
    
    # Pagination settings
    MAX_PAGES_TO_SEARCH: int = 200  # Maximum pages to search through for player ratings
    MAX_CONSECUTIVE_PAGES_WITHOUT_TARGET: int = 3  # Stop searching after N consecutive pages without target year
    
    # Request delays (in seconds)
    REQUEST_DELAY: float = 2.0  # Delay between requests to avoid overwhelming the server
    PAGE_LOAD_DELAY: float = 3.0  # Delay after page load
    SEARCH_RESULTS_DELAY: float = 4.0  # Delay after search results load
    RATING_BUTTON_DELAY: float = 2.0  # Delay after clicking rating button
    PAGINATION_DELAY: float = 3.0  # Delay after pagination navigation


# Global config instance
config = Config()

