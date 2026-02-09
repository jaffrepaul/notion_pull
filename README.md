# Notion PII Sanitization Pipeline

A Python pipeline to extract content from Notion databases, automatically detect and remove personally identifiable information (PII), and prepare sanitized content for LLM analysis.

## Features

- **Notion Integration**: Extract pages, properties, and content from Notion databases
- **Google Docs Support**: Automatically fetch and process linked Google Docs (Gemini Notes)
- **Automated PII Detection**: Using Microsoft Presidio + spaCy for accurate detection of:
  - Names (PERSON entities)
  - Email addresses
  - Phone numbers
  - Social Security Numbers
  - Credit card numbers
- **Smart Sanitization**: Replace PII with consistent placeholders (`[PERSON_1]`, `[EMAIL_1]`)
- **Review Interface**: Generate detailed reports for manual verification
- **LLM-Ready Output**: Clean markdown files ready for copy/paste to any LLM

## How PII Detection Works

This pipeline uses two complementary technologies for accurate PII detection:

**spaCy** (`en_core_web_lg` model):
- The underlying NLP engine providing Named Entity Recognition (NER)
- Uses a neural network trained on large text corpora to identify names (PERSON entities)
- The "lg" (large) model (~500MB) provides better accuracy for unusual/international names

**Microsoft Presidio**:
- The PII detection framework that orchestrates the analysis
- Combines spaCy's NER with pattern-based recognizers for structured PII (emails, phones, SSNs, credit cards)
- Provides confidence scoring (0-1) for each detection
- Offers a unified API and extensibility for custom recognizers

```
Text → Presidio AnalyzerEngine
         ├── spaCy NER → detects names (PERSON)
         └── Regex recognizers → detects emails, phones, SSNs, credit cards
              ↓
       Combined results with confidence scores
```

## Prerequisites

- Python 3.8 or higher
- Notion workspace with owner/admin access (to create integration)
- Google Cloud account (for Google Docs API - free tier is sufficient)

## Installation

### 1. Clone or Download

```bash
cd notion_pull
```

### 2. Create Virtual Environment (Recommended)

```bash
python -m venv venv

# On macOS/Linux:
source venv/bin/activate

# On Windows:
venv\Scripts\activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Download spaCy Language Model

```bash
python -m spacy download en_core_web_lg
```

This downloads the large English model (~500MB) needed for accurate name detection.

## API Setup

### Notion API Setup (5-10 minutes)

#### Step 1: Create a Notion Integration

1. Go to https://www.notion.so/my-integrations
2. Click **"+ New integration"**
3. Fill in:
   - **Name**: "PII Sanitization Pipeline" (or any name)
   - **Associated workspace**: Select your workspace
   - **Type**: Internal integration
4. Click **"Submit"**
5. Copy the **"Internal Integration Token"** (starts with `secret_...`)
   - You'll add this to your `.env` file

#### Step 2: Get Your Database ID

1. Open your Notion database in a browser
2. Copy the URL, which looks like:
   ```
   https://www.notion.so/workspace/DATABASE_ID?v=...
   ```
3. The `DATABASE_ID` is the 32-character code between your workspace name and the `?v=`
   - Example: `https://notion.so/myworkspace/YOUR_DATABASE_ID_HERE?v=...`
   - Database ID = `YOUR_DATABASE_ID_HERE`

#### Step 3: Share Database with Integration

1. Open your Notion database page
2. Click the **"⋯"** (three dots) menu in top-right
3. Scroll to **"Connections"** or **"Add connections"**
4. Search for your integration name (e.g., "PII Sanitization Pipeline")
5. Click to add it
6. Your integration now has access to the database

### Google Docs API Setup (10-15 minutes)

Since you're using Gemini, you likely already have a Google Cloud project!

#### Step 1: Access Google Cloud Console

1. Go to https://console.cloud.google.com/
2. Sign in with your Google account
3. Select your existing project or create a new one:
   - Click project dropdown at top
   - Click **"New Project"**
   - Name: "Notion PII Pipeline"
   - Click **"Create"**

#### Step 2: Enable Google Docs API

1. Go to **"APIs & Services"** > **"Library"**
   - Or visit: https://console.cloud.google.com/apis/library
2. Search for **"Google Docs API"**
3. Click on it, then click **"Enable"**

#### Step 3: Create Service Account

1. Go to **"APIs & Services"** > **"Credentials"**
   - Or visit: https://console.cloud.google.com/apis/credentials
2. Click **"+ Create Credentials"** at top
3. Select **"Service Account"**
4. Fill in:
   - **Service account name**: "notion-docs-reader"
   - **Description**: "Read Google Docs for PII sanitization"
5. Click **"Create and Continue"**
6. Skip optional steps (click **"Continue"** then **"Done"**)

#### Step 4: Download Credentials

1. On the Credentials page, find your service account
2. Click on the service account email
3. Go to **"Keys"** tab
4. Click **"Add Key"** > **"Create new key"**
5. Choose **"JSON"** format
6. Click **"Create"**
7. A JSON file downloads (e.g., `notion-pii-pipeline-abc123.json`)
8. **Move this file** to your project directory
9. **Rename it** to `google_credentials.json`

#### Step 5: Share Google Docs with Service Account

Your Google Docs are private by default. You need to share them:

**Option A: Share a Folder (Recommended)**

1. Put all your transcription docs in one Google Drive folder
2. Right-click the folder > **"Share"**
3. Add the service account email (from step 3.2 above)
   - Example: `YOUR_SERVICE_ACCOUNT@YOUR_PROJECT.iam.gserviceaccount.com`
4. Give **"Viewer"** access
5. All docs in the folder are now accessible

**Option B: Share Individual Docs**

1. The script will try to access each doc
2. If access is denied, you'll see error messages with the doc URLs
3. Open each doc and click **"Share"**
4. Add the service account email
5. Give **"Viewer"** access

### Create .env File

1. Copy the example file:

   ```bash
   cp .env.example .env
   ```

2. Edit `.env` and add your credentials:
   ```bash
   NOTION_API_TOKEN=secret_YOUR_NOTION_TOKEN_HERE
   NOTION_DATABASE_ID=YOUR_DATABASE_ID_HERE
   GOOGLE_CREDENTIALS_PATH=./google_credentials.json
   ```

### Test Your Setup

```bash
python main.py test
```

You should see:

```
✅ Configuration is valid
✅ Notion API connection successful
✅ Google Docs API connection successful

ALL TESTS PASSED
```

If you see errors, check the messages and verify your configuration.

## Commands Reference

| Command | Description |
|---------|-------------|
| `python main.py test` | Test configuration and API connections |
| `python main.py extract` | Extract content from Notion database |
| `python main.py sanitize` | Detect and sanitize PII in extracted content |
| `python main.py review` | Generate review report for manual verification |
| `python main.py prepare` | Prepare LLM-ready output files |
| `python main.py all` | Run complete pipeline (extract → sanitize → review) |
| `python main.py archive` | Archive current data to timestamped folder |
| `python main.py clean` | Delete all data (prompts for confirmation) |
| `python main.py embed` | Generate embeddings for semantic search |
| `python main.py search "query"` | Search calls by natural language query |

**Options:**
| Flag | Description |
|------|-------------|
| `--skip-google-docs` | Skip fetching Google Docs (extract command only) |

## Usage

### Quick Start (Recommended)

Run the entire pipeline:

```bash
python main.py all
```

This will:

1. Extract all pages from Notion
2. Fetch Google Docs content
3. Detect and sanitize PII
4. Generate a review report

Then manually review the report and generate LLM-ready files:

```bash
python main.py prepare
```

### Step-by-Step Usage

For more control, run each step individually:

#### 1. Extract Content

```bash
python main.py extract
```

Extracts all pages from your Notion database and saves to `data/raw/`.

#### 2. Detect & Sanitize PII

```bash
python main.py sanitize
```

Analyzes content for PII and replaces it with placeholders. Saves to `data/sanitized/`.

#### 3. Generate Review Report

```bash
python main.py review
```

Creates a detailed report showing:

- All detected PII with context
- Original vs sanitized comparisons
- Confidence scores

Report saved to: `data/review/review_report.md`

**IMPORTANT**: Open and review this file before proceeding!

#### 4. Prepare LLM Output

After reviewing and verifying the sanitization:

```bash
python main.py prepare
```

Generates clean markdown files in `data/llm_ready/`:

- `combined_content.md` - All pages in one file
- `pages/` - Individual page files
- `sample_prompts.md` - Suggested LLM prompts

### Using the LLM Output

1. Open `data/llm_ready/combined_content.md`
2. Copy the contents
3. Paste into your LLM (Claude, ChatGPT, etc.)
4. Use the sample prompts from `sample_prompts.md`

Example prompt:

```
Please analyze this Notion database content and provide:
1. Executive summary
2. Key themes and patterns
3. Main takeaways

Note: [PERSON_X] and [EMAIL_X] are anonymized placeholders.

[paste content here]
```

## Output Files

```
data/
├── raw/                          # Original extracted data (CONTAINS PII)
│   ├── all_pages.json
│   └── [individual page files]
├── sanitized/                    # Sanitized data
│   ├── sanitized_pages.json
│   ├── pii_mappings.json        # KEEP SECURE - Maps placeholders to original PII
│   └── sanitization_report.json
├── review/                       # Review reports
│   ├── review_report.md         # Main report to review
│   └── pages/                   # Individual page previews
└── llm_ready/                    # LLM-ready output (NO PII)
    ├── combined_content.md      # All pages combined
    ├── pages/                   # Individual page files
    ├── metadata.json
    └── sample_prompts.md
```

## Security Notes

**IMPORTANT**:

- **Never commit `.env` or `google_credentials.json`** to git
- **Never share `data/` directory** - it contains original PII
- **Especially guard `pii_mappings.json`** - it maps placeholders back to real PII
- Only share files from `data/llm_ready/` - these are sanitized

## Troubleshooting

### "Workspace owner" Error

If you see:

```
You are not an owner of any workspaces
```

**Solution**: Contact your Notion workspace owner/admin to either:

1. Give you owner/admin access, OR
2. Create the integration for you and share the token

### "Access denied" to Google Doc

If you see:

```
Access denied to document [DOC_ID]
```

**Solution**: Share the Google Doc with your service account email:

1. Open the Google Doc
2. Click "Share"
3. Add: `YOUR_SERVICE_ACCOUNT@YOUR_PROJECT.iam.gserviceaccount.com`
4. Give "Viewer" access

### spaCy Model Missing

If you see:

```
Can't find model 'en_core_web_lg'
```

**Solution**:

```bash
python -m spacy download en_core_web_lg
```

### Presidio Not Finding Names

If many names are missed:

1. Check confidence threshold in `core/sanitizer.py` (default: 0.5)
2. Names in all lowercase might be missed
3. Non-English names may have lower confidence
4. Review the `review_report.md` and manually check

## Advanced Usage

### Adjusting PII Detection Confidence

Edit `core/sanitizer.py` and change:

```python
sanitizer = Sanitizer(min_confidence=0.3)  # Lower = more detections (more false positives)
```

### Skip Google Docs

If you don't have Google Docs or want to skip them:

```bash
python main.py extract --skip-google-docs
```

### Process Specific Pages

Edit `core/extract_notion.py` to add filters in the database query.

## Dependencies

- `notion-client` - Notion API
- `google-api-python-client` - Google Docs API
- `presidio-analyzer` - PII detection
- `presidio-anonymizer` - PII anonymization
- `spacy` - NLP/entity recognition
- `python-dotenv` - Environment variables
- `tqdm` - Progress bars
- `colorama` - Terminal colors

## Workflow Diagram

```
┌─────────────────┐
│ Notion Database │
└────────┬────────┘
         │
         ↓
┌─────────────────┐
│    Extract      │  python main.py extract
│  + Google Docs  │
└────────┬────────┘
         │
         ↓
┌─────────────────┐
│  Detect PII     │  python main.py sanitize
│  (Presidio)     │
└────────┬────────┘
         │
         ↓
┌─────────────────┐
│   Sanitize      │  Replace PII with placeholders
│  [PERSON_1]     │
└────────┬────────┘
         │
         ↓
┌─────────────────┐
│ Generate Review │  python main.py review
│     Report      │
└────────┬────────┘
         │
         ↓
┌─────────────────┐
│  Manual Review  │  👤 YOU: Check review_report.md
│   (You check)   │
└────────┬────────┘
         │
         ↓
┌─────────────────┐
│  Prepare for    │  python main.py prepare
│      LLM        │
└────────┬────────┘
         │
         ↓
┌─────────────────┐
│ Copy to LLM     │  👤 YOU: Copy/paste to Claude, etc.
│  (Claude, etc)  │
└─────────────────┘
```

## License

MIT License - Feel free to use and modify

## Support

For issues or questions:

1. Check the Troubleshooting section above
2. Review the logs in the console output
3. Check that all API credentials are correct
4. Ensure all dependencies are installed

## Future Enhancements

Potential additions:

- Web UI for review
- Direct LLM API integration
- Support for more PII types (addresses, etc.)
- Batch processing for large databases
- Export back to Notion

## Credits

Built with:

- [Microsoft Presidio](https://microsoft.github.io/presidio/) - PII detection
- [spaCy](https://spacy.io/) - NLP
- [Notion API](https://developers.notion.com/) - Notion integration
- [Google Docs API](https://developers.google.com/docs/api) - Google Docs access
