"""
Data models for ELO prediction
"""
from dataclasses import dataclass


@dataclass
class MatchPrediction:
    """
    Data class containing the results of an ELO-based match prediction.
    Stores win/draw probabilities and ELO ratings for both players.
    """
    player1_win_prob: float  # Probability that player 1 wins (0.0 to 1.0)
    player2_win_prob: float  # Probability that player 2 wins (0.0 to 1.0)
    draw_prob: float  # Probability of a draw (0.0 to 1.0)
    player1_elo: float  # ELO rating of player 1
    player2_elo: float  # ELO rating of player 2
    elo_difference: float  # Absolute difference between player ELOs
    year_used: int  # Year from which the ELO ratings were taken (usually target_year - 1)

