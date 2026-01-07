# B2B Lead Classification Tool

A Python script for classifying B2B wholesale outreach leads in the **LEATHER GOODS** vertical. The tool analyzes business data from Excel files and categorizes businesses into specific lead types based on scoring rubrics.

## Features

- **Multi-dimensional scoring**: Calculates separate scores for retail buyers, distributors/wholesalers, and brand-owned retail
- **Intelligent classification**: Categorizes businesses into 5 lead types:
  - `RETAIL_BUYER` - Multi-brand retail stores likely to stock external leather brands
  - `DISTRIBUTOR_WHOLESALER` - Distributors/importers/wholesalers that buy and resell to retailers
  - `BRAND_OWNED_RETAIL` - Mono-brand, brand-owned retail stores (typically NOT wholesale buyers)
  - `NOT_RELEVANT` - Services, factories, OEM manufacturers, irrelevant businesses
  - `UNCLEAR` - Insufficient or conflicting evidence
- **Geography normalization**: Cleans and normalizes city/country data
- **Domain matching**: Identifies brand-owned stores by matching brand tokens in domain names
- **JSONL output**: Outputs structured JSON for easy integration with other tools

## Requirements

- Python 3.7+
- pandas
- openpyxl (for Excel file reading)

## Installation

```bash
pip install pandas openpyxl
```

## Usage

```bash
python classify_buyers.py <input_file.xlsx>
```

### Example

```bash
python classify_buyers.py Outscraper-Dubai-Leather.xlsx
```

The script will:
1. Read the Excel file
2. Process each row (skipping duplicates based on `place_id` or `google_id`)
3. Classify each business using the scoring rubric
4. Output JSONL format to stdout and save to `{input_file}_classified.jsonl`

## Input Format

The script expects an Excel file with the following columns (all optional, missing values handled gracefully):

- `place_id` - Google Place ID (used for deduplication)
- `google_id` - Google ID (used for deduplication if place_id missing)
- `name` - Business name
- `category`, `subtypes`, `type` - Business categories
- `website_title`, `website_description` - Website metadata
- `description`, `about` - Business descriptions
- `site` - Website URL
- `reviews`, `rating` - Review data
- `city`, `country`, `country_code` - Geography data
- `company_instagram`, `company_facebook`, `company_linkedin` - Social media
- `company_insights.description`, `company_insights.industry`, `company_insights.employees`, `company_insights.is_public` - Company insights

## Output Format

Each line in the output JSONL file contains a JSON object with:

```json
{
  "place_id": "...",
  "google_id": "...",
  "name": "...",
  "domain": "...",
  "city": "...",
  "country": "...",
  "country_code": "...",
  "retail_score": 0,
  "distributor_score": 0,
  "brand_owned_score": 0,
  "lead_type": "RETAIL_BUYER|DISTRIBUTOR_WHOLESALER|BRAND_OWNED_RETAIL|NOT_RELEVANT|UNCLEAR",
  "buyer_fit": "High|Medium|Low",
  "confidence": 0-100,
  "signals_found": ["signal1", "signal2", ...],
  "one_line_reason": "..."
}
```

## Scoring Rubric

### RETAIL_BUYER Signals
- +4: Leather retail keywords in category/subtypes/type
- +3: Leather retail keywords in website_title/website_description
- +6: Strong multi-brand language ("brands we carry", "featured brands", etc.)
- +2: Reviews >= 30
- +1: Rating >= 4.2
- +1: Instagram OR Facebook present

### DISTRIBUTOR_WHOLESALER Signals
- +6: Distributor/wholesaler keywords
- +6: Portfolio/channel language ("brand portfolio", "exclusive distributor", etc.)
- +2: LinkedIn present
- +2: Company insights industry includes wholesale/distribution keywords

### BRAND_OWNED_RETAIL Signals
- +8: Domain root matches business name
- +6: Official site language ("official site", "flagship store", etc.)
- +4: Brand-story language with NO multi-brand signals
- +4: Large company (employees >= 500) OR public company
- +12: Domain contains brand token (mono-brand override)

### Hard Negatives (applied to all scores)
- -10: Manufacturing keywords
- -8: Service-only businesses
- -6: Media/directory keywords
- -3: Empty website + generic category

## Decision Logic

Classification follows this order:

1. If `brand_owned_score >= 10` AND `retail_score < 10` AND `distributor_score < 10` → `BRAND_OWNED_RETAIL`
2. Else if `distributor_score >= 10` → `DISTRIBUTOR_WHOLESALER`
3. Else if `retail_score >= 6` → `RETAIL_BUYER`
4. Else if hard negatives triggered AND scores low → `NOT_RELEVANT`
5. Else → `UNCLEAR`

## Buyer Fit Guidance

- **High**: RETAIL_BUYER with retail_score >= 10 OR DISTRIBUTOR_WHOLESALER with distributor_score >= 14
- **Medium**: RETAIL_BUYER (6–9) OR DISTRIBUTOR_WHOLESALER (10–13) OR UNCLEAR with positive signals
- **Low**: BRAND_OWNED_RETAIL OR NOT_RELEVANT OR weak UNCLEAR

## License

MIT

