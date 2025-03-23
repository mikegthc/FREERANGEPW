"""
Content analysis tasks for website analysis.

This module implements content analysis functionality in the task system,
moving code from content_analyzer.py into the task framework.
"""

import asyncio
from bs4 import BeautifulSoup
from typing import Dict, List, Any, Optional
import json
import re
from loguru import logger
import extruct
from datetime import datetime, timezone, UTC
from urllib.parse import urljoin, urlparse
from redis.asyncio import Redis
from sqlalchemy import select

from src.app.core.utils.redis_helpers import update_task_status, safe_hmset, safe_hgetall, safe_hset, check_key_type
from src.app.core.worker.utils import (
    get_deterministic_job_id, 
    wait_for_job_with_timeout,
    get_task_status_safely,
    diagnose_redis_key,
    get_tracked_pages
)
from src.app.core.utils.task_helpers import (
    execute_task_with_progress,
    execute_arq_job_with_progress,
    update_brief_metadata
)
from src.app.core.utils.db_optimization import optimized_transaction_pattern
from src.app.core.worker.constants import WAIT_TIMEOUT, queue_name

from src.app.models.seo import Brief, TrackedPage, PageSnapshot
from src.app.models.serp import CompetitorPage, CompetitorSnapshot, BriefCompetitor
from src.app.core.worker.db import get_db_session

def get_base_url(url: str, html_content: str) -> str:
    """Extract base URL from the page URL or base tag."""
    soup = BeautifulSoup(html_content, 'html.parser')
    base_tag = soup.find('base', href=True)
    if base_tag and base_tag['href']:
        return urljoin(url, base_tag['href'])
    return url

class ContentAnalyzer:
    """Analyzes competitor page content for various features."""
    
    SCHEMA_TYPES_OF_INTEREST = {
        'FAQPage': ['mainEntity', 'mainEntityOfPage'],
        'Product': ['name', 'description', 'brand', 'offers', 'aggregateRating', 'review'],
        'Article': ['headline', 'author', 'datePublished', 'dateModified'],
        'NewsArticle': ['headline', 'author', 'datePublished', 'dateModified'],
        'HowTo': ['step', 'step[]', 'steps', 'supply', 'tool', 'totalTime'],
        'Review': ['itemReviewed', 'reviewRating', 'author'],
        'WebPage': ['breadcrumb', 'mainEntity', 'speakable'],
        'Organization': ['name', 'logo', 'address', 'contactPoint'],
        'BreadcrumbList': ['itemListElement'],
        'LocalBusiness': ['address', 'geo', 'openingHours', 'telephone'],
        'Service': ['serviceType', 'provider', 'areaServed', 'hasOfferCatalog']
    }
    
    def __init__(self, html_content: str, url: str):
        """Initialize the analyzer with HTML content and URL."""
        self.soup = BeautifulSoup(html_content, 'html.parser')
        self.url = url
        self.html_content = html_content
        self.base_url = get_base_url(url, html_content)
    
    def analyze_faqs(self) -> Dict:
        """
        Extract and analyze FAQ sections.
        
        Looks for:
        1. Schema.org FAQ markup
        2. Common FAQ HTML patterns
        3. Q&A style content
        
        Returns:
            Dict containing FAQ analysis results
        """
        # Helper function to safely get answer text from potentially complex acceptedAnswer
        def get_answer_text(accepted_answer):
            if isinstance(accepted_answer, dict):
                return accepted_answer.get('text', '')
            elif isinstance(accepted_answer, list) and accepted_answer:
                # Handle list of answers
                if isinstance(accepted_answer[0], dict):
                    return accepted_answer[0].get('text', '')
                else:
                    return str(accepted_answer[0])
            elif accepted_answer is not None:
                return str(accepted_answer)
            return ''
            
        faqs = []
        
        # Look for schema.org FAQ markup
        faq_schema = self.soup.find_all('script', type='application/ld+json')
        for script in faq_schema:
            try:
                data = json.loads(script.string)
                if isinstance(data, dict):
                    # Handle single FAQ page
                    if data.get('@type') == 'FAQPage':
                        for item in data.get('mainEntity', []):
                            if not isinstance(item, dict):
                                continue
                                
                            if item.get('@type') == 'Question':
                                accepted_answer = item.get('acceptedAnswer', {})
                                faqs.append({
                                    'question': item.get('name', ''),
                                    'answer': get_answer_text(accepted_answer),
                                    'source': 'schema'
                                })
                    # Handle array of FAQs
                    elif isinstance(data, list):
                        for item in data:
                            if not isinstance(item, dict):
                                continue
                                
                            if item.get('@type') == 'Question':
                                accepted_answer = item.get('acceptedAnswer', {})
                                faqs.append({
                                    'question': item.get('name', ''),
                                    'answer': get_answer_text(accepted_answer),
                                    'source': 'schema'
                                })
            except json.JSONDecodeError:
                continue
        
        # Look for common FAQ patterns in HTML
        faq_sections = self.soup.find_all(
            ['div', 'section'], 
            class_=lambda x: x and any(term in x.lower() for term in ['faq', 'q&a', 'questions'])
        )
        
        for section in faq_sections:
            # Look for question-answer pairs
            questions = section.find_all(['h2', 'h3', 'h4', 'dt', 'strong'], 
                                      string=lambda x: x and ('?' in x or x.lower().startswith(('what', 'how', 'why', 'when', 'where', 'who', 'which'))))
            
            for q in questions:
                # Find the closest answer after the question
                answer = q.find_next(['p', 'dd', 'div'])
                if answer and len(answer.get_text(strip=True)) > 20:  # Minimum answer length
                    faqs.append({
                        'question': q.get_text(strip=True),
                        'answer': answer.get_text(strip=True),
                        'source': 'html'
                    })
        
        return {
            'count': len(faqs),
            'faqs': faqs,
            'has_schema_markup': bool(faq_schema),
            'sources': {
                'schema': len([f for f in faqs if f['source'] == 'schema']),
                'html': len([f for f in faqs if f['source'] == 'html'])
            }
        }
    
    def analyze_visual_elements(self) -> Dict:
        """
        Analyze images, tables, and links.
        
        Analyzes:
        1. Images with metadata
        2. Tables with structure info
        3. Internal/external links
        4. Media elements
        
        Returns:
            Dict containing visual elements analysis
        """
        # Image analysis
        images = self.soup.find_all('img')
        image_data = [{
            'src': img.get('src', ''),
            'alt': img.get('alt', ''),
            'width': img.get('width', ''),
            'height': img.get('height', ''),
            'loading': img.get('loading', ''),
            'class': img.get('class', []),
            'is_lazy': bool(img.get('loading') == 'lazy' or 'lazy' in (img.get('class', []) or [])),
            'has_alt': bool(img.get('alt'))
        } for img in images if img.get('src')]
        
        # Table analysis
        tables = self.soup.find_all('table')
        table_data = []
        for table in tables:
            rows = table.find_all('tr')
            if rows:
                headers = []
                header_row = table.find('thead') or table.find('tr')
                if header_row:
                    headers = [th.get_text(strip=True) for th in header_row.find_all(['th', 'td'])]
                
                table_data.append({
                    'rows': len(rows),
                    'columns': len(rows[0].find_all(['td', 'th'])) if rows else 0,
                    'has_header': bool(headers),
                    'headers': headers,
                    'has_caption': bool(table.find('caption')),
                    'is_responsive': bool('table-responsive' in (table.get('class', []) or []))
                })
        
        # Link analysis
        links = self.soup.find_all('a', href=True)
        internal_links = []
        external_links = []
        base_domain = re.search(r'https?://[^/]+', self.url)
        base_domain = base_domain.group(0) if base_domain else self.url
        
        for link in links:
            href = link.get('href', '')
            if href.startswith(('http', 'https')):
                if base_domain in href:
                    internal_links.append({
                        'url': href,
                        'text': link.get_text(strip=True),
                        'title': link.get('title', ''),
                        'has_image': bool(link.find('img'))
                    })
                else:
                    external_links.append({
                        'url': href,
                        'text': link.get_text(strip=True),
                        'title': link.get('title', ''),
                        'has_image': bool(link.find('img')),
                        'is_nofollow': 'nofollow' in (link.get('rel', []) or [])
                    })
            elif href.startswith('/'):
                internal_links.append({
                    'url': f"{base_domain}{href}",
                    'text': link.get_text(strip=True),
                    'title': link.get('title', ''),
                    'has_image': bool(link.find('img'))
                })
        
        # Media elements
        media_elements = {
            'video': len(self.soup.find_all(['video', 'iframe[src*="youtube"], iframe[src*="vimeo"]'])),
            'audio': len(self.soup.find_all('audio')),
            'iframe': len(self.soup.find_all('iframe')),
            'svg': len(self.soup.find_all('svg'))
        }
        
        return {
            'images': {
                'count': len(image_data),
                'details': image_data,
                'with_alt': len([img for img in image_data if img['has_alt']]),
                'lazy_loaded': len([img for img in image_data if img['is_lazy']])
            },
            'tables': {
                'count': len(table_data),
                'details': table_data,
                'responsive': len([t for t in table_data if t['is_responsive']])
            },
            'links': {
                'internal_count': len(internal_links),
                'external_count': len(external_links),
                'internal_links': internal_links,
                'external_links': external_links,
                'nofollow_count': len([l for l in external_links if l['is_nofollow']])
            },
            'media': media_elements
        }
    
    def find_cta_positions(self) -> List[Dict]:
        """
        Identify and analyze CTA positions.
        
        Looks for:
        1. Buttons and links with CTA-like classes
        2. Form submit buttons
        3. Elements with CTA-like text
        
        Returns:
            List of CTAs with position and context info
        """
        cta_elements = []
        total_elements = len(self.soup.find_all())
        
        # Common CTA text patterns
        cta_text_patterns = [
            r'sign[- ]?up', r'subscribe', r'register', r'get started',
            r'try[- ]?now', r'buy[- ]?now', r'shop[- ]?now',
            r'learn[- ]?more', r'contact[- ]?us', r'request[- ]?demo',
            r'download[- ]?now', r'start[- ]?free'
        ]
        
        # Common CTA class/id patterns
        cta_class_patterns = [
            'cta', 'btn', 'button', 'action', 'submit',
            'signup', 'register', 'subscribe'
        ]
        
        def is_cta_text(text: str) -> bool:
            """Check if text matches CTA patterns."""
            if not text:
                return False
            text = text.lower()
            return any(re.search(pattern, text) for pattern in cta_text_patterns)
        
        def is_cta_class(classes: List[str]) -> bool:
            """Check if any class matches CTA patterns."""
            if not classes:
                return False
            classes = ' '.join(classes).lower()
            return any(pattern in classes for pattern in cta_class_patterns)
        
        # Find potential CTAs
        for elem in self.soup.find_all(['a', 'button', 'input']):
            # Skip hidden elements
            if elem.get('type') == 'hidden':
                continue
                
            # Get element position
            previous_elements = elem.find_all_previous()
            position = len(previous_elements)
            
            # Get text content
            text_content = ' '.join(filter(None, [
                elem.get_text(strip=True),
                elem.get('value', ''),
                elem.get('title', ''),
                elem.get('aria-label', '')
            ]))
            
            # Check if element is likely a CTA
            classes = elem.get('class', [])
            is_cta = (
                is_cta_text(text_content) or
                is_cta_class(classes) or
                elem.get('type') in ['submit', 'button'] or
                'btn' in (elem.get('class', []) or [])
            )
            
            if is_cta and text_content:
                # Get parent context
                parent = elem.find_parent(['div', 'section', 'form'])
                parent_classes = parent.get('class', []) if parent else []
                
                cta_elements.append({
                    'type': elem.name,
                    'position': position,
                    'relative_position': f"{(position / total_elements) * 100:.2f}%",
                    'text': text_content,
                    'classes': classes,
                    'parent_classes': parent_classes,
                    'is_button': elem.name == 'button' or 'btn' in classes,
                    'is_form_submit': elem.get('type') == 'submit',
                    'section': self._get_section_name(elem),
                    'attributes': {
                        'href': elem.get('href'),
                        'type': elem.get('type'),
                        'id': elem.get('id'),
                        'name': elem.get('name')
                    }
                })
        
        return sorted(cta_elements, key=lambda x: x['position'])
    
    def _get_section_name(self, elem) -> str:
        """Get the name/identifier of the section containing the element."""
        for parent in elem.parents:
            # Check for section identifiers
            if parent.get('id'):
                return f"#{parent['id']}"
            if parent.get('class'):
                return f".{' .'.join(parent['class'])}"
            if parent.name in ['section', 'article', 'main', 'header', 'footer']:
                return parent.name
        return "unknown"
    
    def analyze_structured_data(self) -> Dict[str, Any]:
        """
        Extract and analyze all structured data from the page.
        Includes JSON-LD, Microdata, RDFa, and Open Graph.
        
        Returns:
            Dict containing structured data analysis results
        """
        # Helper function to safely get values from potentially non-dictionary objects
        def safe_get(obj, key, default=None):
            """Safely get a value from an object, handling non-dictionaries."""
            if isinstance(obj, dict):
                return obj.get(key, default)
            elif hasattr(obj, key):
                return getattr(obj, key, default)
            else:
                return default
                
        try:
            # Extract all structured data using extruct
            data = {}
            try:
                # First try using the high-level extract function
                data = extruct.extract(
                    self.html_content,
                    base_url=self.base_url,
                    syntaxes=['json-ld', 'microdata', 'rdfa', 'opengraph'],
                    uniform=True
                )
            except json.JSONDecodeError as json_err:
                logger.warning(f"JSON decode error in extruct: {str(json_err)}. Trying fallback extraction.")
                # Fallback with simplified extraction for JSON-LD
                try:
                    from extruct.jsonld import JsonLdExtractor
                    json_ld_extractor = JsonLdExtractor()
                    json_ld_data = json_ld_extractor.extract(self.html_content)
                    
                    # If this worked, add it to our data structure
                    if json_ld_data:
                        data = {
                            'json-ld': json_ld_data,
                            'microdata': [],
                            'rdfa': [],
                            'opengraph': []
                        }
                except Exception:
                    # Manual extraction as a last resort
                    json_ld_data = []
                    json_ld_scripts = self.soup.find_all('script', type='application/ld+json')
                    
                    for script in json_ld_scripts:
                        try:
                            if script.string:
                                json_str = script.string.strip()
                                # Try to fix common JSON syntax errors
                                json_str = re.sub(r',\s*([\]}])', r'\1', json_str)
                                json_data = json.loads(json_str)
                                if isinstance(json_data, dict):
                                    json_ld_data.append(json_data)
                                elif isinstance(json_data, list):
                                    json_ld_data.extend(json_data)
                        except Exception:
                            continue
                    
                    # Add the manually extracted JSON-LD data
                    data = {
                        'json-ld': json_ld_data,
                        'microdata': [],
                        'rdfa': [],
                        'opengraph': []
                    }
            
            # Ensure data is a dictionary
            if not isinstance(data, dict):
                data = {}
            
            # Initialize results structure
            results = {
                'schemas_found': [],
                'by_type': {},
                'counts': {
                    'json_ld': len(safe_get(data, 'json-ld', [])),
                    'microdata': len(safe_get(data, 'microdata', [])),
                    'rdfa': len(safe_get(data, 'rdfa', [])),
                    'opengraph': len(safe_get(data, 'opengraph', [])),
                },
                'summary': {
                    'total_schemas': 0,
                    'schema_types': [],
                    'implementation_counts': {}
                }
            }
            
            # Process JSON-LD
            for item in safe_get(data, 'json-ld', []):
                if not item:
                    continue
                self._process_schema_item(item, 'json-ld', results)
            
            # Process Microdata
            for item in safe_get(data, 'microdata', []):
                if not item:
                    continue
                self._process_schema_item(item, 'microdata', results)
            
            # Process RDFa
            for item in safe_get(data, 'rdfa', []):
                if not item:
                    continue
                self._process_schema_item(item, 'rdfa', results)
            
            # Process Open Graph tags
            og_dict = {}
            og_meta_tags = self.soup.find_all('meta', property=lambda x: x and x.startswith('og:'))
            if og_meta_tags:
                for tag in og_meta_tags:
                    prop = tag.get('property', '')
                    content = tag.get('content', '')
                    if prop and content:
                        og_dict[prop] = content
            
            # Add to by_type for consistent access
            if og_dict:
                results['by_type']['opengraph'] = og_dict
                
                # Also add 'website' to schemas_found if we have OpenGraph data
                if 'og:type' in og_dict and og_dict['og:type'] == 'website' and 'website' not in results['schemas_found']:
                    results['schemas_found'].append('website')
            
            # Add summary statistics
            results['summary'] = {
                'total_schemas': len(results['schemas_found']),
                'schema_types': results['schemas_found'],
                'implementation_counts': {
                    schema_type: len(instances) if isinstance(instances, list) else 1
                    for schema_type, instances in results['by_type'].items()
                }
            }
            
            return results
            
        except Exception as e:
            logger.error(f"Error extracting structured data: {str(e)}")
            return {
                'error': str(e),
                'schemas_found': [],
                'by_type': {},
                'counts': {
                    'json_ld': 0,
                    'microdata': 0,
                    'rdfa': 0,
                    'opengraph': 0
                },
                'summary': {
                    'total_schemas': 0,
                    'schema_types': [],
                    'implementation_counts': {}
                }
            }

    def _process_schema_item(self, item, source_type, results):
        """Helper method to process a schema item and add it to results."""
        if not isinstance(item, dict):
            # Try to get schema type from non-dictionary item if possible
            schema_type = None
            if hasattr(item, '@type'):
                schema_type = getattr(item, '@type')
            elif hasattr(item, 'type'):
                schema_type = getattr(item, 'type')
            
            if not schema_type:
                return
        else:
            # Get schema type based on source type
            if source_type == 'json-ld':
                schema_type = item.get('@type')
            else:
                schema_type = item.get('type')
            
            if not schema_type:
                return
        
        # Handle both string and list schema types
        if isinstance(schema_type, list):
            schema_types = schema_type
        else:
            schema_types = [schema_type]
        
        for st in schema_types:
            if st not in results['schemas_found']:
                results['schemas_found'].append(st)
            
            if st in self.SCHEMA_TYPES_OF_INTEREST:
                if st not in results['by_type']:
                    results['by_type'][st] = []
                
                # Extract properties of interest
                properties = {}
                for prop in self.SCHEMA_TYPES_OF_INTEREST[st]:
                    if isinstance(item, dict) and prop in item:
                        properties[prop] = item[prop]
                    elif hasattr(item, prop):
                        properties[prop] = getattr(item, prop)
                
                results['by_type'][st].append({
                    'source': source_type,
                    'properties': properties
                })

def clean_for_serialization(obj, max_depth=5, current_depth=0):
    """
    Clean an object to make it serializable, handling BeautifulSoup and other complex types.
    
    Args:
        obj: Object to clean
        max_depth: Maximum depth to process (to prevent recursion errors)
        current_depth: Current depth in the recursion
        
    Returns:
        Serializable version of the object
    """
    # Check for recursion depth limit
    if current_depth > max_depth:
        return str(obj)[:100] + "..." if len(str(obj)) > 100 else str(obj)
        
    if obj is None:
        return None
    
    # Handle dictionaries
    if isinstance(obj, dict):
        return {k: clean_for_serialization(v, max_depth, current_depth + 1) for k, v in obj.items()}
    
    # Handle lists and tuples
    if isinstance(obj, (list, tuple)):
        return [clean_for_serialization(item, max_depth, current_depth + 1) for item in obj]
    
    # Handle BeautifulSoup objects - just convert to string representation
    if hasattr(obj, 'find_all') and callable(obj.find_all) and hasattr(obj, 'select') and callable(obj.select):
        return str(obj)[:100] + "..." if len(str(obj)) > 100 else str(obj)
    
    # Handle other complex types that might cause serialization issues
    if not isinstance(obj, (str, int, float, bool, type(None))):
        return str(obj)
    
    return obj

# Main graph orchestration entry point
async def process_content_analysis_for_graph(*args, **kwargs) -> Dict[str, Any]:
    """
    Process content analysis as part of the graph-based brief processing.
    
    Args:
        *args: Variable positional arguments
        **kwargs: Variable keyword arguments
        
    Returns:
        Dict[str, Any]: Results of content analysis processing
    """
    try:
        # Log all arguments for debugging
        logger.info(f"Content analysis called with: args={args}, kwargs keys={list(kwargs.keys())}")
        
        # Get brief_id and context
        brief_id = None
        ctx = None
        
        # Extract context and brief_id from args depending on order
        if len(args) >= 2:
            # ARQ passes (context, brief_id) or (brief_id, context)
            # Check which one is the dict and which is the int
            if isinstance(args[0], dict) and isinstance(args[1], int):
                ctx = args[0]
                brief_id = args[1]
                logger.info(f"Found ctx as args[0] (dict) and brief_id as args[1] (int): {brief_id}")
            elif isinstance(args[0], int) and isinstance(args[1], dict):
                brief_id = args[0]
                ctx = args[1]
                logger.info(f"Found brief_id as args[0] (int) and ctx as args[1] (dict): {brief_id}")
            else:
                # If types don't match expectations, try to determine based on content
                if hasattr(args[0], 'get') and 'redis' in args[0]:
                    ctx = args[0]
                    brief_id = args[1] if isinstance(args[1], int) else None
                    logger.info(f"Inferred ctx from args[0] and brief_id from args[1]: {brief_id}")
                else:
                    brief_id = args[0] if isinstance(args[0], int) else None
                    ctx = args[1] if isinstance(args[1], dict) and hasattr(args[1], 'get') else None
                    logger.info(f"Inferred brief_id from args[0] and ctx from args[1]: {brief_id}")
        elif len(args) == 1:
            # Single arg could be either brief_id or context
            if isinstance(args[0], int):
                brief_id = args[0]
                logger.info(f"Found brief_id as args[0]: {brief_id}")
            elif isinstance(args[0], dict):
                ctx = args[0]
                logger.info("Found ctx as args[0]")
        
        # Check kwargs for brief_id or ctx
        if brief_id is None and 'brief_id' in kwargs:
            brief_id = kwargs['brief_id']
            logger.info(f"Found brief_id in kwargs: {brief_id}")
        
        if ctx is None and '_ctx' in kwargs:
            ctx = kwargs['_ctx']
            logger.info("Found ctx in kwargs['_ctx']")
        
        # Attempt to extract brief_id from context if still not found
        if brief_id is None and isinstance(ctx, dict) and 'brief_id' in ctx:
            brief_id = ctx['brief_id']
            logger.info(f"Extracted brief_id from ctx: {brief_id}")
            
        # Final fallback - check if there's a job_id that indicates the brief_id
        if brief_id is None and isinstance(ctx, dict) and 'job_id' in ctx:
            job_id = ctx['job_id']
            if isinstance(job_id, str) and 'content_analysis_' in job_id:
                # Extract brief_id from job_id (format: content_analysis_BRIEF_ID_TIMESTAMP)
                parts = job_id.split('_')
                if len(parts) >= 3 and parts[2].isdigit():
                    brief_id = int(parts[2])
                    logger.info(f"Extracted brief_id from job_id: {brief_id}")
        
        # Final validation
        if brief_id is None or not isinstance(brief_id, int):
            raise ValueError(f"Could not determine valid brief_id from args={args} and kwargs={kwargs}")
            
        # Get Redis from context or kwargs
        redis = None
        if isinstance(ctx, dict) and 'redis' in ctx:
            redis = ctx['redis']
            logger.info("Using Redis from context")
        elif 'redis' in kwargs:
            redis = kwargs['redis']
            logger.info("Using Redis from kwargs")
        else:
            # Get Redis client if not provided
            from src.app.core.redis_pool import get_redis_client_from_config
            redis = await get_redis_client_from_config()
            logger.info("Created new Redis client")
            
        # Use the task execution pattern with proper progress tracking
        return await execute_task_with_progress(
            redis=redis,
            brief_id=brief_id,
            task_name="content_analysis",
            task_func=analyze_content_for_brief,
            task_args={"redis": redis},  # Pass redis as a keyword argument
            timeout=1200  # 20 minutes
        )
    except Exception as e:
        logger.error(f"Error in process_content_analysis_for_graph: {str(e)}", exc_info=True)
        return {
            "status": "error",
            "message": str(e)
        }

async def analyze_content_for_brief(brief_id: int, redis: Optional[Redis] = None) -> Dict[str, Any]:
    """
    Analyze content for both tracked pages and competitor pages.
    
    Args:
        brief_id: ID of the brief to analyze
        redis: Optional Redis client for status updates
        
    Returns:
        Dict[str, Any]: Results of content analysis
    """
    logger.info(f"Analyzing content for brief {brief_id}")
    
    # If redis client wasn't provided, get one
    if redis is None:
        logger.info("Redis client not provided, creating a new one")
        from src.app.core.redis_pool import get_redis_client_from_config
        try:
            redis = await get_redis_client_from_config()
        except Exception as e:
            logger.error(f"Failed to create Redis client: {str(e)}")
            # Continue without Redis - status updates will fail but content analysis can proceed
    
    try:
        # Get tracked pages
        tracked_pages = await get_tracked_pages(brief_id)
        
        # Get competitor pages
        async with optimized_transaction_pattern() as session:
            # Using a short transaction for query only
            async with session.begin():
                # Get all competitor pages for the brief
                stmt = (
                    select(CompetitorPage)
                    .join(BriefCompetitor, BriefCompetitor.competitor_page_id == CompetitorPage.id)
                    .where(
                        BriefCompetitor.brief_id == brief_id,
                        CompetitorPage.is_deleted == False
                    )
                )
                result = await session.execute(stmt)
                competitor_pages = result.scalars().all()
            
        logger.info(f"Found {len(tracked_pages)} tracked pages and {len(competitor_pages)} competitor pages for brief {brief_id}")
        
        # Calculate total pages for progress tracking
        total_pages = len(tracked_pages) + len(competitor_pages)
        processed_pages = 0
        
        # Update status for progress tracking
        status_key = f"task:brief_{brief_id}:content_analysis"
        await update_task_status(
            redis=redis,  # Pass the redis client directly
            task_key=status_key,
            status="running",
            progress=0,
            task_name="content_analysis",
            metadata={
                "total_pages": total_pages,
                "processed_pages": 0,
                "started_at": datetime.now(UTC).isoformat()
            }
        )
            
        # Process all tracked pages
        tracked_results = {}
        for i, page in enumerate(tracked_pages):
            try:
                # Get latest snapshot
                async with optimized_transaction_pattern() as session:
                    async with session.begin():
                        stmt = (
                            select(PageSnapshot)
                            .where(
                                PageSnapshot.tracked_page_id == page.id,
                                PageSnapshot.is_deleted == False
                            )
                            .order_by(PageSnapshot.created_at.desc())
                            .limit(1)
                        )
                        result = await session.execute(stmt)
                        snapshot = result.scalar_one_or_none()
                        
                        if not snapshot or not snapshot.raw_html:
                            logger.warning(f"No valid snapshot found for tracked page {page.id}")
                            continue
                    
                    # Analyze content (without holding transaction)
                    analysis_results = await analyze_page_content(
                        snapshot.raw_html, 
                        page.main_url, 
                        snapshot.id,
                        "tracked_page"
                    )
                    
                    # Update snapshot in a new transaction
                    async with session.begin():
                        # Get snapshot again in case it was modified
                        updated_snapshot = await session.get(PageSnapshot, snapshot.id)
                        if updated_snapshot:
                            updated_snapshot.content_analysis = analysis_results
                            updated_snapshot.analyzed_at = datetime.now(UTC)
                    
                    # Add to results
                    tracked_results[page.id] = {
                        "url": page.main_url,
                        "snapshot_id": snapshot.id,
                        "title": analysis_results.get("seo_metrics", {}).get("meta_tags", {}).get("title", ""),
                        "analysis_summary": {
                            "word_count": analysis_results.get("seo_metrics", {}).get("word_count", 0),
                            "schemas_found": analysis_results.get("structured_data", {}).get("schemas_found", []),
                            "faqs_count": analysis_results.get("content_elements", {}).get("faqs", {}).get("count", 0),
                            "image_count": analysis_results.get("content_elements", {}).get("images", {}).get("count", 0)
                        }
                    }
                    
                    # Update progress
                    processed_pages += 1
                    progress = int((processed_pages / total_pages) * 100) if total_pages > 0 else 0
                    
                    # Update task status with progress
                    await update_task_status(
                        redis=redis,  # Pass the redis client directly
                        task_key=status_key,
                        status="running",
                        progress=progress,
                        task_name="content_analysis",
                        metadata={
                            "total_pages": total_pages,
                            "processed_pages": processed_pages,
                            "current_page": f"tracked_page:{page.id}",
                            "page_url": page.main_url
                        }
                    )
                    
                    logger.info(f"Successfully analyzed tracked page {page.id}: {page.main_url} ({processed_pages}/{total_pages})")
            except Exception as e:
                logger.error(f"Error analyzing tracked page {page.id}: {str(e)}")
                
        # Process competitor pages in batches for better performance
        competitor_results = {}
        
        # Define the processing function for a single competitor page
        async def process_competitor_page(page):
            try:
                # Get latest snapshot
                async with optimized_transaction_pattern() as session:
                    async with session.begin():
                        stmt = (
                            select(CompetitorSnapshot)
                            .where(
                                CompetitorSnapshot.competitor_page_id == page.id,
                                CompetitorSnapshot.is_deleted == False
                            )
                            .order_by(CompetitorSnapshot.created_at.desc())
                            .limit(1)
                        )
                        result = await session.execute(stmt)
                        snapshot = result.scalar_one_or_none()
                        
                        if not snapshot or not snapshot.raw_html:
                            logger.warning(f"No valid snapshot found for competitor page {page.id}")
                            return None
                    
                    # Analyze content (without holding transaction)
                    analysis_results = await analyze_page_content(
                        snapshot.raw_html, 
                        page.url, 
                        snapshot.id,
                        "competitor_page"
                    )
                    
                    # Update snapshot in a new transaction
                    async with session.begin():
                        # Get snapshot again in case it was modified
                        updated_snapshot = await session.get(CompetitorSnapshot, snapshot.id)
                        if updated_snapshot:
                            updated_snapshot.content_analysis = analysis_results
                            updated_snapshot.analyzed_at = datetime.now(UTC)
                    
                    return {
                        "page_id": page.id,
                        "url": page.url,
                        "snapshot_id": snapshot.id,
                        "domain": urlparse(page.url).netloc,
                        "title": analysis_results.get("seo_metrics", {}).get("meta_tags", {}).get("title", ""),
                        "analysis_summary": {
                            "word_count": analysis_results.get("seo_metrics", {}).get("word_count", 0),
                            "schemas_found": analysis_results.get("structured_data", {}).get("schemas_found", []),
                            "faqs_count": analysis_results.get("content_elements", {}).get("faqs", {}).get("count", 0),
                            "image_count": analysis_results.get("content_elements", {}).get("images", {}).get("count", 0)
                        }
                    }
            except Exception as e:
                logger.error(f"Error processing competitor page {page.id}: {str(e)}")
                return None
        
        # Get the batch processing function from utils or use a local version
        try:
            from src.app.core.worker.utils import batch_process_with_semaphore
            # Process competitor pages in batches using utility function
            batch_results = await batch_process_with_semaphore(
                competitor_pages,
                process_competitor_page,
                batch_size=5,  # Process 5 pages at a time
                max_concurrency=3,  # Max 3 concurrent processes
                delay_between_batches=0.5  # 500ms delay between batches
            )
        except ImportError:
            # If the function isn't available, use a simple implementation
            logger.warning("batch_process_with_semaphore not found, using local implementation")
            
            # Simple local implementation
            async def local_batch_process(items, process_func):
                results = []
                semaphore = asyncio.Semaphore(3)  # Max 3 concurrent processes
                
                async def process_with_semaphore(item):
                    async with semaphore:
                        return await process_func(item)
                
                # Process all items with controlled concurrency
                tasks = [process_with_semaphore(item) for item in items]
                batch_results = await asyncio.gather(*tasks, return_exceptions=True)
                
                # Filter out exceptions
                for result in batch_results:
                    if not isinstance(result, Exception) and result is not None:
                        results.append(result)
                
                return results
            
            # Use the local implementation
            batch_results = await local_batch_process(competitor_pages, process_competitor_page)
        
        # Process results and update progress
        for result in batch_results:
            if result:
                page_id = result.pop("page_id")
                competitor_results[page_id] = result
                
                # Update progress
                processed_pages += 1
                progress = int((processed_pages / total_pages) * 100) if total_pages > 0 else 0
                
                # Update task status with progress
                await update_task_status(
                    redis=redis,  # Pass the redis client directly
                    task_key=status_key,
                    status="running",
                    progress=progress,
                    task_name="content_analysis",
                    metadata={
                        "total_pages": total_pages,
                        "processed_pages": processed_pages,
                        "current_page": f"competitor_page:{page_id}",
                        "page_url": result.get("url", "")
                    }
                )
                
                logger.info(f"Successfully analyzed competitor page {page_id}: {result.get('url', '')} ({processed_pages}/{total_pages})")
        
        # Update brief metadata with analysis results
        await update_brief_metadata(
            brief_id=brief_id,
            metadata={
                "content_analysis_results": {
                    "tracked_pages_analyzed": len(tracked_results),
                    "competitor_pages_analyzed": len(competitor_results),
                    "completed_at": datetime.now(UTC).isoformat()
                },
                "tasks": {
                    "content_analysis": {
                        "completed": True,
                        "completed_at": datetime.now(UTC).isoformat()
                    }
                }
            }
        )
        
        # Final status update
        await update_task_status(
            redis=redis,  # Pass the redis client directly
            task_key=status_key,
            status="completed",
            progress=100,
            task_name="content_analysis",
            metadata={
                "total_pages": total_pages,
                "processed_pages": processed_pages,
                "completed_at": datetime.now(UTC).isoformat(),
                "tracked_pages_analyzed": len(tracked_results),
                "competitor_pages_analyzed": len(competitor_results),
                "completed": True  # Add this field for frontend compatibility
            }
        )
        
        # Also update the task chain key that the frontend is polling
        task_chain_key = f"brief:{brief_id}:task_chain"
        try:
            # Get existing tasks data
            task_data = await safe_hgetall(redis, task_chain_key, {})
            
            # Get tasks JSON if it exists
            tasks_str = task_data.get("tasks", "{}")
            tasks = {}
            
            try:
                if isinstance(tasks_str, bytes):
                    tasks_str = tasks_str.decode('utf-8')
                tasks = json.loads(tasks_str)
            except (json.JSONDecodeError, TypeError):
                tasks = {}
            
            # Update the content_analysis task
            now = datetime.now(UTC).isoformat()
            tasks["content_analysis"] = {
                "completed": True,
                "started_at": tasks.get("content_analysis", {}).get("started_at", now),
                "completed_at": now
            }
            
            # Update the task chain
            await safe_hmset(
                redis=redis,
                key=task_chain_key,
                mapping={
                    "tasks": json.dumps(tasks),
                    "updated_at": now,
                    "progress": "100"  # Make sure progress is updated too
                },
                expire_seconds=86400  # 24 hours TTL
            )
            
            logger.info(f"Updated task chain status for content_analysis in brief {brief_id}")
        except Exception as e:
            logger.error(f"Error updating task chain status: {str(e)}")
            # Continue despite this error - the main task has completed successfully
        
        # Create a simplified version to avoid serialization issues
        simplified_results = {
            "status": "completed",
            "tracked_pages_analyzed": len(tracked_results),
            "competitor_pages_analyzed": len(competitor_results),
            "tracked_urls": [data.get("url", "") for data in tracked_results.values()],
            "competitor_urls": [data.get("url", "") for data in competitor_results.values()],
            "completion_time": datetime.now(UTC).isoformat()
        }
        
        # Return minimal data to prevent serialization issues
        return simplified_results
    
    except Exception as e:
        logger.error(f"Error in content analysis for brief {brief_id}: {str(e)}")
        
        # Update task status to failed
        try:
            status_key = f"task:brief_{brief_id}:content_analysis"
            await update_task_status(
                redis=redis,  # Pass the redis client directly
                task_key=status_key,
                status="failed",
                task_name="content_analysis",
                error=str(e)
            )
        except Exception as status_error:
            logger.error(f"Failed to update error status: {str(status_error)}")
            
        raise

async def analyze_page_content(
    html_content: str, 
    url: str, 
    snapshot_id: int,
    page_type: str = "tracked_page"
) -> Dict[str, Any]:
    """
    Analyze page content and extract structured information.
    
    Args:
        html_content: HTML content to analyze
        url: URL of the page
        snapshot_id: ID of the snapshot
        page_type: Type of page ('tracked_page' or 'competitor_page')
        
    Returns:
        Dict[str, Any]: Content analysis results
    """
    logger.info(f"Analyzing content for {page_type} snapshot {snapshot_id}")
    
    try:
        # Create analyzer instance
        analyzer = ContentAnalyzer(html_content, url)
        
        # Run analyses with timeouts to prevent hanging on malformed content
        try:
            structured_data = await asyncio.wait_for(
                asyncio.to_thread(analyzer.analyze_structured_data),
                timeout=60.0  # 60 second timeout
            )
        except (asyncio.TimeoutError, Exception) as e:
            logger.warning(f"Error or timeout analyzing structured data: {str(e)}")
            structured_data = {
                'schemas_found': [],
                'by_type': {},
                'counts': {'json_ld': 0, 'microdata': 0, 'rdfa': 0, 'opengraph': 0},
                'summary': {'total_schemas': 0, 'schema_types': [], 'implementation_counts': {}}
            }
        
        try:
            visual_elements = await asyncio.wait_for(
                asyncio.to_thread(analyzer.analyze_visual_elements),
                timeout=30.0  # 30 second timeout
            )
        except (asyncio.TimeoutError, Exception) as e:
            logger.warning(f"Error or timeout analyzing visual elements: {str(e)}")
            visual_elements = {
                'images': {'count': 0, 'details': [], 'with_alt': 0, 'lazy_loaded': 0},
                'tables': {'count': 0, 'details': [], 'responsive': 0},
                'links': {'internal_count': 0, 'external_count': 0, 'internal_links': [], 'external_links': [], 'nofollow_count': 0},
                'media': {'video': 0, 'audio': 0, 'iframe': 0, 'svg': 0}
            }
        
        try:
            cta_positions = await asyncio.wait_for(
                asyncio.to_thread(analyzer.find_cta_positions),
                timeout=30.0  # 30 second timeout
            )
        except (asyncio.TimeoutError, Exception) as e:
            logger.warning(f"Error or timeout finding CTA positions: {str(e)}")
            cta_positions = []
        
        try:
            faq_analysis = await asyncio.wait_for(
                asyncio.to_thread(analyzer.analyze_faqs),
                timeout=30.0  # 30 second timeout
            )
        except (asyncio.TimeoutError, Exception) as e:
            logger.warning(f"Error or timeout analyzing FAQs: {str(e)}")
            faq_analysis = {'count': 0, 'faqs': [], 'has_schema_markup': False, 'sources': {'schema': 0, 'html': 0}}
        
        # Calculate word count and text/HTML ratio
        text_content = analyzer.soup.get_text(strip=True)
        word_count = len(text_content.split())
        text_html_ratio = len(text_content) / len(html_content) if html_content else None
        
        # Count headings
        heading_counts = {
            f'h{i}_count': len(analyzer.soup.find_all(f'h{i}'))
            for i in range(1, 7)
        }
        
        # Extract meta tags
        meta_tags = {
            'title': analyzer.soup.title.string if analyzer.soup.title else None,
            'description': analyzer.soup.find('meta', {'name': 'description'})['content'] if analyzer.soup.find('meta', {'name': 'description'}) else None,
            'robots': analyzer.soup.find('meta', {'name': 'robots'})['content'] if analyzer.soup.find('meta', {'name': 'robots'}) else None,
            'canonical': analyzer.soup.find('link', {'rel': 'canonical'})['href'] if analyzer.soup.find('link', {'rel': 'canonical'}) else None
        }
        
        # Count resources
        resource_counts = {
            'scripts': len(analyzer.soup.find_all('script')),
            'stylesheets': len(analyzer.soup.find_all('link', {'rel': 'stylesheet'})),
            'images': len(analyzer.soup.find_all('img')),
            'fonts': len(analyzer.soup.find_all('link', {'rel': ['preload', 'stylesheet'], 'as': 'font'}))
        }
        
        # Store all analysis data in the structured format
        analysis_data = {
            'version': '1.0',
            'analyzed_at': datetime.now(UTC).isoformat(),
            'structured_data': {
                'schemas_found': structured_data['schemas_found'],
                'by_type': structured_data['by_type'],
                'counts': structured_data['counts'],
                'summary': structured_data['summary']
            },
            'content_elements': {
                'faqs': {
                    'count': faq_analysis['count'],
                    'items': faq_analysis['faqs'],
                    'has_schema_markup': faq_analysis['has_schema_markup']
                },
                'images': {
                    'count': visual_elements['images']['count'],
                    'with_alt': visual_elements['images']['with_alt'],
                    'details': visual_elements['images']['details']
                },
                'tables': {
                    'count': visual_elements['tables']['count'],
                    'with_headers': len([t for t in visual_elements['tables']['details'] if t['has_header']]),
                    'details': visual_elements['tables']['details']
                },
                'links': {
                    'internal_count': visual_elements['links']['internal_count'],
                    'external_count': visual_elements['links']['external_count'],
                    'internal_links': visual_elements['links']['internal_links'],
                    'external_links': visual_elements['links']['external_links']
                },
                'ctas': {
                    'count': len(cta_positions),
                    'items': cta_positions
                }
            },
            'seo_metrics': {
                'text_html_ratio': text_html_ratio,
                'word_count': word_count,
                'heading_structure': heading_counts,
                'meta_tags': meta_tags
            },
            'performance_metrics': {
                'page_size': len(html_content),
                'resource_counts': resource_counts
            }
        }
        
        return analysis_data
        
    except Exception as e:
        logger.error(f"Error analyzing content for {page_type} snapshot {snapshot_id}: {str(e)}")
        # Return basic error analysis
        return {
            'version': '1.0',
            'analyzed_at': datetime.now(UTC).isoformat(),
            'error': str(e),
            'status': 'failed'
        } 