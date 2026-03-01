"""
Advanced ELO validation and league prediction
Includes:
1. ELO formula validation grouped by rating difference
2. White advantage analysis and validation of ELO_WHITE_BONUS
3. League prediction - predict team total points
4. X-Y plot of predicted vs actual team points
"""
import os
import logging
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from collections import defaultdict
from typing import Dict, List, Tuple, Optional

from elo.predictor import ELOPredictor
from config import config

logger = logging.getLogger(__name__)


def _deduplicate_games(df: pd.DataFrame) -> pd.DataFrame:
    """
    Remove duplicate game rows caused by each game appearing once per team
    in validation_summary.csv.  Keeps one copy per unique game by dropping
    rows that differ only in 'team' and 'white_from_team'.
    """
    dedup_cols = [c for c in df.columns if c not in ('team', 'white_from_team')]
    before = len(df)
    df_unique = df.drop_duplicates(subset=dedup_cols, keep='first')
    after = len(df_unique)
    if before != after:
        logger.info(f"Deduplicated games: {before} → {after} (removed {before - after} duplicates)")
    return df_unique


def validate_elo_formula_by_rating_diff(
    validation_summary_path: str = None,
    output_dir: str = None
):
    """
    Validate ELO formula by grouping games by rating difference.
    Compare expected points vs actual points for each group.
    """
    if validation_summary_path is None:
        validation_summary_path = os.path.join(config.VALIDATION_OUTPUT_DIR, config.VALIDATION_SUMMARY_FILE)
    if output_dir is None:
        output_dir = config.VALIDATION_OUTPUT_DIR
    
    print("\n" + "="*60)
    print("📊 ELO FORMULA VALIDATION BY RATING DIFFERENCE")
    print("="*60)
    
    if not os.path.exists(validation_summary_path):
        print(f"❌ File not found: {validation_summary_path}")
        print("   Please run validate_elo_predictions() first to generate this file.")
        return None
    
    df = pd.read_csv(validation_summary_path, encoding='utf-8-sig')
    df = _deduplicate_games(df)
    print(f"✅ Loaded {len(df)} unique games from validation summary")
    
    # Create rating difference bins
    # Group by configurable intervals
    bins = np.arange(config.ELO_DIFF_BIN_START, config.ELO_DIFF_BIN_END, config.ELO_DIFF_BIN_STEP)
    # Generate labels for bins
    bin_labels = [f"{i} to {i+config.ELO_DIFF_BIN_STEP}" for i in range(config.ELO_DIFF_BIN_START, config.ELO_DIFF_BIN_END - config.ELO_DIFF_BIN_STEP, config.ELO_DIFF_BIN_STEP)]
    df['elo_diff_bin'] = pd.cut(
        df['elo_diff'],
        bins=bins,
        labels=bin_labels
    )
    
    # Calculate statistics for each bin
    # Calculate both with and without bonus for comparison
    predictor = ELOPredictor(local_only=True)
    bin_stats = []
    for bin_label in df['elo_diff_bin'].cat.categories:
        bin_data = df[df['elo_diff_bin'] == bin_label]
        if len(bin_data) == 0:
            continue
        
        # Calculate expected points using predict_match method (real prediction)
        expected_with_bonus = []
        expected_without_bonus = []
        
        for _, game in bin_data.iterrows():
            player1_name = game['player1']
            player2_name = game['player2']
            is_white = game['player1_is_white']
            year = int(game['year'])
            
            # Use predict_match once (with current bonus) - this is the real prediction
            prediction = predictor.predict_match(
                player1_name=player1_name,
                player2_name=player2_name,
                player1_is_white=is_white,
                year=year,
                local_only=True
            )
            
            if prediction:
                # Expected points with bonus = P(win)*1 + P(draw)*0.5
                expected_points_with_bonus = prediction.player1_win_prob + 0.5 * prediction.draw_prob
                expected_with_bonus.append(expected_points_with_bonus)
                
                # Calculate expected points without bonus directly
                # Use the ELOs from prediction (already fetched)
                elo1 = prediction.player1_elo
                elo2 = prediction.player2_elo
                draw_rate = prediction.draw_prob  # Use the same draw rate
                
                # Calculate without bonus (no adjustment for color)
                elo_diff_without_bonus = elo2 - elo1
                expected_score_player1_without_bonus = 1 / (1 + 10 ** (elo_diff_without_bonus / config.K_FACTOR))
                
                prob_player1_win_raw = expected_score_player1_without_bonus - 0.5 * draw_rate
                prob_player2_win_raw = (1 - expected_score_player1_without_bonus) - 0.5 * draw_rate
                
                prob_player1_win = max(config.MIN_WIN_PROB, prob_player1_win_raw)
                prob_player2_win = max(config.MIN_WIN_PROB, prob_player2_win_raw)
                prob_draw = draw_rate
                
                # Normalize (same as predict_match)
                total = prob_player1_win + prob_player2_win + prob_draw
                if total > 0:
                    prob_player1_win /= total
                    prob_player2_win /= total
                    prob_draw /= total
                
                # Expected points without bonus = P(win)*1 + P(draw)*0.5
                expected_points_without_bonus = prob_player1_win + 0.5 * prob_draw
                expected_without_bonus.append(expected_points_without_bonus)
        
        expected_points_with_bonus = np.mean(expected_with_bonus) if expected_with_bonus else 0
        expected_points_without_bonus = np.mean(expected_without_bonus) if expected_without_bonus else 0
        # Original expected points from CSV (what was actually predicted when CSV was created)
        expected_points_original = bin_data['predicted_score1'].mean()
        actual_points = bin_data['actual_points1'].mean()
        n_games = len(bin_data)
        
        bin_stats.append({
            'elo_diff_range': str(bin_label),
            'midpoint': bin_data['elo_diff'].mean(),
            'n_games': n_games,
            'expected_points_original': expected_points_original,
            'expected_points_with_bonus': expected_points_with_bonus,
            'expected_points_without_bonus': expected_points_without_bonus,
            'actual_points': actual_points,
            'error_original': expected_points_original - actual_points,
            'error_with_bonus': expected_points_with_bonus - actual_points,
            'error_without_bonus': expected_points_without_bonus - actual_points,
            'abs_error_original': abs(expected_points_original - actual_points),
            'abs_error_with_bonus': abs(expected_points_with_bonus - actual_points),
            'abs_error_without_bonus': abs(expected_points_without_bonus - actual_points)
        })
    
    bin_df = pd.DataFrame(bin_stats)
    
    # Create visualization
    fig = go.Figure()
    
        # Add actual points as red X markers
    fig.add_trace(
        go.Scatter(
            x=bin_df['midpoint'],
            y=bin_df['actual_points'],
            mode='markers',
            name='ממוצע נקודות בפועל',
            marker=dict(
                symbol='x',
                size=12,
                color='red',
                line=dict(width=2, color='red')
            ),
            text=[f"הפרש: {m:.0f}<br>בפועל: {a:.3f}<br>משחקים: {n}" 
                  for m, a, n in zip(bin_df['midpoint'], bin_df['actual_points'], bin_df['n_games'])],
            hoverinfo='text',
            legendgroup='elo_validation',
            showlegend=True
        )
    )
    
    # Add expected points with bonus (blue line)
    fig.add_trace(
        go.Scatter(
            x=bin_df['midpoint'],
            y=bin_df['expected_points_with_bonus'],
            mode='lines+markers',
            name=f'תוחלת חיזוי עם בונוס ({config.ELO_WHITE_BONUS} נקודות)',
            line=dict(color='blue', width=3, dash='solid'),
            marker=dict(size=10, color='blue', symbol='circle'),
            hovertemplate='הפרש: %{x:.0f}<br>תוחלת עם בונוס: %{y:.3f}<extra></extra>',
            legendgroup='elo_validation',
            showlegend=True
        )
    )
    
    # Add expected points without bonus (light blue line)
    fig.add_trace(
        go.Scatter(
            x=bin_df['midpoint'],
            y=bin_df['expected_points_without_bonus'],
            mode='lines+markers',
            name='תוחלת חיזוי בלי בונוס',
            line=dict(color='lightblue', width=3, dash='dash'),
            marker=dict(size=10, color='lightblue', symbol='square'),
            hovertemplate='הפרש: %{x:.0f}<br>תוחלת בלי בונוס: %{y:.3f}<extra></extra>',
            legendgroup='elo_validation',
            showlegend=True
        )
    )
    
    # Add vertical line at 0 (like 'a' in the image)
    fig.add_vline(
        x=0,
        line_dash="dash",
        line_color="gray",
        line_width=1,
        annotation_text="הפרש 0",
        annotation_position="top"
    )
    
    # Add horizontal lines at 1 and 0.5 (like in the image)
    fig.add_hline(y=1.0, line_dash="dot", line_color="gray", line_width=1, opacity=0.5)
    fig.add_hline(y=0.5, line_dash="dot", line_color="gray", line_width=1, opacity=0.5)
    fig.add_hline(y=0.0, line_dash="dot", line_color="gray", line_width=1, opacity=0.5)
    
    fig.update_layout(
        title=dict(
            text=f"📊 ELO Formula Validation: Expected vs Actual Points<br><sup>Total: {len(df)} games | Grouped by ELO difference (50-point intervals)</sup>",
            x=0.5
        ),
        xaxis_title="ELO Difference (White - Black)",
        yaxis_title="Average Points",
        template="plotly_white",
        height=600,
        showlegend=True,
        font=dict(family="Arial, sans-serif", size=12),
        legend=dict(x=0.02, y=0.98),
        yaxis=dict(
            tickmode='array',
            tickvals=[0, 0.25, 0.5, 0.75, 1.0],
            ticktext=['0', '0.25', '0.5', '0.75', '1']
        )
    )
    
    # Print summary statistics
    print("\n" + "-"*60)
    print("📈 SUMMARY STATISTICS")
    print("-"*60)
    print(f"Mean absolute error (with bonus): {bin_df['abs_error_with_bonus'].mean():.4f}")
    print(f"Mean absolute error (without bonus): {bin_df['abs_error_without_bonus'].mean():.4f}")
    print(f"Mean error (with bonus): {bin_df['error_with_bonus'].mean():.4f}")
    print(f"Mean error (without bonus): {bin_df['error_without_bonus'].mean():.4f}")
    print(f"Max absolute error (with bonus): {bin_df['abs_error_with_bonus'].max():.4f}")
    print(f"Max absolute error (without bonus): {bin_df['abs_error_without_bonus'].max():.4f}")
    print(f"Best bin (lowest abs error with bonus): {bin_df.loc[bin_df['abs_error_with_bonus'].idxmin(), 'elo_diff_range']}")
    print(f"Worst bin (highest abs error with bonus): {bin_df.loc[bin_df['abs_error_with_bonus'].idxmax(), 'elo_diff_range']}")
    
    return bin_df, fig


def validate_white_advantage(
    validation_summary_path: str = None,
    output_dir: str = None,
    test_bonus_values: List[int] = None
):
    """
    Validate white advantage by testing different ELO_WHITE_BONUS values.
    The user mentioned validating "32" - this is likely the optimal white bonus.
    """
    if validation_summary_path is None:
        validation_summary_path = os.path.join(config.VALIDATION_OUTPUT_DIR, config.VALIDATION_SUMMARY_FILE)
    if output_dir is None:
        output_dir = config.VALIDATION_OUTPUT_DIR
    if test_bonus_values is None:
        test_bonus_values = config.WHITE_BONUS_TEST_VALUES
    
    print("\n" + "="*60)
    print("⚪⚫ WHITE ADVANTAGE VALIDATION")
    print("="*60)
    
    if not os.path.exists(validation_summary_path):
        print(f"❌ File not found: {validation_summary_path}")
        return None
    
    df = pd.read_csv(validation_summary_path, encoding='utf-8-sig')
    df = _deduplicate_games(df)
    print(f"✅ Loaded {len(df)} unique games")
    
    # After normalization: player1 is always white, player2 is always black
    # So we can directly compare player1 (white) vs player2 (black)
    white_games = df  # All games now have player1 as white
    black_games = df  # Same games, but we look at player2 (black) points
    
    print(f"   Total games: {len(white_games)}")
    print(f"   Note: After normalization, player1 is always white, player2 is always black")
    
    # Calculate actual white advantage
    # player1 is white, player2 is black
    white_avg_points = white_games['actual_points1'].mean()  # White's average points
    black_avg_points = white_games['actual_points2'].mean()  # Black's average points
    actual_white_advantage = white_avg_points - black_avg_points
    
    print(f"\n📊 ACTUAL WHITE ADVANTAGE:")
    print(f"   White (player1) average points: {white_avg_points:.4f}")
    print(f"   Black (player2) average points: {black_avg_points:.4f}")
    print(f"   White advantage: {actual_white_advantage:.4f} points")
    
    # Test different bonus values
    predictor = ELOPredictor(local_only=True)
    bonus_results = []
    
    for bonus in test_bonus_values:
        
        white_errors = []
        black_errors = []
        
        for _, game in df.iterrows():
            # After normalization: player1 is always white, player2 is always black
            elo1 = game['player1_elo']  # White's ELO
            elo2 = game['player2_elo']  # Black's ELO
            white_actual = game['actual_points1']  # White's actual points
            black_actual = game['actual_points2']  # Black's actual points
            
            # Apply bonus to white (player1) - same as in predictor
            elo1_adj = elo1 + bonus  # White gets bonus
            elo2_adj = elo2  # Black gets no bonus
            
            # ELO expected score for white (standard formula, divisor 400)
            elo_diff = elo2_adj - elo1_adj  # opponent - self
            expected_score_white = 1 / (1 + 10 ** (elo_diff / config.K_FACTOR))
            
            # Draw rate from original ELOs (matchup strength)
            draw_rate = predictor.calculate_draw_rate(elo1, elo2)
            
            # Same as predictor: P(win) = E - 0.5*P(draw), then clamp and normalize
            prob_white_win_raw = expected_score_white - 0.5 * draw_rate
            prob_black_win_raw = (1 - expected_score_white) - 0.5 * draw_rate
            prob_white_win = max(config.MIN_WIN_PROB, prob_white_win_raw)
            prob_black_win = max(config.MIN_WIN_PROB, prob_black_win_raw)
            prob_draw = draw_rate
            
            total_prob = prob_white_win + prob_black_win + prob_draw
            if total_prob > 0:
                prob_white_win /= total_prob
                prob_black_win /= total_prob
                prob_draw /= total_prob
            
            # Expected points for white = P(white win)*1 + P(draw)*0.5
            white_expected_points = prob_white_win + 0.5 * prob_draw
            white_error = abs(white_expected_points - white_actual)
            
            # Expected points for black = 1 - white_expected_points (zero-sum game)
            black_expected_points = 1 - white_expected_points
            black_error = abs(black_expected_points - black_actual)
            
            white_errors.append(white_error)
            black_errors.append(black_error)
        
        white_mae = np.mean(white_errors) if white_errors else 0
        black_mae = np.mean(black_errors) if black_errors else 0
        # One MAE per game (white and black errors are equal: |E_w - actual_w| = |E_b - actual_b|)
        total_mae = white_mae if white_errors else 0
        
        bonus_results.append({
            'bonus': bonus,
            'white_mae': white_mae,
            'black_mae': black_mae,
            'total_mae': total_mae,
            'white_games': len(white_errors),
            'black_games': len(black_errors)
        })
    
    bonus_df = pd.DataFrame(bonus_results)
    
    # Find optimal bonus (lowest total MAE)
    optimal_bonus = bonus_df.loc[bonus_df['total_mae'].idxmin(), 'bonus']
    optimal_mae = bonus_df.loc[bonus_df['total_mae'].idxmin(), 'total_mae']
    
    print(f"\n🎯 OPTIMAL WHITE BONUS:")
    print(f"   Best bonus value: {optimal_bonus} ELO points")
    print(f"   Mean Absolute Error with this bonus: {optimal_mae:.4f}")
    
    # Create simple visualization - MAE by Bonus
    fig = go.Figure()
    
    # Total MAE
    fig.add_trace(
        go.Scatter(
            x=bonus_df['bonus'],
            y=bonus_df['total_mae'],
            mode='lines+markers',
            name='שגיאה ממוצעת מוחלטת (MAE)',
            line=dict(color='blue', width=3),
            marker=dict(size=12, color='blue'),
            legendgroup='white_advantage',
            showlegend=True
        )
    )
    
    # Add vertical line at optimal bonus
    fig.add_vline(
        x=optimal_bonus, 
        line_dash="dash", 
        line_color="red",
        line_width=2,
        annotation_text=f"אופטימלי: {optimal_bonus} נקודות",
        annotation_position="top"
    )
    
    fig.update_layout(
        title=dict(
            text=f"⚪⚫ White Advantage Validation: Prediction Error by ELO Bonus<br><sup>Optimal bonus: {optimal_bonus} points | Current: {config.ELO_WHITE_BONUS} points</sup>",
            x=0.5
        ),
        xaxis_title="ELO Bonus for White (points)",
        yaxis_title="Mean Absolute Error (MAE)",
        template="plotly_white",
        height=600,
        showlegend=True,
        font=dict(family="Arial, sans-serif", size=12),
        legend=dict(x=0.02, y=0.98)
    )
    
    return bonus_df, optimal_bonus, fig


def predict_league_standings(
    validation_summary_path: str = None,
    output_dir: str = None
):
    """
    Predict league standings for each team based on start-of-season ratings.
    Compare predicted total points vs actual total points.
    Uses validation_summary.csv to avoid reprocessing all games.
    """
    if validation_summary_path is None:
        validation_summary_path = os.path.join(config.VALIDATION_OUTPUT_DIR, config.VALIDATION_SUMMARY_FILE)
    if output_dir is None:
        output_dir = config.VALIDATION_OUTPUT_DIR
    
    print("\n" + "="*60)
    print("🏆 LEAGUE PREDICTION")
    print("="*60)
    
    if not os.path.exists(validation_summary_path):
        print(f"❌ File not found: {validation_summary_path}")
        print("   Please run validate_elo_predictions() first to generate this file.")
        return None
    
    # Load validation summary (already has all predictions)
    df = pd.read_csv(validation_summary_path, encoding='utf-8-sig')
    print(f"✅ Loaded {len(df)} games from validation summary")
    
    # Exclude 2025 data - not yet complete / unreliable
    df = df[df['year'] != 2025]
    print(f"✅ After excluding 2025: {len(df)} games")
    
    # Group by team and year, then sum points
    # Important: player1 is always white after normalization, but we need to check
    # if white (player1) is from the team or if black (player2) is from the team
    team_predictions = []
    
    for (year, team), group in df.groupby(['year', 'team']):
        # Check if we have the white_from_team column (new format)
        if 'white_from_team' in group.columns:
            # Calculate points correctly based on which player is from the team
            # If white is from team, use player1 points; if black is from team, use player2 points
            actual_total = 0
            predicted_total = 0
            
            for _, game in group.iterrows():
                if game['white_from_team']:
                    # White (player1) is from the team
                    actual_total += game['actual_points1']
                    predicted_total += game['predicted_score1']
                else:
                    # Black (player2) is from the team
                    actual_total += game['actual_points2']
                    # predicted_score2 = 1 - predicted_score1 (zero-sum game)
                    predicted_total += (1 - game['predicted_score1'])
        else:
            # Old format: assume player1 (white) is always from the team
            # This is incorrect but needed for backward compatibility
            actual_total = group['actual_points1'].sum()
            predicted_total = group['predicted_score1'].sum()
        
        # Count unique rounds/matches (approximate by counting unique combinations)
        # We'll use a simpler approach - just count games
        n_games = len(group)
        
        # Calculate error relative to ideal line (y=x)
        # The perpendicular distance from point (x, y) to line y=x is |y-x|/√2
        # For signed error, we use the vertical distance: predicted - actual
        # This represents the distance from the ideal line
        error_from_ideal = predicted_total - actual_total
        
        team_predictions.append({
            'year': year,
            'team': team,
            'actual_points': actual_total,
            'predicted_points': predicted_total,
            'error': error_from_ideal,  # Distance from ideal line (y=x)
            'abs_error': abs(error_from_ideal),  # Absolute distance from ideal line
            'n_games': n_games
        })
    
    if not team_predictions:
        print("❌ No team predictions generated")
        return None
    
    predictions_df = pd.DataFrame(team_predictions)
    
    print(f"\n✅ Generated predictions for {len(predictions_df)} team-seasons")
    if len(predictions_df) > 0:
        print(f"📅 Years: {predictions_df['year'].min()} - {predictions_df['year'].max()}")
    
    # Calculate statistics
    x_vals = predictions_df['actual_points'].values
    y_vals = predictions_df['predicted_points'].values
    
    # Linear regression: y = a*x + b
    coeffs = np.polyfit(x_vals, y_vals, 1)
    linear_fit = np.poly1d(coeffs)
    y_pred_linear = linear_fit(x_vals)
    
    # RMSE for 45-degree line (y=x): how far data points are from perfect prediction
    rmse_ideal = np.sqrt(np.mean((y_vals - x_vals) ** 2))
    # RMSE for linear regression: how far data points are from the fitted line
    rmse_linear = np.sqrt(np.mean((y_vals - y_pred_linear) ** 2))
    
    better_line = "RMSE 45° line" if rmse_ideal < rmse_linear else "RMSE Linear regression"
    
    print("\n" + "-"*60)
    print("📈 PREDICTION STATISTICS (excluding 2025)")
    print("-"*60)
    print(f"RMSE - 45° line (red):          {rmse_ideal:.2f} points")
    print(f"RMSE - Linear regression (blue): {rmse_linear:.2f} points")
    print(f">>> Better line: {better_line} <<<")
    print(f"Linear fit equation: y = {coeffs[0]:.3f}x + {coeffs[1]:.2f}")
    print(f"Mean absolute error: {predictions_df['abs_error'].mean():.2f} points")
    print(f"Mean error: {predictions_df['error'].mean():.2f} points")
    
    # Create simple X-Y plot with 45-degree line
    fig = go.Figure()
    
    # Scatter plot: Predicted vs Actual
    fig.add_trace(
        go.Scatter(
            x=predictions_df['actual_points'],
            y=predictions_df['predicted_points'],
            mode='markers',
            marker=dict(
                size=10,
                color=predictions_df['year'],
                colorscale='Viridis',
                colorbar=dict(
                    title=dict(text="שנה", side="right", font=dict(size=10)),
                    orientation='h',
                    x=0.5, xanchor='center',
                    y=-0.18, yanchor='top',
                    len=0.5, thickness=12
                ),
                opacity=0.7,
                line=dict(width=1, color='gray')
            ),
            name='קבוצות',
            text=[f"{t}<br>{y}" for t, y in zip(predictions_df['team'], predictions_df['year'])],
            hoverinfo='text',
            legendgroup='league_prediction',
            showlegend=True
        )
    )
    
    # Add 45-degree line (perfect prediction)
    max_points = max(predictions_df['actual_points'].max(), predictions_df['predicted_points'].max())
    min_points = min(predictions_df['actual_points'].min(), predictions_df['predicted_points'].min())
    fig.add_trace(
        go.Scatter(
            x=[min_points, max_points],
            y=[min_points, max_points],
            mode='lines',
            line=dict(color='red', dash='dash', width=3),
            name=f'45° line (RMSE: {rmse_ideal:.2f})',
            legendgroup='league_prediction',
            showlegend=True
        )
    )
    
    # Add linear regression line
    x_fit = np.linspace(min_points, max_points, 100)
    y_fit_linear = linear_fit(x_fit)
    fig.add_trace(
        go.Scatter(
            x=x_fit,
            y=y_fit_linear,
            mode='lines',
            line=dict(color='blue', width=2, dash='dot'),
            name=f'Linear Fit y={coeffs[0]:.3f}x+{coeffs[1]:.2f} (RMSE: {rmse_linear:.2f})',
            legendgroup='league_prediction',
            showlegend=True
        )
    )
    
    # Add RMSE comparison annotation
    fig.add_annotation(
        text=(
            f"<b>RMSE Comparison (excluding 2025):</b><br>"
            f"אדום - קו 45°: {rmse_ideal:.2f}<br>"
            f"כחול - רגרסיה לינארית: {rmse_linear:.2f}<br>"
            f"<b>עדיף: {better_line}</b>"
        ),
        xref="paper", yref="paper",
        x=0.02, y=0.98,
        xanchor="left", yanchor="top",
        showarrow=False,
        bgcolor="rgba(255,255,255,0.9)",
        bordercolor="black",
        borderwidth=1,
        borderpad=8,
        font=dict(size=12, family="Arial, sans-serif")
    )
    
    fig.update_layout(
        title=dict(
            text=(
                f"🏆 League Prediction: Expected vs Actual Points (excluding 2025)<br>"
                f"<sup>{len(predictions_df)} team-seasons | "
                f"RMSE 45° line: {rmse_ideal:.2f} | RMSE Linear: {rmse_linear:.2f} | "
                f"Better: {better_line}</sup>"
            ),
            x=0.5,
            font=dict(size=14)
        ),
        xaxis_title="Actual Points (Total per Season)",
        yaxis_title="Predicted Points (Total per Season)",
        template="plotly_white",
        height=700,
        showlegend=True,
        font=dict(family="Arial, sans-serif", size=12),
        legend=dict(x=0.02, y=0.88)
    )
    
    # Save to CSV
    csv_path = os.path.join(output_dir, config.LEAGUE_PREDICTIONS_FILE)
    predictions_df.to_csv(csv_path, index=False, encoding='utf-8-sig')
    print(f"✅ Saved: league_predictions.csv")
    
    return predictions_df, fig


def analyze_2025_season(
    validation_summary_path: str = None,
    output_dir: str = None
):
    """
    Analyze 2025 season predictions (excluded from the main league graph).
    Returns two figures: per-game calibration and per-team comparison.
    Uses existing predictions from validation_summary.csv.
    """
    if validation_summary_path is None:
        validation_summary_path = os.path.join(config.VALIDATION_OUTPUT_DIR, config.VALIDATION_SUMMARY_FILE)
    if output_dir is None:
        output_dir = config.VALIDATION_OUTPUT_DIR

    print("\n" + "=" * 60)
    print("🔮 2025 SEASON ANALYSIS (Out-of-Sample)")
    print("=" * 60)

    if not os.path.exists(validation_summary_path):
        print(f"❌ File not found: {validation_summary_path}")
        return None

    df = pd.read_csv(validation_summary_path, encoding='utf-8-sig')
    df_2025 = df[df['year'] == 2025].copy()
    if len(df_2025) == 0:
        print("❌ No 2025 data found")
        return None

    df_2025_unique = _deduplicate_games(df_2025)
    print(f"✅ Loaded {len(df_2025_unique)} unique games for 2025 ({len(df_2025)} rows incl. per-team duplicates)")

    # ── Per-game statistics (use deduplicated data) ─────────────
    game_errors = df_2025_unique['predicted_score1'] - df_2025_unique['actual_points1']
    game_rmse = np.sqrt(np.mean(game_errors ** 2))
    game_mae = np.mean(np.abs(game_errors))

    print(f"\n📊 Per-game: RMSE={game_rmse:.4f}, MAE={game_mae:.4f}")

    # Calibration: bin predicted scores and compare to actual averages
    bins = np.arange(0, 1.05, 0.1)
    bin_labels = [f"{b:.1f}-{b+0.1:.1f}" for b in bins[:-1]]
    df_2025_unique['pred_bin'] = pd.cut(df_2025_unique['predicted_score1'], bins=bins, labels=bin_labels, include_lowest=True)

    cal_stats = []
    for label in bin_labels:
        grp = df_2025_unique[df_2025_unique['pred_bin'] == label]
        if len(grp) == 0:
            continue
        cal_stats.append({
            'bin': label,
            'midpoint': grp['predicted_score1'].mean(),
            'predicted_avg': grp['predicted_score1'].mean(),
            'actual_avg': grp['actual_points1'].mean(),
            'n': len(grp)
        })
    cal_df = pd.DataFrame(cal_stats)

    # ── Per-game figure: calibration curve ──────────────────────
    fig_game = go.Figure()

    fig_game.add_trace(go.Scatter(
        x=[0, 1], y=[0, 1], mode='lines',
        line=dict(color='gray', dash='dash', width=2),
        name='כיול מושלם (45°)',
        legendgroup='game_2025', showlegend=True
    ))

    if len(cal_df) > 0:
        fig_game.add_trace(go.Scatter(
            x=cal_df['predicted_avg'], y=cal_df['actual_avg'],
            mode='lines+markers',
            line=dict(color='blue', width=3),
            marker=dict(size=cal_df['n'].clip(upper=200) / cal_df['n'].max() * 20 + 6, color='blue'),
            text=[f"חזוי: {p:.2f}<br>בפועל: {a:.2f}<br>n={n}"
                  for p, a, n in zip(cal_df['predicted_avg'], cal_df['actual_avg'], cal_df['n'])],
            hoverinfo='text',
            name='כיול בפועל 2025',
            legendgroup='game_2025', showlegend=True
        ))

    fig_game.add_annotation(
        text=(
            f"<b>ניתוח פר משחק 2025:</b><br>"
            f"RMSE: {game_rmse:.4f}<br>"
            f"MAE: {game_mae:.4f}<br>"
            f"משחקים: {len(df_2025_unique)}"
        ),
        xref="paper", yref="paper",
        x=0.02, y=0.98, xanchor="left", yanchor="top",
        showarrow=False,
        bgcolor="rgba(255,255,255,0.9)",
        bordercolor="black", borderwidth=1, borderpad=8,
        font=dict(size=12, family="Arial, sans-serif")
    )

    fig_game.update_layout(
        title=dict(
            text=(
                f"🔮 2025 Per-Game Calibration: Predicted vs Actual Score<br>"
                f"<sup>{len(df_2025_unique)} games | RMSE: {game_rmse:.4f} | MAE: {game_mae:.4f}</sup>"
            ),
            x=0.5, font=dict(size=14)
        ),
        xaxis_title="Predicted Score (binned average)",
        yaxis_title="Actual Score (average)",
        template="plotly_white", height=600,
        showlegend=True,
        font=dict(family="Arial, sans-serif", size=12),
        legend=dict(x=0.60, y=0.15),
        xaxis=dict(range=[-0.05, 1.05]),
        yaxis=dict(range=[-0.05, 1.05])
    )

    # ── Per-team aggregation ────────────────────────────────────
    team_data = []
    for team, grp in df_2025.groupby('team'):
        if 'white_from_team' in grp.columns:
            actual_t = 0.0
            predicted_t = 0.0
            for _, g in grp.iterrows():
                if g['white_from_team']:
                    actual_t += g['actual_points1']
                    predicted_t += g['predicted_score1']
                else:
                    actual_t += g['actual_points2']
                    predicted_t += (1 - g['predicted_score1'])
        else:
            actual_t = grp['actual_points1'].sum()
            predicted_t = grp['predicted_score1'].sum()

        team_data.append({
            'team': team,
            'actual_points': actual_t,
            'predicted_points': predicted_t,
            'error': predicted_t - actual_t,
            'abs_error': abs(predicted_t - actual_t),
            'n_games': len(grp)
        })

    team_df = pd.DataFrame(team_data)
    team_df = team_df.sort_values('actual_points', ascending=True).reset_index(drop=True)

    team_rmse = np.sqrt(np.mean(team_df['error'] ** 2))
    team_mae = team_df['abs_error'].mean()

    print(f"📊 Per-team: RMSE={team_rmse:.2f}, MAE={team_mae:.2f}")
    print(f"\n📋 Per-team breakdown:")
    for _, r in team_df.iterrows():
        d = "▲" if r['error'] > 0 else ("▼" if r['error'] < 0 else "=")
        print(f"  {r['team']:30s}  actual: {r['actual_points']:6.1f}  predicted: {r['predicted_points']:6.1f}  error: {r['error']:+6.1f} {d}")

    # ── Per-team figure: bar chart ──────────────────────────────
    fig_team = go.Figure()

    fig_team.add_trace(go.Bar(
        y=team_df['team'], x=team_df['actual_points'],
        name='נקודות בפועל', orientation='h',
        marker=dict(color='red', opacity=0.7),
        text=[f"{v:.1f}" for v in team_df['actual_points']],
        textposition='outside',
        legendgroup='team_2025', showlegend=True
    ))

    fig_team.add_trace(go.Bar(
        y=team_df['team'], x=team_df['predicted_points'],
        name='נקודות חזויות (ELO)', orientation='h',
        marker=dict(color='blue', opacity=0.7),
        text=[f"{v:.1f}" for v in team_df['predicted_points']],
        textposition='outside',
        legendgroup='team_2025', showlegend=True
    ))

    fig_team.add_annotation(
        text=(
            f"<b>ניתוח פר קבוצה 2025:</b><br>"
            f"RMSE: {team_rmse:.2f} נקודות<br>"
            f"MAE: {team_mae:.2f} נקודות<br>"
            f"הטיה: {team_df['error'].mean():+.2f}"
        ),
        xref="paper", yref="paper",
        x=0.98, y=0.02, xanchor="right", yanchor="bottom",
        showarrow=False,
        bgcolor="rgba(255,255,255,0.9)",
        bordercolor="black", borderwidth=1, borderpad=8,
        font=dict(size=12, family="Arial, sans-serif")
    )

    fig_team.update_layout(
        title=dict(
            text=(
                f"🔮 2025 Per-Team: Predicted vs Actual Total Points<br>"
                f"<sup>{len(team_df)} teams | RMSE: {team_rmse:.2f} | MAE: {team_mae:.2f}</sup>"
            ),
            x=0.5, font=dict(size=14)
        ),
        xaxis_title="Total Points",
        yaxis_title="Team",
        template="plotly_white",
        height=max(500, len(team_df) * 50 + 150),
        barmode='group', showlegend=True,
        font=dict(family="Arial, sans-serif", size=12),
        legend=dict(x=0.65, y=0.02, yanchor="bottom"),
        yaxis=dict(categoryorder='array', categoryarray=team_df['team'].tolist())
    )

    csv_path = os.path.join(output_dir, "analysis_2025.csv")
    team_df.to_csv(csv_path, index=False, encoding='utf-8-sig')
    print(f"✅ Saved: analysis_2025.csv")

    return fig_game, fig_team


def run_all_validations(
    validation_summary_path: str = None,
    national_league_dir: str = None,
    local_only: bool = True,
    output_dir: str = None
):
    """
    Run all validation analyses and combine all graphs into one HTML page.
    """
    if validation_summary_path is None:
        validation_summary_path = os.path.join(config.VALIDATION_OUTPUT_DIR, config.VALIDATION_SUMMARY_FILE)
    if national_league_dir is None:
        national_league_dir = config.OUTPUT_DIR
    if output_dir is None:
        output_dir = config.VALIDATION_OUTPUT_DIR
    
    print("\n" + "="*80)
    print("🚀 RUNNING ALL ADVANCED VALIDATIONS")
    print("="*80)
    
    results = {}
    figures = []
    
    # 1. ELO formula validation by rating difference
    elo_result = validate_elo_formula_by_rating_diff(
        validation_summary_path, output_dir
    )
    if elo_result:
        bin_df, elo_fig = elo_result
        results['elo_by_diff'] = bin_df
        figures.append(elo_fig)
    
    # 2. White advantage validation
    white_result = validate_white_advantage(
        validation_summary_path, output_dir
    )
    if white_result:
        bonus_df, optimal_bonus, white_fig = white_result
        results['white_advantage'] = (bonus_df, optimal_bonus)
        figures.append(white_fig)
    
    # 3. League prediction (uses validation_summary.csv - no need to reprocess)
    league_result = predict_league_standings(
        validation_summary_path, output_dir
    )
    if league_result:
        predictions_df, league_fig = league_result
        results['league_prediction'] = predictions_df
        figures.append(league_fig)
    
    # 4. 2025 per-team analysis
    analysis_2025 = analyze_2025_season(
        validation_summary_path, output_dir
    )
    if analysis_2025:
        _fig_game, fig_team = analysis_2025
        results['analysis_2025_team'] = fig_team
        figures.append(fig_team)
    
    # Combine all figures into one HTML page
    if figures:
        print("\n" + "-"*80)
        print("📄 Combining all graphs into one HTML page...")
        print("-"*80)
        
        # Create a combined figure with subplots - one below the other
        # Extract titles from individual figures
        subplot_titles_list = []
        for fig in figures:
            if fig.layout.title and 'text' in fig.layout.title:
                # Extract title text (remove HTML tags if any)
                title_text = fig.layout.title.text
                # Remove HTML tags for subplot title (keep it simple)
                import re
                title_text = re.sub(r'<[^>]+>', '', title_text)  # Remove HTML tags
                title_text = title_text.split('<br>')[0]  # Take first line only
                subplot_titles_list.append(title_text)
            else:
                fallback = [
                    "📊 ELO Formula Validation: Expected vs Actual Points",
                    "⚪⚫ White Advantage Validation: Prediction Error by ELO Bonus",
                    "🏆 League Prediction: Expected vs Actual Points",
                    "🔮 2025 Per-Team: Predicted vs Actual Points"
                ]
                i = len(subplot_titles_list)
                subplot_titles_list.append(fallback[i] if i < len(fallback) else f"Graph {i+1}")
        
        row_heights_list = []
        for fig in figures:
            has_bar = any(isinstance(t, go.Bar) for t in fig.data)
            row_heights_list.append(1.5 if has_bar else 1.0)

        combined_fig = make_subplots(
            rows=len(figures), cols=1,
            subplot_titles=subplot_titles_list[:len(figures)],
            vertical_spacing=0.10,
            specs=[[{"type": "xy"}]] * len(figures),
            row_heights=row_heights_list
        )
        
        # Ensure subplot titles are visible by updating their font size
        # The first len(figures) annotations created by make_subplots are the subplot titles
        # They are automatically created and positioned above each subplot
        if hasattr(combined_fig.layout, 'annotations') and combined_fig.layout.annotations:
            for i, ann in enumerate(combined_fig.layout.annotations):
                # The first len(figures) annotations should be the subplot titles
                if i < len(figures):
                    ann.font.size = 18
                    ann.font.family = "Arial, sans-serif"
                    ann.font.color = "black"
                    # Ensure titles are visible
                    ann.showarrow = False
                    ann.bgcolor = None
                    ann.bordercolor = None
        
        # Track which traces belong to which subplot
        trace_to_subplot = {}
        trace_idx = 0
        
        # Add traces from each figure and set legend position for each subplot
        for idx, fig in enumerate(figures, 1):
            for trace in fig.data:
                combined_fig.add_trace(trace, row=idx, col=1)
                # Track which subplot this trace belongs to
                trace_to_subplot[trace_idx] = idx
                trace_idx += 1
            
            # Copy layout settings for each subplot
            if idx == 1:  # ELO validation
                combined_fig.update_xaxes(title_text="ELO Difference (White - Black)", row=idx, col=1)
                combined_fig.update_yaxes(title_text="Average Points", row=idx, col=1)
            elif idx == 2:  # White advantage
                combined_fig.update_xaxes(title_text="ELO Bonus for White (points)", row=idx, col=1)
                combined_fig.update_yaxes(title_text="Mean Absolute Error (MAE)", row=idx, col=1)
            elif idx == 3:  # League prediction
                combined_fig.update_xaxes(title_text="Actual Points (Total per Season)", row=idx, col=1)
                combined_fig.update_yaxes(title_text="Predicted Points (Total per Season)", row=idx, col=1)
            elif idx == 4:  # 2025 per-team
                combined_fig.update_xaxes(title_text="Total Points", row=idx, col=1)
                combined_fig.update_yaxes(title_text="Team", row=idx, col=1)
        
        # In Plotly subplots, legend is global, so we can't have separate legends per subplot
        # However, we can use legendgroup to organize items and position them
        # We'll set showlegend=False for all traces initially, then enable only for first trace of each group
        # This way each legend group appears once
        
        # Count traces per subplot to identify first trace of each group
        traces_per_subplot = {}
        for trace_idx in trace_to_subplot.values():
            traces_per_subplot[trace_idx] = traces_per_subplot.get(trace_idx, 0) + 1
        
        # Set legendgroup and showlegend for each trace
        first_trace_in_subplot = {}
        for trace_idx, trace in enumerate(combined_fig.data):
            if trace_idx in trace_to_subplot:
                subplot_num = trace_to_subplot[trace_idx]
                
                # Set legendgroup based on subplot
                if not hasattr(combined_fig.data[trace_idx], 'legendgroup') or combined_fig.data[trace_idx].legendgroup is None:
                    group_map = {1: 'elo_validation', 2: 'white_advantage', 3: 'league_prediction',
                                 4: 'team_2025'}
                    if subplot_num in group_map:
                        combined_fig.data[trace_idx].legendgroup = group_map[subplot_num]
                
                # Track first trace of each subplot
                if subplot_num not in first_trace_in_subplot:
                    first_trace_in_subplot[subplot_num] = trace_idx
        
        # Reposition the horizontal colorbar to sit just below the 3rd subplot, centered
        for trace_idx, trace in enumerate(combined_fig.data):
            if trace_idx in trace_to_subplot and trace_to_subplot[trace_idx] == 3:
                if hasattr(trace, 'marker') and trace.marker and 'colorbar' in trace.marker:
                    yaxis_key = 'yaxis3'
                    domain = combined_fig.layout[yaxis_key].domain if hasattr(combined_fig.layout[yaxis_key], 'domain') else None
                    if domain:
                        combined_fig.data[trace_idx].marker.colorbar.y = domain[0] - 0.02
                        combined_fig.data[trace_idx].marker.colorbar.yanchor = 'top'
                        combined_fig.data[trace_idx].marker.colorbar.x = 0.5
                        combined_fig.data[trace_idx].marker.colorbar.xanchor = 'center'
                    break
        
        # Update overall layout
        # In Plotly subplots, legend is global and cannot be separated per subplot
        # We'll disable the global legend and create custom annotations for each subplot
        combined_fig.update_layout(
            title=dict(
                text="📊 ELO Validation Report - All Graphs<br><sup>Comprehensive analysis of ELO formula, white advantage, and league prediction</sup>",
                x=0.5,
                font=dict(size=20)
            ),
            template="plotly_white",
            height=600 * len(figures) + 100,
            showlegend=False,  # Disable global legend - we'll use annotations instead
            font=dict(family="Arial, sans-serif", size=12)
        )
        
        # Add custom legend annotations for each subplot
        # Calculate y positions for each subplot (from top to bottom)
        # Account for title and spacing
        title_height = 0.1  # Approximate title height
        subplot_height = (1.0 - title_height) / len(figures)
        vertical_spacing = 0.15 / len(figures)
        
        annotations = []
        for idx in range(1, len(figures) + 1):
            # Calculate y position for this subplot's legend (top of subplot area)
            # Start from top, accounting for title
            y_start = 1.0 - title_height
            y_pos = y_start - (idx - 1) * (subplot_height + vertical_spacing) - 0.05
            
            # Get legend items for this subplot
            legend_items = []
            for trace_idx, trace in enumerate(combined_fig.data):
                if trace_idx in trace_to_subplot and trace_to_subplot[trace_idx] == idx:
                    if hasattr(trace, 'name') and trace.name:
                        # Get color from trace
                        color = 'black'
                        if hasattr(trace, 'marker') and trace.marker:
                            if 'color' in trace.marker:
                                color = trace.marker['color']
                        elif hasattr(trace, 'line') and trace.line:
                            if 'color' in trace.line:
                                color = trace.line['color']
                        
                        legend_items.append(f"<span style='color:{color}'>●</span> {trace.name}")
            
            # Add annotation for this subplot's legend
            # Position it inside the plot area, not outside
            if legend_items:
                annotations.append(dict(
                    text="<br>".join(legend_items),
                    xref="paper",
                    yref="paper",
                    x=0.98,  # Inside the plot area (was 1.02 - outside)
                    y=y_pos,
                    xanchor="right",  # Anchor to right so it doesn't go outside
                    yanchor="top",
                    showarrow=False,
                    bgcolor="rgba(255,255,255,0.9)",
                    bordercolor="gray",
                    borderwidth=1,
                    borderpad=5,
                    font=dict(size=10)
                ))
        
        # Add annotations to layout (but preserve subplot titles)
        # The subplot titles are automatically created by make_subplots as annotations
        # They are the first len(figures) annotations in the layout
        # We need to preserve them when adding our custom legend annotations
        existing_annotations = []
        if hasattr(combined_fig.layout, 'annotations') and combined_fig.layout.annotations:
            # Save all existing annotations (which include subplot titles)
            existing_annotations = list(combined_fig.layout.annotations)
        
        # Combine existing annotations (subplot titles) with custom legend annotations
        all_annotations = existing_annotations + annotations
        if all_annotations:
            combined_fig.update_layout(annotations=all_annotations)
        
        # Save combined figure
        os.makedirs(output_dir, exist_ok=True)
        combined_html_path = os.path.join(output_dir, "all_validations_combined.html")
        combined_fig.write_html(combined_html_path)
        print(f"✅ Saved combined report: all_validations_combined.html")
    
    print("\n" + "="*80)
    print("✅ ALL VALIDATIONS COMPLETE")
    print("="*80)
    print(f"📁 Results saved to: {output_dir}/")
    if figures:
        print(f"📄 Combined report: all_validations_combined.html")
    
    return results

