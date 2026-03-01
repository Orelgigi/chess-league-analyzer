"""
Main entry point for Chess League Analyzer
"""
import logging

from config import config
from scrapers.selenium_scraper import LegacySeleniumScraper
from elo.predictor import ELOPredictor
from data import consolidate_player_data, fill_all_players_years, validate_elo_predictions
from data.advanced_validator import run_all_validations

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def main():
    """Main execution with enhanced features"""

    print("\n" + "="*60)
    print("🏆 CHESS LEAGUE ANALYZER - ENHANCED VERSION")
    print("="*60)
    print("\nSelect mode:")
    print("1. 🕷️ Collect new data from chess.org.il")
    print("2. 📁 Consolidate player data (create ChessPlayers directory)")
    print("3. 🎯 Predict single match (manual prediction)")
    print("4. 🔬 Advanced validations (ELO formula, white advantage, league prediction)")
    print("5. 🔄 Full workflow (collect data + consolidate)")

    choice = input("\nEnter your choice (1-5): ").strip()

    if choice == "1":
        # Option 1: Scrape data from chess.org.il website
        # Collects leagues, teams, players, and game results for specified years
        print("\n🕷️  Starting data collection...")
        print("⚠️  This may take several hours depending on the years selected!")

        year_input = input("Enter years (e.g., 2023,2024,2025) or 'all' for 2015-2025: ").strip()

        if year_input.lower() == 'all':
            years = range(2015, 2026)
        else:
            try:
                years = [int(y.strip()) for y in year_input.split(',')]
            except:
                print("❌ Invalid year format")
                return

        scraper = LegacySeleniumScraper()

        try:
            scraper.collect_all_data(years=years)
            print("\n✅ Data collection completed successfully!")
            print("ℹ️  Note: Club names are automatically set to match folder names")
            
        except Exception as e:
            print(f"\n❌ Data collection failed: {e}")

    elif choice == "2":
        # Option 2: Consolidate player data and fill missing years
        # Step 1: Merge all player files from National_League into ChessPlayers directory
        # Step 2: Fetch missing years (2015-2025) from website for each player
        print("\n📁 Consolidating player data...")
        print("This will consolidate data from National_League to ChessPlayers directory")
        print("and fill missing years from website")
        
        try:
            # Step 1: Merge all player CSV files from National_League into single files per player
            print("\n📊 Step 1: Consolidating player files from National_League...")
            consolidate_player_data()
            print("✅ Player data consolidation completed!")
            
            # Step 2: For each player, check which years are missing and fetch ratings from website
            print("\n📊 Step 2: Filling missing years (2015-2025) from website...")
            print("This will check each player and fetch ratings for missing years from chess.org.il")
            try:
                fill_all_players_years()
                print("\n✅ All missing years filled successfully!")
            except Exception as e:
                print(f"\n❌ Failed to fill missing years: {e}")
                logger.error(f"Failed to fill missing years: {e}")
                import traceback
                traceback.print_exc()
        except Exception as e:
            print(f"\n❌ Consolidation failed: {e}")

    elif choice == "3":
        # Option 3: Predict outcome of a single match between two players
        # User provides player names, year, and which player plays white
        # System calculates win/draw/loss probabilities based on ELO ratings
        print("\n🎯 Single Match Prediction")
        print("="*60)
        
        predictor = ELOPredictor()
        
        player1_name = input("Enter Player 1 name (Hebrew): ").strip()
        player2_name = input("Enter Player 2 name (Hebrew): ").strip()
        
        white_input = input(f"Who plays white? (1 for {player1_name}, 2 for {player2_name}): ").strip()
        player1_is_white = white_input == "1"
        
        year_input = input("Enter year of the match (e.g., 2022): ").strip()
        try:
            year = int(year_input)
        except ValueError:
            print("❌ Invalid year format")
            return
        
        try:
            prediction = predictor.predict_match(
                player1_name=player1_name,
                player2_name=player2_name,
                player1_is_white=player1_is_white,
                year=year,
                local_only=True
            )
            
            if prediction is None:
                print("\n❌ Could not make prediction - missing ELO data for one or both players")
                return
            
            print("\n" + "="*60)
            print("MATCH PREDICTION RESULTS")
            print("="*60)
            print(f"\n{player1_name} vs {player2_name}")
            print(f"Year: {year} (using ELO from {prediction.year_used})")
            print(f"White: {player1_name if player1_is_white else player2_name}")
            print("\n" + "-"*60)
            print("WIN PROBABILITIES:")
            print(f"  {player1_name} wins: {prediction.player1_win_prob*100:.2f}%")
            print(f"  {player2_name} wins: {prediction.player2_win_prob*100:.2f}%")
            print(f"  Draw:            {prediction.draw_prob*100:.2f}%")
            print("\n" + "-"*60)
            print("ELO RATINGS:")
            print(f"  {player1_name}: {prediction.player1_elo:.0f}")
            print(f"  {player2_name}: {prediction.player2_elo:.0f}")
            print(f"  Difference: {prediction.elo_difference:.0f} points")
            print("="*60 + "\n")           
            
        except Exception as e:
            logger.error(f"Prediction failed: {e}")
            print(f"\n❌ Prediction failed: {e}")

    elif choice == "4":
        # Option 4: Run advanced validation analyses
        # 1. ELO formula validation by rating difference bins
        # 2. White advantage analysis (testing different bonus values)
        # 3. League prediction (predicting team total points)
        print("\n🔬 Advanced Validations")
        print("="*60)
        # Advanced validations require basic validation results first
        # Check if validation_summary.csv exists, if not run basic validation
        import os
        validation_summary_path = os.path.join(config.VALIDATION_OUTPUT_DIR, config.VALIDATION_SUMMARY_FILE)
        if not os.path.exists(validation_summary_path):
            print("\n⚠️  validation_summary.csv not found!")
            print("   Running basic validation first...")
            try:
                validate_elo_predictions(local_only=True)
            except Exception as e:
                print(f"❌ Basic validation failed: {e}")
                return
        
        try:
            run_all_validations(local_only=True)
            print("\n✅ Advanced validations completed!")
        except Exception as e:
            print(f"\n❌ Advanced validations failed: {e}")
            logger.error(f"Advanced validations failed: {e}")
            import traceback
            traceback.print_exc()

    elif choice == "5":
        # Option 5: Complete workflow - collect data then consolidate
        # First scrapes all data from website, then consolidates player files
        # This is a combination of options 1 and 2
        print("\n🔄 Full Workflow Mode")
        print("="*60)
        print("⚠️  This may take several hours!")

        confirm = input("\nContinue? (yes/no): ").strip().lower()
        if confirm != 'yes':
            print("❌ Operation cancelled")
            return

        # Step 1: Collect data from website (using all years from config)
        print("\n📊 Collecting data from chess.org.il...")
        scraper = LegacySeleniumScraper()

        try:
            scraper.collect_all_data(years=config.YEARS)
            print("✅ Data collection completed")
        except Exception as e:
            print(f"❌ Data collection failed: {e}")
            logger.error(f"Data collection failed: {e}")
            import traceback
            traceback.print_exc()
            return

        # Step 2: Consolidate player data
        print("📊 Consolidating player data...")
        try:
            consolidate_player_data()
            fill_all_players_years()
            print("✅ Full workflow completed successfully!")
        except Exception as e:
            print(f"❌ Consolidation failed: {e}")
            logger.error(f"Consolidation failed: {e}")
            import traceback
            traceback.print_exc()
            return

    else:
        print("❌ Invalid choice")


if __name__ == "__main__":
    while True:
        main()
        choice = input("Do you want to Quit? (y/any key): ").strip().lower()
        if choice == 'y' or choice == 'yes' or choice == 'Y' or choice == 'YES':
            print("Thank you for using the Chess League Analyzer! Goodbye!")
            break
