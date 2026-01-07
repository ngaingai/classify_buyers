import pandas as pd
import json
import re
import sys
from typing import Dict, List, Tuple

def normalize_text(text) -> str:
    """Normalize text for analysis."""
    if pd.isna(text) or text is None:
        return ""
    return str(text).lower().strip()

def extract_domain(site) -> str:
    """Extract domain from site URL."""
    if pd.isna(site) or not site:
        return ""
    site_str = str(site).lower().strip()
    # Remove protocol
    site_str = re.sub(r'^https?://', '', site_str)
    # Remove www.
    site_str = re.sub(r'^www\.', '', site_str)
    # Remove trailing slash
    site_str = site_str.rstrip('/')
    # Get domain (first part before /)
    domain = site_str.split('/')[0]
    return domain

def get_field_value(row: pd.Series, field_name: str) -> str:
    """Get field value, handling nested fields like company_insights.description."""
    if '.' in field_name:
        # Try direct access first (pandas might flatten it with underscore)
        try:
            # Try with dot notation
            value = row.get(field_name, '')
            if value is not None and not (isinstance(value, pd.Series) and value.empty):
                if not pd.isna(value):
                    return normalize_text(value)
        except (KeyError, AttributeError, ValueError):
            pass
        
        # Try with underscore notation (pandas often flattens nested fields)
        underscore_name = field_name.replace('.', '_')
        try:
            value = row.get(underscore_name, '')
            if value is not None and not (isinstance(value, pd.Series) and value.empty):
                if not pd.isna(value):
                    return normalize_text(value)
        except (KeyError, AttributeError, ValueError):
            pass
        
        # If field doesn't exist, return empty string
        return ""
    else:
        try:
            value = row.get(field_name, '')
            if value is not None and not (isinstance(value, pd.Series) and value.empty):
                if not pd.isna(value):
                    return normalize_text(value)
            return ""
        except (KeyError, AttributeError, ValueError):
            return ""

def normalize_brand_token(text: str) -> str:
    """Normalize text to brand token: lowercase, remove accents, remove punctuation, remove spaces."""
    if not text:
        return ""
    
    # Convert to lowercase
    text = text.lower()
    
    # Remove accents (simple approach - replace common accented characters)
    import unicodedata
    text = unicodedata.normalize('NFD', text)
    text = ''.join(c for c in text if unicodedata.category(c) != 'Mn')
    
    # Remove punctuation and spaces
    text = re.sub(r'[^\w]', '', text)
    
    return text

def extract_domain_root(domain: str) -> str:
    """Extract domain root without TLD (e.g., 'hermes' from 'hermes.com')."""
    if not domain:
        return ""
    
    # Remove protocol if present
    domain = re.sub(r'^https?://', '', domain)
    # Remove www. if present
    domain = re.sub(r'^www\.', '', domain)
    # Remove trailing slash
    domain = domain.rstrip('/')
    # Get domain part (before first /)
    domain = domain.split('/')[0]
    # Remove TLD (everything after last dot)
    if '.' in domain:
        domain = domain.rsplit('.', 1)[0]
    
    return domain.lower()

def calculate_leather_scores(row: pd.Series) -> Tuple[int, int, int, List[str], bool]:
    """
    Calculate scores for leather goods vertical classification.
    Returns: (retail_score, distributor_score, brand_owned_score, signals, has_hard_negative)
    """
    # Initialize scores
    retail_score = 0
    distributor_score = 0
    brand_owned_score = 0
    signals = []
    has_hard_negative = False
    
    # Get all text fields
    category = normalize_text(row.get('category', ''))
    subtypes = normalize_text(row.get('subtypes', ''))
    type_val = normalize_text(row.get('type', ''))
    website_title = normalize_text(row.get('website_title', ''))
    website_description = normalize_text(row.get('website_description', ''))
    description = normalize_text(row.get('description', ''))
    about = normalize_text(row.get('about', ''))
    company_insights_desc = get_field_value(row, 'company_insights.description')
    company_insights_industry = get_field_value(row, 'company_insights.industry')
    
    # Combine all text for keyword searches
    text_parts = [
        category, subtypes, type_val, website_title, website_description,
        description, about, company_insights_desc, company_insights_industry
    ]
    text_parts = [str(p) if p else '' for p in text_parts]
    all_text = ' '.join(text_parts)
    
    category_subtype_type = ' '.join([category, subtypes, type_val])
    website_text = ' '.join([website_title, website_description])
    
    # Extract domain for use throughout
    domain = extract_domain(row.get('site', ''))
    
    # A) RETAIL BUYER SIGNALS (Leather-Specific)
    
    # +4 if category/subtypes/type include leather retail keywords
    leather_retail_keywords = [
        'leather goods store', 'leather boutique', 'handbags store',
        'bags & accessories', 'handbags & accessories',
        'fine leather goods', 'leather accessories',
        "men's accessories store", "women's accessories store"
    ]
    for kw in leather_retail_keywords:
        if kw in category_subtype_type:
            retail_score += 4
            signals.append(f"Leather retail category: {kw}")
            break
    
    # +3 if website_title or website_description include leather retail keywords
    website_leather_keywords = [
        'leather boutique', 'leather goods', 'handbags', 'bags', 'accessories',
        'curated', 'premium accessories', 'select shop', 'concept store'
    ]
    for kw in website_leather_keywords:
        if kw in website_text:
            retail_score += 3
            signals.append(f"Website leather keyword: {kw}")
            break
    
    # +6 if any text includes STRONG multi-brand language
    strong_multi_brand = [
        'brands we carry', 'brand selection', 'featured brands',
        'shop by brand', 'multiple designers', 'independent brands'
    ]
    for phrase in strong_multi_brand:
        if phrase in all_text:
            retail_score += 6
            signals.append(f"Strong multi-brand language: {phrase}")
            break
    
    # +2 if reviews >= 30
    reviews = row.get('reviews', 0)
    if not pd.isna(reviews):
        try:
            reviews_num = float(reviews)
            if reviews_num >= 30:
                retail_score += 2
                signals.append(f"Reviews >= 30 ({int(reviews_num)})")
        except (ValueError, TypeError):
            pass
    
    # +1 if rating >= 4.2
    rating = row.get('rating', 0)
    if not pd.isna(rating):
        try:
            rating_num = float(rating)
            if rating_num >= 4.2:
                retail_score += 1
                signals.append(f"Rating >= 4.2 ({rating_num:.1f})")
        except (ValueError, TypeError):
            pass
    
    # +1 if Instagram OR Facebook is present
    instagram = row.get('company_instagram', '') or row.get('instagram', '')
    facebook = row.get('company_facebook', '') or row.get('facebook', '')
    if (not pd.isna(instagram) and instagram) or (not pd.isna(facebook) and facebook):
        retail_score += 1
        signals.append("Social media presence (Instagram/Facebook)")
    
    # B) DISTRIBUTOR / WHOLESALER SIGNALS (Leather-Specific)
    
    # +6 if any text includes distributor/wholesaler keywords
    distributor_keywords = [
        'leather goods distributor', 'handbag distributor',
        'accessories distributor', 'leather importer',
        'leather wholesaler', 'bag wholesaler'
    ]
    for kw in distributor_keywords:
        if kw in all_text:
            distributor_score += 6
            signals.append(f"Distributor keyword: {kw}")
            break
    
    # +6 if any text includes portfolio/channel language
    portfolio_keywords = [
        'brand portfolio', 'brands represented',
        'exclusive distributor', 'authorized distributor',
        'regional distributor', 'retail partners',
        'supply to retailers', 'b2b distribution'
    ]
    for kw in portfolio_keywords:
        if kw in all_text:
            distributor_score += 6
            signals.append(f"Portfolio/channel language: {kw}")
            break
    
    # +2 if company_linkedin is present
    linkedin = row.get('company_linkedin', '') or row.get('linkedin', '')
    if not pd.isna(linkedin) and linkedin:
        distributor_score += 2
        signals.append("LinkedIn presence")
    
    # +2 if company_insights.industry includes wholesale/distribution keywords
    if company_insights_industry:
        ci_lower = company_insights_industry.lower()
        if any(kw in ci_lower for kw in ['wholesale', 'distribution', 'import', 'export']):
            distributor_score += 2
            signals.append(f"Company insights industry: {company_insights_industry}")
    
    # C) BRAND-OWNED RETAIL (Mono-Brand) SIGNALS
    
    # +8 if normalized domain root matches normalized business name
    business_name = normalize_text(row.get('name', ''))
    if business_name and domain:
        brand_token = normalize_brand_token(business_name)
        domain_root = normalize_brand_token(extract_domain_root(domain))
        if brand_token and domain_root:
            if brand_token == domain_root or (len(brand_token) >= 3 and len(domain_root) >= 3 and 
                                             (brand_token in domain_root or domain_root in brand_token)):
                brand_owned_score += 8
                signals.append("Domain matches brand name")
    
    # +6 if any text includes official site language
    official_site_keywords = [
        'official site', 'official website', 'flagship store',
        'discover our collection'
    ]
    for kw in official_site_keywords:
        if kw in all_text:
            brand_owned_score += 6
            signals.append(f"Official site language: {kw}")
            break
    
    # +4 if strong brand-story language appears with NO multi-brand signals
    brand_story_keywords = [
        'maison', 'heritage', 'craftsmanship since',
        'our artisans', 'our atelier',
        'handcrafted in italy', 'handcrafted in france'
    ]
    has_multi_brand = any(phrase in all_text for phrase in strong_multi_brand)
    if not has_multi_brand:
        for kw in brand_story_keywords:
            if kw in all_text:
                brand_owned_score += 4
                signals.append(f"Brand-story language: {kw}")
                break
    
    # +4 if company_insights.employees >= 500 OR company_insights.is_public = true
    employees = None
    try:
        employees = row.get('company_insights.employees', '')
        if pd.isna(employees) or not employees:
            employees = row.get('company_insights_employees', '')
    except (KeyError, AttributeError):
        pass
    
    is_public = None
    try:
        is_public = row.get('company_insights.is_public', '')
        if pd.isna(is_public) or not is_public:
            is_public = row.get('company_insights_is_public', '')
    except (KeyError, AttributeError):
        pass
    
    if employees and not pd.isna(employees):
        try:
            employees_num = None
            if isinstance(employees, str):
                numbers = re.findall(r'\d+', employees.replace(',', '').replace(' ', ''))
                if numbers:
                    employees_num = int(numbers[0])
            elif isinstance(employees, (int, float)):
                employees_num = int(employees)
            
            if employees_num and employees_num >= 500:
                brand_owned_score += 4
                signals.append(f"Large company (employees >= 500: {employees_num})")
        except (ValueError, TypeError):
            pass
    
    if is_public and not pd.isna(is_public):
        is_public_str = str(is_public).lower().strip()
        if is_public_str in ['true', 'yes', '1', 'public']:
            brand_owned_score += 4
            signals.append("Public company")
    
    # IMPROVED BRAND TOKEN + DOMAIN MATCH (mono-brand)
    # Compute normalized domain and business name
    domain_full = domain.lower().strip() if domain else ""
    business_name_override = normalize_text(row.get('name', ''))
    
    if domain_full and business_name_override:
        # Normalize business name: lowercase, remove punctuation
        name_norm = re.sub(r'[^\w\s]', '', business_name_override.lower()).strip()
        
        # Split name into tokens
        name_tokens = name_norm.split()
        
        # Remove stopwords/venue words
        stopwords_venue = [
            "the", "at", "in", "of", "and", "outlet", "village", "mall", "store",
            "boutique", "flagship", "shop", "branch", "location", "plaza", "center",
            "centre", "galleria", "market", "souk", "airport", "terminal", "duty",
            "free", "hotel", "resort"
        ]
        
        # Filter out stopwords and get candidate brand tokens (length >= 5)
        candidate_brand_tokens = [
            token for token in name_tokens 
            if token not in stopwords_venue and len(token) >= 5
        ]
        
        # Get first candidate brand token if exists
        brand_token = candidate_brand_tokens[0] if candidate_brand_tokens else ""
        
        # Create compact version (spaces removed, though single token won't have spaces)
        brand_token_compact = brand_token.replace(' ', '') if brand_token else ""
        
        # Check for explicit multi-brand/distribution language
        multi_brand_distribution_language = [
            "brands we carry", "featured brands", "brands represented",
            "brand portfolio", "shop by brand", "designers we carry",
            "exclusive distributor", "authorized distributor", "retail partners",
            "supply to retailers"
        ]
        has_multi_brand_language = any(phrase in all_text for phrase in multi_brand_distribution_language)
        
        # If brand_token not empty AND domain contains brand_token AND no multi-brand language
        if brand_token and brand_token_compact:
            if brand_token_compact in domain_full and not has_multi_brand_language:
                brand_owned_score += 12
                signals.append("Domain contains brand token (mono-brand)")
    
    # D) HARD NEGATIVES (Apply to ALL scores)
    
    # -10 if any text includes manufacturing keywords
    manufacturing_keywords = [
        'leather factory', 'leather manufacturer',
        'oem leather', 'private label leather',
        'contract manufacturing', 'tannery',
        'leather processing', 'bulk leather supplier'
    ]
    for kw in manufacturing_keywords:
        if kw in all_text:
            retail_score -= 10
            distributor_score -= 10
            brand_owned_score -= 10
            has_hard_negative = True
            signals.append(f"Manufacturing keyword: {kw}")
            break
    
    # -8 if business is clearly service-only
    service_keywords = ['restaurant', 'cafe', 'salon', 'spa', 'clinic',
                       'photography', 'real estate', 'school']
    for kw in service_keywords:
        if kw in category_subtype_type:
            if not any(retail_kw in category_subtype_type for retail_kw in ['store', 'shop', 'retail', 'boutique']):
                retail_score -= 8
                distributor_score -= 8
                brand_owned_score -= 8
                has_hard_negative = True
                signals.append(f"Service-only business: {kw}")
                break
    
    # -6 if any text includes media/directory keywords
    media_keywords = ['blog', 'magazine', 'directory', 'listing', 'top 10', 'best of']
    for kw in media_keywords:
        if kw in all_text:
            retail_score -= 6
            distributor_score -= 6
            brand_owned_score -= 6
            has_hard_negative = True
            signals.append(f"Media/directory keyword: {kw}")
            break
    
    # -3 if website_title AND website_description are both empty AND category/subtypes are generic
    generic_categories = ['store', 'shop', 'business', 'company']
    is_generic = any(gen in category_subtype_type.lower() for gen in generic_categories) and len(category_subtype_type.strip()) < 20
    
    if not website_title and not website_description and is_generic:
        retail_score -= 3
        distributor_score -= 3
        brand_owned_score -= 3
        signals.append("Empty website + generic category")
    
    # Ensure scores don't go below 0
    retail_score = max(0, retail_score)
    distributor_score = max(0, distributor_score)
    brand_owned_score = max(0, brand_owned_score)
    
    return retail_score, distributor_score, brand_owned_score, signals, has_hard_negative

def determine_industry(row: pd.Series) -> Dict:
    """
    Determine the industry for this business using ONLY the row fields.
    Returns: {"industry_guess": "...", "industry_confidence": 0-100, "signals_found": [...]}
    """
    # Get all relevant fields
    category = normalize_text(row.get('category', ''))
    subtypes = normalize_text(row.get('subtypes', ''))
    website_title = normalize_text(row.get('website_title', ''))
    website_description = normalize_text(row.get('website_description', ''))
    description = normalize_text(row.get('description', ''))
    about = normalize_text(row.get('about', ''))
    company_insights_industry = get_field_value(row, 'company_insights.industry')
    
    # Combine all text for analysis
    all_text = ' '.join([
        category, subtypes, website_title, website_description,
        description, about, company_insights_industry
    ])
    
    # Score each industry
    leather_score = 0
    baby_kids_score = 0
    fashion_multibrand_score = 0
    signals = []
    
    # LEATHER_GOODS signals
    leather_keywords = [
        'leather', 'handbag', 'handbags', 'bag', 'bags', 'wallet', 'wallets',
        'briefcase', 'luggage', 'suitcase', 'belt', 'belts', 'shoes', 'boots',
        'footwear', 'saddle', 'upholstery', 'leathercraft', 'tannery'
    ]
    for kw in leather_keywords:
        if kw in all_text:
            leather_score += 2
            if kw not in [s.lower() for s in signals]:
                signals.append(f"Leather keyword: {kw}")
            break  # Count once per keyword category
    
    # BABY_KIDS signals
    baby_kids_keywords = [
        'baby', 'babies', 'infant', 'infants', 'toddler', 'toddlers', 'kids',
        'children', "children's", 'child', 'kids clothing', 'baby clothes',
        'nursery', 'stroller', 'strollers', 'diaper', 'diapers', 'pacifier',
        'toys', 'toy', 'playground', 'baby gear', 'baby products'
    ]
    for kw in baby_kids_keywords:
        if kw in all_text:
            baby_kids_score += 2
            if kw not in [s.lower() for s in signals]:
                signals.append(f"Baby/kids keyword: {kw}")
            break
    
    # FASHION_MULTIBRAND signals
    fashion_keywords = [
        'fashion', 'apparel', 'clothing', 'clothes', 'wear', 'boutique',
        'designer', 'designers', 'brands', 'collections', 'multi-brand',
        'multi brand', 'fashion store', 'clothing store', 'apparel store'
    ]
    for kw in fashion_keywords:
        if kw in all_text:
            fashion_multibrand_score += 2
            if kw not in [s.lower() for s in signals]:
                signals.append(f"Fashion keyword: {kw}")
            break
    
    # Check for multi-brand indicators (boosts fashion_multibrand)
    multi_brand_indicators = [
        'brands we carry', 'featured brands', 'shop by brand',
        'designers', 'stockists', 'our brands'
    ]
    for indicator in multi_brand_indicators:
        if indicator in all_text:
            fashion_multibrand_score += 3
            signals.append(f"Multi-brand indicator: {indicator}")
            break
    
    # Check company_insights.industry explicitly
    if company_insights_industry:
        ci_lower = company_insights_industry.lower()
        if 'leather' in ci_lower:
            leather_score += 5
            signals.append(f"Company insights industry: {company_insights_industry}")
        elif any(kw in ci_lower for kw in ['baby', 'infant', 'toddler', 'kids', 'children']):
            baby_kids_score += 5
            signals.append(f"Company insights industry: {company_insights_industry}")
        elif any(kw in ci_lower for kw in ['fashion', 'apparel', 'clothing', 'retail']):
            fashion_multibrand_score += 5
            signals.append(f"Company insights industry: {company_insights_industry}")
    
    # Determine industry guess and confidence
    scores = {
        'leather_goods': leather_score,
        'baby_kids': baby_kids_score,
        'fashion_multibrand': fashion_multibrand_score
    }
    
    max_score = max(scores.values())
    max_industry = max(scores, key=scores.get)
    
    # Check if it's a retail business but doesn't fit the specific categories (OTHER)
    retail_indicators = ['store', 'shop', 'retail', 'boutique', 'retailer']
    has_retail_signal = any(ind in all_text for ind in retail_indicators)
    
    # If no clear signals, check if it's retail (other) or truly unclear
    if max_score == 0:
        if has_retail_signal and len(all_text.strip()) > 10:
            return {
                "industry_guess": "other",
                "industry_confidence": 30,
                "signals_found": ["Retail business (no specific industry match)"]
            }
        else:
            return {
                "industry_guess": "unclear",
                "industry_confidence": 20,
                "signals_found": ["No clear industry signals found"]
            }
    
    # Calculate confidence based on score and margin
    # If one industry clearly dominates, higher confidence
    sorted_scores = sorted(scores.values(), reverse=True)
    margin = sorted_scores[0] - sorted_scores[1] if len(sorted_scores) > 1 else sorted_scores[0]
    
    # Base confidence on max_score and margin
    if max_score >= 5:
        confidence = min(70 + margin * 3, 100)
    elif max_score >= 3:
        confidence = min(50 + margin * 5, 85)
    else:
        confidence = min(30 + margin * 5, 60)
    
    # If scores are too close and low, check if it should be "other"
    if margin < 2 and max_score < 3:
        if has_retail_signal:
            return {
                "industry_guess": "other",
                "industry_confidence": 35,
                "signals_found": signals[:5] if signals else ["Retail business (weak industry signals)"]
            }
        else:
            return {
                "industry_guess": "unclear",
                "industry_confidence": 40,
                "signals_found": signals[:5] if signals else ["Conflicting industry signals"]
            }
    
    # Limit signals to max 5
    signals_display = signals[:5] if signals else ["No clear signals found"]
    
    return {
        "industry_guess": max_industry,
        "industry_confidence": int(confidence),
        "signals_found": signals_display
    }

def calculate_score(row: pd.Series) -> Tuple[int, List[str]]:
    """Calculate score using the rubric. Start at 0."""
    score = 0
    signals = []
    
    # Get all text fields
    category = normalize_text(row.get('category', ''))
    subtypes = normalize_text(row.get('subtypes', ''))
    type_val = normalize_text(row.get('type', ''))
    website_title = normalize_text(row.get('website_title', ''))
    website_description = normalize_text(row.get('website_description', ''))
    description = normalize_text(row.get('description', ''))
    about = normalize_text(row.get('about', ''))
    company_insights_desc = get_field_value(row, 'company_insights.description')
    company_insights_industry = get_field_value(row, 'company_insights.industry')
    
    # Combine all text for keyword searches
    text_parts = [
        category, subtypes, type_val, website_title, website_description,
        description, about, company_insights_desc, company_insights_industry
    ]
    # Ensure all parts are strings
    text_parts = [str(p) if p else '' for p in text_parts]
    all_text = ' '.join(text_parts)
    
    category_subtype_type = ' '.join([category, subtypes, type_val])
    website_text = ' '.join([website_title, website_description])
    
    # BUYER signals
    
    # +4 if category/subtypes/type contain retail keywords
    retail_keywords = [
        'boutique', 'clothing store', 'children\'s clothing', 'baby store', 
        'kids', 'apparel', 'department store', 'concept store', 'select shop'
    ]
    found_retail = []
    for kw in retail_keywords:
        if kw in category_subtype_type:
            found_retail.append(kw)
            score += 4
            break  # Only count once
    
    if found_retail:
        signals.append(f"Retail category/subtype: {found_retail[0]}")
    
    # +4 if website_title/website_description contain retail keywords
    website_retail_keywords = ['boutique', 'shop', 'store', 'curated', 'designer', 'brands', 'collections']
    found_website_retail = []
    for kw in website_retail_keywords:
        if kw in website_text:
            found_website_retail.append(kw)
            score += 4
            break  # Only count once
    
    if found_website_retail:
        signals.append(f"Website retail keywords: {found_website_retail[0]}")
    
    # +6 if contains multi-brand indicators (only count once)
    multi_brand_found = False
    
    # First check "our brands" - only count if it lists multiple distinct brands
    if 'our brands' in all_text:
        # Find position of "our brands" in text
        our_brands_pos = all_text.find('our brands')
        if our_brands_pos != -1:
            # Get text after "our brands" (next 200 chars)
            text_after = all_text[our_brands_pos + len('our brands'):our_brands_pos + len('our brands') + 200]
            # Check for indicators of multiple brands: commas, "and", multiple capitalized words
            has_comma = ',' in text_after
            has_and = ' and ' in text_after.lower()
            # Count capitalized words (potential brand names) - at least 2 words starting with capital letter
            capitalized_words = re.findall(r'\b[A-Z][a-z]+\b', text_after)
            has_multiple_caps = len(capitalized_words) >= 2
            
            if has_comma or has_and or has_multiple_caps:
                score += 6
                signals.append("Multi-brand indicator: our brands (multiple brands listed)")
                multi_brand_found = True
    
    # If "our brands" didn't qualify, check other multi-brand phrases
    if not multi_brand_found:
        multi_brand_phrases = [
            'brands we carry', 'featured brands', 
            'shop by brand', 'designers', 'stockists'
        ]
        for phrase in multi_brand_phrases:
            if phrase in all_text:
                score += 6
                signals.append(f"Multi-brand indicator: {phrase}")
                break
    
    # +2 if reviews >= 30
    reviews = row.get('reviews', 0)
    if not pd.isna(reviews):
        try:
            reviews_num = float(reviews)
            if reviews_num >= 30:
                score += 2
                signals.append(f"Reviews >= 30 ({int(reviews_num)})")
        except (ValueError, TypeError):
            pass
    
    # +1 if rating >= 4.2
    rating = row.get('rating', 0)
    if not pd.isna(rating):
        try:
            rating_num = float(rating)
            if rating_num >= 4.2:
                score += 1
                signals.append(f"Rating >= 4.2 ({rating_num:.1f})")
        except (ValueError, TypeError):
            pass
    
    # +1 if instagram OR facebook is present
    instagram = row.get('company_instagram', '') or row.get('instagram', '')
    facebook = row.get('company_facebook', '') or row.get('facebook', '')
    if (not pd.isna(instagram) and instagram) or (not pd.isna(facebook) and facebook):
        score += 1
        signals.append("Social media presence (Instagram/Facebook)")
    
    # NOT_BUYER signals
    
    # -8 if contains manufacturer/factory/etc keywords
    not_buyer_keywords_strong = [
        'manufacturer', 'factory', 'wholesale supplier', 'distributor', 
        'importer', 'exporter', 'logistics', 'agency', 'consulting'
    ]
    found_not_buyer_strong = []
    for kw in not_buyer_keywords_strong:
        if kw in all_text:
            found_not_buyer_strong.append(kw)
            score -= 8
            break  # Only count once
    
    if found_not_buyer_strong:
        signals.append(f"NOT_BUYER keyword: {found_not_buyer_strong[0]}")
    
    # -6 if contains blog/magazine/directory keywords
    media_keywords = ['blog', 'magazine', 'directory', 'listing', 'top 10', 'best of']
    found_media = []
    for kw in media_keywords:
        if kw in all_text:
            found_media.append(kw)
            score -= 6
            break  # Only count once
    
    if found_media:
        signals.append(f"Media/directory keyword: {found_media[0]}")
    
    # -6 if service-based business type
    service_keywords = ['salon', 'spa', 'clinic', 'restaurant', 'cafe', 'photography', 'real estate']
    found_service = []
    for kw in service_keywords:
        if kw in category_subtype_type:
            # Check if category clearly indicates retail (override)
            if not any(retail_kw in category_subtype_type for retail_kw in ['store', 'shop', 'retail', 'boutique']):
                found_service.append(kw)
                score -= 6
                break
    
    if found_service:
        signals.append(f"Service-based business: {found_service[0]}")
    
    # -5 if strongly single-brand DTC language
    dtc_indicators = ['official site', 'our story', 'handmade in']
    store_brand_indicators = ['store', 'brands', 'boutique', 'shop', 'retail']
    
    has_dtc = any(ind in website_text for ind in dtc_indicators)
    has_store_brands = any(ind in website_text for ind in store_brand_indicators)
    
    if has_dtc and not has_store_brands:
        score -= 5
        signals.append("Single-brand DTC language (no store/brands signals)")
    
    # -3 if website_title AND website_description are empty AND category/subtypes are generic
    generic_categories = ['store', 'shop', 'business', 'company']
    is_generic = any(gen in category_subtype_type.lower() for gen in generic_categories) and len(category_subtype_type.strip()) < 20
    
    if not website_title and not website_description and is_generic:
        score -= 3
        signals.append("Empty website + generic category")
    
    return score, signals

def normalize_geo(row: pd.Series) -> Dict:
    """Normalize geography data from row."""
    # Get values, handling NaN/None
    city_val = row.get("city")
    country_val = row.get("country")
    country_code_val = row.get("country_code")
    
    # Convert to string, handling NaN/None
    city = str(city_val).strip() if not pd.isna(city_val) and city_val is not None else ""
    country = str(country_val).strip() if not pd.isna(country_val) and country_val is not None else ""
    country_code = str(country_code_val).strip() if not pd.isna(country_code_val) and country_code_val is not None else ""
    
    # Guard against country leaking into city
    if city in {country, country_code}:
        city = ""
    
    # Guard against obvious non-city values
    if city.lower() in {"", "n/a", "unknown"}:
        city = ""
    
    return {
        "city": city,
        "country": country,
        "country_code": country_code
    }

def classify_row(row: pd.Series) -> Dict:
    """Classify a single row using the leather goods vertical scoring rubric."""
    retail_score, distributor_score, brand_owned_score, signals, has_hard_negative = calculate_leather_scores(row)
    
    # DECISION LOGIC (ORDER MATTERS)
    
    # 1) Check brand-owned first
    if brand_owned_score >= 10 and retail_score < 10 and distributor_score < 10:
        lead_type = "BRAND_OWNED_RETAIL"
        buyer_fit = "Low"
        # Confidence based on brand_owned_score
        if brand_owned_score >= 16:
            confidence = 95
        elif brand_owned_score >= 12:
            confidence = 85
        else:
            confidence = 75
    
    # 2) Check distributor/wholesaler
    elif distributor_score >= 10:
        lead_type = "DISTRIBUTOR_WHOLESALER"
        # Buyer fit based on distributor_score
        if distributor_score >= 14:
            buyer_fit = "High"
            confidence = 90
        elif distributor_score >= 12:
            buyer_fit = "Medium"
            confidence = 80
        else:
            buyer_fit = "Medium"
            confidence = 70
    
    # 3) Check retail buyer
    elif retail_score >= 6:
        lead_type = "RETAIL_BUYER"
        # Buyer fit based on retail_score
        if retail_score >= 10:
            buyer_fit = "High"
            confidence = 90
        elif retail_score >= 8:
            buyer_fit = "Medium"
            confidence = 75
        else:
            buyer_fit = "Medium"
            confidence = 65
    
    # 4) Check hard negatives
    elif has_hard_negative and retail_score < 6 and distributor_score < 10:
        lead_type = "NOT_RELEVANT"
        buyer_fit = "Low"
        confidence = 80
    
    # 5) Default to unclear
    else:
        lead_type = "UNCLEAR"
        # Buyer fit based on signals
        if retail_score > 0 or distributor_score > 0:
            buyer_fit = "Medium"
            confidence = 50
        else:
            buyer_fit = "Low"
            confidence = 40
    
    # Generate one-line reason
    if signals:
        reason = ', '.join(signals[:3])  # Max 3 signals for reason
    else:
        reason = "No clear signals found"
    
    # Extract domain
    domain = extract_domain(row.get('site', ''))
    if not domain:
        domain = str(row.get('site', '')) if not pd.isna(row.get('site', '')) else ''
    
    # Normalize geography data
    geo = normalize_geo(row)
    
    # Limit signals to max 5
    signals_display = signals[:5] if signals else ["No clear signals found"]
    
    return {
        "place_id": str(row.get('place_id', '')) if not pd.isna(row.get('place_id', '')) else '',
        "google_id": str(row.get('google_id', '')) if not pd.isna(row.get('google_id', '')) else '',
        "name": str(row.get('name', '')) if not pd.isna(row.get('name', '')) else '',
        "domain": domain,
        "city": geo["city"],
        "country": geo["country"],
        "country_code": geo["country_code"],
        "retail_score": int(retail_score),
        "distributor_score": int(distributor_score),
        "brand_owned_score": int(brand_owned_score),
        "lead_type": lead_type,
        "buyer_fit": buyer_fit,
        "confidence": int(confidence),
        "signals_found": signals_display,
        "one_line_reason": reason
    }

def process_file(file_path: str, output_file: str = None):
    """Process the XLSX file and classify rows."""
    df = pd.read_excel(file_path)
    
    seen = set()
    results = []
    
    for idx, row in df.iterrows():
        # Get unique identifier
        key = row.get('place_id', '') if not pd.isna(row.get('place_id', '')) else row.get('google_id', '')
        
        if pd.isna(key) or not key:
            continue  # Skip rows with no Google identity
        
        key_str = str(key)
        if key_str in seen:
            continue  # Duplicate → skip classification
        
        seen.add(key_str)
        
        # Classify
        result = classify_row(row)
        results.append(result)
    
    # Output JSON for each row
    import sys
    import io
    import os
    
    # Determine output file path
    if output_file is None:
        base_name = os.path.splitext(file_path)[0]
        output_file = base_name + '_classified.jsonl'
    
    # Write to file
    with open(output_file, 'w', encoding='utf-8') as f:
        for result in results:
            f.write(json.dumps(result, ensure_ascii=False) + '\n')
    
    # Also print to stdout
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    for result in results:
        print(json.dumps(result, ensure_ascii=False))
    
    print(f"\nResults saved to: {output_file}", file=sys.stderr)

if __name__ == "__main__":
    if len(sys.argv) > 1:
        file_path = sys.argv[1]
    else:
        print("Usage: python classify_buyers.py <input_file.xlsx>", file=sys.stderr)
        sys.exit(1)
    process_file(file_path)
