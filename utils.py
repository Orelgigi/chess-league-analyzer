"""
Utility functions for Chess League Data Collector
"""
import re
import logging

logger = logging.getLogger(__name__)


def safe_filename(name: str) -> str:
    """
    Clean filename by removing problematic characters for file systems.
    Replaces invalid characters with underscores and converts spaces to underscores.
    Preserves special characters like apostrophes that are safe for filenames.
    
    Args:
        name: Original filename string
        
    Returns:
        Cleaned filename safe for use in Windows/Linux file systems
    """
    # Characters that are invalid in Windows/Linux file systems
    problematic_chars = ['/', '\\', ':', '*', '?', '"', '<', '>', '|']
    # Replace problematic chars with underscore, keep safe special chars like apostrophe
    cleaned = "".join(c if c not in problematic_chars else '_' for c in name)
    return cleaned.strip().replace(" ", "_")

