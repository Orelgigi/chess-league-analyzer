"""
ELO prediction validation and analysis
"""
import os
import logging
import pandas as pd

from elo.predictor import ELOPredictor
from config import config

logger = logging.getLogger(__name__)


def validate_elo_predictions(national_league_dir: str = None, local_only: bool = False):
    """
    Validate ELO predictions against actual game results.
    Goes through all Games_Data.csv files and compares predictions with actual outcomes.
    Creates 3 different visualizations.
    
    Args:
        national_league_dir: Directory with National_League data (default: config.OUTPUT_DIR)
        local_only: If True, only uses local data (no internet search)
    """
    if national_league_dir is None:
        national_league_dir = config.OUTPUT_DIR
    print("\n" + "="*60)
    print("📊 ELO PREDICTION VALIDATION")
    if local_only:
        print("⚠️  LOCAL MODE - Using only ChessPlayers data (no internet)")
    print(f"ℹ️  NOTE: Years before {config.MIN_YEAR_TO_PROCESS} will be skipped (no previous year data for ELO comparison)")
    print("="*60)
    
    predictor = ELOPredictor(local_only=local_only)
    
    # Collect all game data
    all_games = []
    years_found = []
    
    # Go through all years
    for year_dir in sorted(os.listdir(national_league_dir)):
        year_path = os.path.join(national_league_dir, year_dir)
        if not os.path.isdir(year_path):
            continue
        
        try:
            year = int(year_dir)
        except ValueError:
            continue
        
        # Skip years before MIN_YEAR_TO_PROCESS - no previous year data for ELO comparison
        if year < config.MIN_YEAR_TO_PROCESS:
            continue
        
        years_found.append(year)
        print(f"\n📅 Processing year {year}...")
        
        # Go through all teams
        for team_dir in os.listdir(year_path):
            team_path = os.path.join(year_path, team_dir)
            if not os.path.isdir(team_path):
                continue
            
            games_file = os.path.join(team_path, "Games_Data.csv")
            if not os.path.exists(games_file):
                continue
            
            try:
                df = pd.read_csv(games_file, encoding='utf-8-sig')
                
                for _, row in df.iterrows():
                    try:
                        # Extract game data
                        player1 = row.get('שחקן_1', '')
                        player2 = row.get('שחקן_2', '')
                        points1 = row.get('נקודות_שחקן_1', '')
                        points2 = row.get('נקודות_שחקן_2', '')
                        color1 = row.get('צבע_שחקן_1', '')
                        game_year = row.get('שנה', year)
                        
                        # Skip invalid rows
                        if not player1 or not player2:
                            continue
                        
                        # Skip forfeit games (+ or -)
                        if points1 in ['+', '-'] or points2 in ['+', '-']:
                            continue
                        
                        # Parse points
                        try:
                            actual_points1 = float(points1)
                            actual_points2 = float(points2)
                        except (ValueError, TypeError):
                            continue
                        
                        # Determine if player1 is white
                        player1_is_white = (color1 == 'לבן')
                        
                        # Get ELO prediction (using original order)
                        prediction = predictor.predict_match(
                            player1_name=player1,
                            player2_name=player2,
                            player1_is_white=player1_is_white,
                            year=int(game_year),
                            local_only=local_only
                        )
                        
                        if prediction is None:
                            continue
                        
                        # Normalize: player1 should always be white, elo_diff = white - black
                        # Track which player is from the current team
                        if player1_is_white:
                            # player1 is already white - keep as is
                            white_player = player1
                            black_player = player2
                            white_elo = prediction.player1_elo
                            black_elo = prediction.player2_elo
                            white_points_actual = actual_points1
                            black_points_actual = actual_points2
                            white_score_predicted = prediction.player1_win_prob + 0.5 * prediction.draw_prob
                            white_win_prob = prediction.player1_win_prob
                            black_win_prob = prediction.player2_win_prob
                            draw_prob = prediction.draw_prob
                            # player1 (white) is from the team
                            white_from_team = True
                        else:
                            # player1 is black - swap everything
                            white_player = player2
                            black_player = player1
                            white_elo = prediction.player2_elo
                            black_elo = prediction.player1_elo
                            white_points_actual = actual_points2
                            black_points_actual = actual_points1
                            white_score_predicted = prediction.player2_win_prob + 0.5 * prediction.draw_prob
                            white_win_prob = prediction.player2_win_prob
                            black_win_prob = prediction.player1_win_prob
                            draw_prob = prediction.draw_prob
                            # player1 (black) is from the team, so white (player2) is NOT from the team
                            white_from_team = False
                        
                        # elo_diff = white - black (always positive if white is stronger)
                        elo_diff = white_elo - black_elo
                        
                        # Store game data (player1 is always white now)
                        all_games.append({
                            'year': int(game_year),
                            'player1': white_player,  # Always white
                            'player2': black_player,  # Always black
                            'player1_elo': white_elo,
                            'player2_elo': black_elo,
                            'elo_diff': elo_diff,  # white - black
                            'player1_is_white': True,  # Always True now
                            'white_from_team': white_from_team,  # True if white player is from the team
                            'actual_points1': white_points_actual,
                            'actual_points2': black_points_actual,
                            'predicted_score1': white_score_predicted,  # White's expected score
                            'predicted_win_prob1': white_win_prob,
                            'predicted_win_prob2': black_win_prob,
                            'predicted_draw_prob': draw_prob,
                            'prediction_error': white_score_predicted - white_points_actual,
                            'team': team_dir
                        })
                        
                    except Exception as e:
                        logger.debug(f"Error processing row: {e}")
                        continue
                        
            except Exception as e:
                logger.warning(f"Error reading {games_file}: {e}")
                continue
    
    if not all_games:
        print("❌ No games found with valid ELO data")
        return
    
    # Convert to DataFrame
    games_df = pd.DataFrame(all_games)
    
    print(f"\n✅ Processed {len(games_df)} games with ELO data")
    print(f"📅 Years: {min(years_found)} - {max(years_found)}")
    
    # Calculate statistics
    print("\n" + "-"*60)
    print("📈 VALIDATION STATISTICS")
    print("-"*60)
    
    # Accuracy metrics
    # A prediction is "correct" if:
    # - Predicted winner (prob > 0.5) matches actual winner (points = 1)
    # - Or if both predicted draw (highest prob) and actual draw (0.5)
    
    correct_predictions = 0
    total_predictions = len(games_df)
    
    for _, game in games_df.iterrows():
        pred_win1 = game['predicted_win_prob1']
        pred_win2 = game['predicted_win_prob2']
        pred_draw = game['predicted_draw_prob']
        actual = game['actual_points1']
        
        # Determine predicted outcome
        max_prob = max(pred_win1, pred_win2, pred_draw)
        if pred_win1 == max_prob:
            predicted_outcome = 1.0
        elif pred_draw == max_prob:
            predicted_outcome = 0.5
        else:
            predicted_outcome = 0.0
        
        # Check if prediction was correct
        if predicted_outcome == actual:
            correct_predictions += 1
    
    accuracy = correct_predictions / total_predictions * 100
    
    print(f"Total games analyzed: {total_predictions}")
    print(f"Correct predictions: {correct_predictions}")
    print(f"Accuracy: {accuracy:.2f}%")
    print(f"Mean prediction error: {games_df['prediction_error'].mean():.4f}")
    print(f"Std prediction error: {games_df['prediction_error'].std():.4f}")

    
    # Create output directory 
    output_dir = config.VALIDATION_OUTPUT_DIR
    os.makedirs(output_dir, exist_ok=True)
    
    # Save summary to CSV
    summary_file = os.path.join(output_dir, config.VALIDATION_SUMMARY_FILE)
    games_df.to_csv(summary_file, index=False, encoding='utf-8-sig')
    print(f"✅ Saved: validation_summary.csv ({len(games_df)} games)")
    
    print("\n" + "="*60)
    print(f"📁 All results saved to: {output_dir}/")
    print("="*60)
    
    return games_df

