# 🏆 Chess League Analyzer

Advanced system for collecting, analyzing, and predicting chess match results from the Israeli Chess League.

---

## ⚡ Quick Start

**1. Create virtual environment (recommended):**
```bash
python -m venv .venv
```

**2. Activate virtual environment:**
```bash
# Windows PowerShell:
.venv\Scripts\Activate.ps1

# Windows CMD:
.venv\Scripts\activate.bat

# Linux/Mac:
source .venv/bin/activate
```

**3. Install dependencies:**
```bash
python -m pip install -r requirements.txt
```

**4. Run the application:**
```bash
python main.py
```

**Note:** If you prefer not to use a virtual environment, you can skip steps 1-2 and install dependencies directly.

---

## 🎯 Features

- **Data Collection** - Automated scraping from chess.org.il (2015-2025)
- **Player Data Consolidation** - Unified CSV files per player
- **Match Prediction** - ELO-based win/draw/loss probabilities
- **Advanced Validation** - ELO formula validation, white advantage analysis, league predictions

---

## 📦 Requirements

- Python 3.8 or higher
- Chrome/Chromium browser (for Selenium)
- Internet connection

### Dependencies

- `requests`, `beautifulsoup4` - Web scraping
- `selenium`, `webdriver-manager` - Dynamic content scraping
- `pandas`, `numpy` - Data processing
- `rapidfuzz` - Fuzzy name matching
- `plotly` - Interactive visualization
- `lxml` - Faster BeautifulSoup parsing (optional)

---

## 💻 Usage

### Main Menu Options

```
1. 🕷️  Collect new data from chess.org.il
2. 📁 Consolidate player data (create ChessPlayers directory)
3. 🎯 Predict single match (manual prediction)
4. 🔬 Advanced validations (ELO formula, white advantage, league prediction)
5. 🔄 Full workflow (collect data + consolidate)
```

### Example: Predict a Match

```
Select: 3
Enter Player 1 name: אברגיל טל
Enter Player 2 name: גלפנד בוריס
Who plays white? (1 for אברגיל טל, 2 for גלפנד בוריס): 1
Enter year of the match (e.g., 2022): 2023
```

Output includes:
- Win/draw/loss probabilities
- ELO ratings for both players
- ELO difference

---

## 📁 Project Structure

```
final/
├── main.py                  # ⭐ Main entry point
├── config.py                # Configuration settings
├── utils.py                 # Utility functions
├── requirements.txt         # Python dependencies
│
├── scrapers/                # Web scraping package
│   ├── base_scraper.py
│   ├── beautifulsoup_scraper.py
│   └── selenium_scraper.py
│
├── elo/                     # ELO prediction package
│   ├── models.py
│   └── predictor.py
│
├── data/                    # Data management & validation
│   ├── consolidator.py
│   ├── validator.py
│   └── advanced_validator.py
│
├── National_League/         # Scraped league data (auto-generated)
│   └── [year]/[team]/Games_Data.csv, [player].csv
│
├── ChessPlayers/            # Consolidated player data (auto-generated)
│   └── [player_name].csv
│
└── ELO_Validation_Results/  # Validation output (auto-generated)
    ├── validation_summary.csv
    ├── league_predictions.csv
    ├── analysis_2025.csv
    └── all_validations_combined.html
```

---

## ⚙️ Configuration

Edit `config.py` to customize settings:

```python
@dataclass
class Config:
    BASE_URL: str = "https://www.chess.org.il"
    OUTPUT_DIR: str = "National_League"
    PLAYERS_DIR: str = "ChessPlayers"
    YEARS: range = range(2015, 2026)
    ELO_WHITE_BONUS: int = 48
    K_FACTOR: int = 400
    DEFAULT_ELO: int = 1300
    MIN_WIN_PROB: float = 0.01
    VALIDATION_OUTPUT_DIR: str = "ELO_Validation_Results"
```

---

## 🐛 Troubleshooting

### Python Not Working

**Solution:**
1. Download from: https://www.python.org/downloads/
2. **Check "Add Python to PATH"** during installation
3. Close and reopen terminal/PowerShell
4. Verify: `python --version`

### ModuleNotFoundError

**Solution:**
1. Make sure you're in the project root directory:
   ```bash
   cd path/to/final
   python main.py
   ```

2. Install dependencies:
   ```bash
   python -m pip install -r requirements.txt
   ```

3. Verify project structure: Make sure all packages have `__init__.py` files

### Selenium Issues

**Solution:**
- Ensure Chrome is installed
- Install: `pip install webdriver-manager`
- Check internet connection

---

## 🔍 Technical Notes

- **Scraping:** Uses BeautifulSoup (fast) and Selenium (for dynamic content)
- **Player Search:** Fuzzy matching for name variations
- **File Encoding:** UTF-8 with BOM (Excel-compatible)
- **Code Structure:** Object-oriented with separate packages

