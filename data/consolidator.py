"""
Data consolidation functions for chess league data
"""
import os
import re
import csv
import time
import logging

from config import config
from utils import safe_filename
from elo.predictor import ELOPredictor

logger = logging.getLogger(__name__)


def consolidate_player_data(base_dir: str = config.OUTPUT_DIR, output_dir: str = "ChessPlayers"):
    """
    Consolidate all player data from National_League directory structure into individual CSV files.
    
    Scans all player CSV files in National_League/{year}/{team}/ directories and merges
    them into single files per player in the ChessPlayers directory. Each player will have
    one CSV file containing all their data across all years and teams.
    
    Args:
        base_dir: Root directory containing National_League data (default: config.OUTPUT_DIR)
        output_dir: Directory where consolidated player files will be saved (default: "ChessPlayers")
    """
    logger.info(f"\n{'=' * 60}")
    logger.info("CONSOLIDATING PLAYER DATA")
    logger.info(f"{'=' * 60}")
    
    # Create output directory
    os.makedirs(output_dir, exist_ok=True)
    
    # Dictionary to store all player data: {player_name: [rows]}
    players_data = {}
    
    # Walk through all directories
    if not os.path.exists(base_dir):
        logger.error(f"Directory {base_dir} does not exist!")
        return
    
    total_files = 0
    processed_files = 0
    
    for root, dirs, files in os.walk(base_dir):
        for filename in files:
            # Skip Games_Data.csv files
            if filename == "Games_Data.csv":
                continue
            
            # Only process CSV files
            if not filename.endswith('.csv'):
                continue
            
            total_files += 1
            filepath = os.path.join(root, filename)
            
            try:
                # Extract player name from filename (with all special characters preserved)
                # Format: 01_PlayerName.csv -> PlayerName (remove numeric prefix and underscores)
                player_name = filename.replace('.csv', '')
                # Remove numeric prefix (01_, 02_, etc.)
                player_name = re.sub(r'^\d+_', '', player_name)
                # Replace underscores with spaces for better readability
                player_name = player_name.replace('_', ' ')
                
                # Read the CSV file
                with open(filepath, 'r', encoding='utf-8-sig') as f:
                    reader = csv.DictReader(f)
                    rows = list(reader)
                
                if not rows:
                    continue
                
                # Add rows to player's data
                if player_name not in players_data:
                    players_data[player_name] = []
                
                players_data[player_name].extend(rows)
                processed_files += 1
                    
            except Exception as e:
                logger.warning(f"Error processing {filepath}: {e}")
                continue
    
    logger.info(f"Processed {processed_files}/{total_files} player files")
    logger.info(f"Found {len(players_data)} unique players")
    
    # Write consolidated data for each player
    saved_count = 0
    for player_name, rows in players_data.items():
        if not rows:
            continue
        
        try:
            # Create safe filename (with special characters preserved)
            safe_name = safe_filename(player_name)
            output_file = os.path.join(output_dir, f"{safe_name}.csv")
            
            # Get all unique fieldnames from all rows
            fieldnames = set()
            for row in rows:
                fieldnames.update(row.keys())
            
            # Remove player name field if it exists (not needed in CSV)
            fieldnames.discard('שם שחקן')
            for row in rows:
                row.pop('שם שחקן', None)
            
            # Write to CSV
            with open(output_file, 'w', newline='', encoding='utf-8-sig') as f:
                writer = csv.DictWriter(f, fieldnames=sorted(fieldnames))
                writer.writeheader()
                writer.writerows(rows)
            
            saved_count += 1
            if saved_count % 50 == 0:
                logger.info(f"Saved {saved_count} player files...")
                
        except Exception as e:
            logger.error(f"Error saving data for {player_name}: {e}")
            continue
    
    logger.info(f"\n✅ Successfully consolidated data for {saved_count} players")
    logger.info(f"📁 Output directory: {output_dir}")
    logger.info(f"{'=' * 60}\n")


def fill_all_players_years(players_dir: str = None, years: range = None):
    """
    Fill missing years for all players by fetching ratings from chess.org.il website.
    
    For each player CSV file, identifies which years are missing,
    then searches the website for rating data for those years and adds them to the CSV.
    This ensures complete historical data for all players.
    
    Args:
        players_dir: Directory containing player CSV files (default: config.PLAYERS_DIR)
        years: Range of years to check and fill (default: config.YEARS)
    """
    if players_dir is None:
        players_dir = config.PLAYERS_DIR
    if years is None:
        years = config.YEARS
    
    logger.info(f"\n{'=' * 60}")
    logger.info(f"FILLING ALL PLAYERS YEARS ({min(years)}-{max(years)})")
    logger.info(f"{'=' * 60}")
    
    if not os.path.exists(players_dir):
        logger.error(f"Directory {players_dir} does not exist!")
        return
    
    # Get all CSV files
    csv_files = [f for f in os.listdir(players_dir) if f.endswith('.csv')]
    logger.info(f"Found {len(csv_files)} player CSV files")
    
    predictor = ELOPredictor(players_dir=players_dir)
    processed_count = 0
    updated_count = 0
    total_missing_years = 0
    total_filled_years = 0
    
    for filename in csv_files:
        filepath = os.path.join(players_dir, filename)
        
        try:
            # Extract player name from filename (with all special characters preserved)
            player_name = filename.replace('.csv', '').replace('_', ' ')
            
            # Read existing CSV
            with open(filepath, 'r', encoding='utf-8-sig') as f:
                reader = csv.DictReader(f)
                rows = list(reader)
            
            if not rows:
                logger.warning(f"No data in {filename}, skipping...")
                continue
            
            # Get existing years
            existing_years = set()
            for row in rows:
                year_str = row.get('שנת משחק', '').strip()
                if year_str:
                    try:
                        existing_years.add(int(year_str))
                    except ValueError:
                        pass
            
            # Find missing years
            missing_years = [year for year in years if year not in existing_years]
            
            if not missing_years:
                logger.info(f"✓ {player_name}: All years present ({min(years)}-{max(years)})")
                processed_count += 1
                continue
            
            total_missing_years += len(missing_years)
            logger.info(f"📝 {player_name}: Missing {len(missing_years)} years: {missing_years}")
            
            # Get data from second row (index 1) for copying, or first row if only one row
            birth_year = ""
            player_number = ""
            if len(rows) >= 2:
                second_row = rows[1]
                birth_year = second_row.get('שנת לידה', '').strip()
                player_number = second_row.get('מספר שחקן', '').strip()
            elif len(rows) >= 1:
                first_row = rows[0]
                birth_year = first_row.get('שנת לידה', '').strip()
                player_number = first_row.get('מספר שחקן', '').strip()
            
            # Fetch ratings for missing years
            filled_count = 0
            for year in missing_years:
                logger.info(f"  🔍 Fetching rating for {player_name} year {year}...")
                
                # Use get_player_elo_from_website_with_details to get rating
                # Search directly for the year we want (e.g., if we want 2016, search for 2016)
                result = predictor.get_player_elo_from_website_with_details(player_name, target_year=year)
                
                if result:
                    rating, date_str, year_found = result
                    # Save to CSV - use the actual year as game year
                    predictor.save_player_rating_to_csv(player_name, year, rating, date_str)
                    filled_count += 1
                    total_filled_years += 1
                    logger.info(f"  ✅ Saved rating {rating} for {player_name} year {year}")
                else:
                    logger.warning(f"  ✗ Could not fetch rating for {player_name} year {year}")
                
                # Add small delay to avoid overwhelming the website
                time.sleep(config.REQUEST_DELAY)
            
            if filled_count > 0:
                updated_count += 1
                logger.info(f"  ✅ Updated {player_name} with {filled_count} new years")
            
            processed_count += 1
            
            # Progress update every 10 players
            if processed_count % 10 == 0:
                logger.info(f"\n📊 Progress: {processed_count}/{len(csv_files)} players processed")
                logger.info(f"   Filled {total_filled_years}/{total_missing_years} missing years\n")
            
        except Exception as e:
            logger.error(f"Error processing {filename}: {e}")
            import traceback
            logger.error(traceback.format_exc())
            continue
    
    logger.info(f"\n{'=' * 60}")
    logger.info(f"✅ Processed {processed_count} players")
    logger.info(f"✅ Updated {updated_count} player files")
    logger.info(f"✅ Filled {total_filled_years} missing years out of {total_missing_years} total missing")
    logger.info(f"{'=' * 60}\n")

