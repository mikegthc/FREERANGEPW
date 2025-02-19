"""Test script for competitor page analysis features.

This script implements and tests the following features:
1. Structured data detection (JSON-LD, Microdata, RDFa)
2. Visual elements analysis (images, tables, links)
3. CTA position tracking
4. Content structure analysis
"""

import asyncio
import logging
import sys
from pathlib import Path
import json
import extruct
from w3lib.html import get_base_url

# Add the project root to Python path
project_root = str(Path(__file__).parent.parent.parent)
sys.path.insert(0, project_root)

from bs4 import BeautifulSoup
from typing import Dict, List, Tuple, Optional, Any
from datetime import datetime, UTC
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.db.database import async_session
from src.app.models.serp import CompetitorSnapshot, CompetitorPage
from src.app.models.seo import Brief
from src.app.core.config import settings

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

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
        self.soup = BeautifulSoup(html_content, 'html.parser')
        self.url = url
        self.html_content = html_content
        self.base_url = get_base_url(url, html_content)
    
    def analyze_structured_data(self) -> Dict[str, Any]:
        """
        Extract and analyze all structured data from the page.
        Includes JSON-LD, Microdata, RDFa, and Open Graph.
        """
        try:
            # Extract all structured data using extruct
            data = extruct.extract(
                self.html_content,
                base_url=self.base_url,
                syntaxes=['json-ld', 'microdata', 'rdfa', 'opengraph'],
                uniform=True
            )
            
            # Initialize results structure
            results = {
                'schemas_found': [],
                'by_type': {},
                'counts': {
                    'json_ld': len(data.get('json-ld', [])),
                    'microdata': len(data.get('microdata', [])),
                    'rdfa': len(data.get('rdfa', [])),
                    'opengraph': len(data.get('opengraph', [])),
                },
                'raw_data': data  # Store raw data for detailed analysis
            }
            
            # Process JSON-LD
            for item in data.get('json-ld', []):
                schema_type = item.get('@type')
                if not schema_type:
                    continue
                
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
                            if prop in item:
                                properties[prop] = item[prop]
                        
                        results['by_type'][st].append({
                            'source': 'json-ld',
                            'properties': properties
                        })
            
            # Process Microdata
            for item in data.get('microdata', []):
                schema_type = item.get('type')
                if not schema_type:
                    continue
                
                if schema_type not in results['schemas_found']:
                    results['schemas_found'].append(schema_type)
                
                if schema_type in self.SCHEMA_TYPES_OF_INTEREST:
                    if schema_type not in results['by_type']:
                        results['by_type'][schema_type] = []
                    
                    # Extract properties
                    properties = {
                        k: v for k, v in item.items()
                        if k in self.SCHEMA_TYPES_OF_INTEREST[schema_type]
                    }
                    
                    results['by_type'][schema_type].append({
                        'source': 'microdata',
                        'properties': properties
                    })
            
            # Process RDFa
            for item in data.get('rdfa', []):
                schema_type = item.get('type')
                if not schema_type:
                    continue
                
                if schema_type not in results['schemas_found']:
                    results['schemas_found'].append(schema_type)
                
                if schema_type in self.SCHEMA_TYPES_OF_INTEREST:
                    if schema_type not in results['by_type']:
                        results['by_type'][schema_type] = []
                    
                    properties = {
                        k: v for k, v in item.items()
                        if k in self.SCHEMA_TYPES_OF_INTEREST[schema_type]
                    }
                    
                    results['by_type'][schema_type].append({
                        'source': 'rdfa',
                        'properties': properties
                    })
            
            # Add summary statistics
            results['summary'] = {
                'total_schemas': len(results['schemas_found']),
                'schema_types': results['schemas_found'],
                'implementation_counts': {
                    schema_type: len(instances)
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
                }
            }
    
    def analyze_faqs(self) -> Dict:
        """Extract and analyze FAQ sections."""
        faqs = []
        
        # Look for schema.org FAQ markup
        faq_schema = self.soup.find_all('script', type='application/ld+json')
        for script in faq_schema:
            try:
                data = eval(script.string)
                if isinstance(data, dict) and data.get('@type') == 'FAQPage':
                    for item in data.get('mainEntity', []):
                        if item.get('@type') == 'Question':
                            faqs.append({
                                'question': item.get('name', ''),
                                'answer': item.get('acceptedAnswer', {}).get('text', '')
                            })
            except:
                continue
        
        # Look for common FAQ patterns in HTML
        faq_sections = self.soup.find_all(['div', 'section'], class_=lambda x: x and 'faq' in x.lower())
        for section in faq_sections:
            questions = section.find_all(['h2', 'h3', 'h4', 'dt'])
            for q in questions:
                answer = q.find_next(['p', 'dd'])
                if answer:
                    faqs.append({
                        'question': q.get_text(strip=True),
                        'answer': answer.get_text(strip=True)
                    })
        
        return {
            'count': len(faqs),
            'faqs': faqs,
            'has_schema_markup': bool(faq_schema)
        }
    
    def analyze_visual_elements(self) -> Dict:
        """Analyze images, tables, and links."""
        # Image analysis
        images = self.soup.find_all('img')
        image_data = [{
            'src': img.get('src', ''),
            'alt': img.get('alt', ''),
            'width': img.get('width', ''),
            'height': img.get('height', '')
        } for img in images if img.get('src')]
        
        # Table analysis
        tables = self.soup.find_all('table')
        table_data = [{
            'rows': len(table.find_all('tr')),
            'columns': len(table.find_all('tr')[0].find_all(['td', 'th'])) if table.find_all('tr') else 0,
            'has_header': bool(table.find('th'))
        } for table in tables]
        
        # Link analysis
        links = self.soup.find_all('a', href=True)
        internal_links = []
        external_links = []
        
        for link in links:
            href = link.get('href', '')
            if href.startswith(('http', 'https')):
                if self.url in href:
                    internal_links.append(href)
                else:
                    external_links.append(href)
            elif href.startswith('/'):
                internal_links.append(href)
        
        return {
            'images': {
                'count': len(image_data),
                'details': image_data
            },
            'tables': {
                'count': len(table_data),
                'details': table_data
            },
            'links': {
                'internal_count': len(internal_links),
                'external_count': len(external_links),
                'internal_links': internal_links,
                'external_links': external_links
            }
        }
    
    def find_cta_positions(self) -> List[Dict]:
        """Identify and analyze CTA positions."""
        cta_elements = []
        
        # Common CTA patterns
        cta_patterns = {
            'buttons': self.soup.find_all('button'),
            'links': self.soup.find_all('a', class_=lambda x: x and any(term in x.lower() for term in ['cta', 'button', 'btn'])),
            'inputs': self.soup.find_all('input', type=['submit', 'button'])
        }
        
        for element_type, elements in cta_patterns.items():
            for elem in elements:
                # Get element's position in the document
                previous_elements = elem.find_all_previous()
                position = len(previous_elements)
                
                # Get surrounding text context
                context = ' '.join(filter(None, [
                    elem.get_text(strip=True),
                    elem.get('value', ''),
                    elem.get('title', '')
                ]))
                
                if context:  # Only include if there's actual content
                    cta_elements.append({
                        'type': element_type,
                        'position': position,
                        'text': context,
                        'classes': elem.get('class', []),
                        'relative_position': f"{(position / len(self.soup.find_all())) * 100:.2f}%"
                    })
        
        return sorted(cta_elements, key=lambda x: x['position'])

async def analyze_competitor_snapshot(snapshot_id: int, session: AsyncSession) -> Dict:
    """Analyze a competitor snapshot and update its metadata."""
    # Get the snapshot
    result = await session.execute(
        select(CompetitorSnapshot)
        .where(CompetitorSnapshot.id == snapshot_id)
    )
    snapshot = result.scalar_one_or_none()
    
    if not snapshot:
        raise ValueError(f"Snapshot {snapshot_id} not found")
    
    # Get the competitor page for the URL
    result = await session.execute(
        select(CompetitorPage)
        .where(CompetitorPage.id == snapshot.competitor_page_id)
    )
    competitor_page = result.scalar_one_or_none()
    
    if not competitor_page:
        raise ValueError(f"Competitor page not found for snapshot {snapshot_id}")
    
    # Create analyzer instance
    analyzer = ContentAnalyzer(snapshot.raw_html, competitor_page.url)
    
    # Run analyses
    structured_data = analyzer.analyze_structured_data()
    faq_analysis = analyzer.analyze_faqs()
    visual_elements = analyzer.analyze_visual_elements()
    cta_positions = analyzer.find_cta_positions()
    
    # Update snapshot metadata
    new_metadata = {
        **(snapshot.page_metadata or {}),
        'content_analysis': {
            'structured_data': structured_data,
            'faqs': faq_analysis,
            'visual_elements': visual_elements,
            'cta_positions': cta_positions,
            'analyzed_at': datetime.now(UTC).isoformat()
        }
    }
    
    snapshot.page_metadata = new_metadata
    await session.commit()
    
    return new_metadata['content_analysis']

async def main():
    """Main test function."""
    async with async_session() as session:
        # Get all competitor pages with their latest snapshots
        result = await session.execute(
            select(CompetitorPage, CompetitorSnapshot)
            .join(CompetitorSnapshot, CompetitorPage.id == CompetitorSnapshot.competitor_page_id)
            .where(CompetitorSnapshot.is_deleted == False)
            .distinct(CompetitorPage.id)  # Get only one snapshot per competitor
            .order_by(CompetitorPage.id, CompetitorSnapshot.created_at.desc())  # Get the latest snapshot
        )
        competitors = result.fetchall()
        
        if not competitors:
            logger.error("No competitor pages found in database")
            return
        
        logger.info(f"\n=== Content Analysis Test - {len(competitors)} Competitors ===")
        logger.info("=" * 50)
        
        for competitor_page, snapshot in competitors:
            try:
                logger.info(f"\n\n=== Analyzing Competitor: {competitor_page.domain} ===")
                logger.info(f"URL: {competitor_page.url}")
                logger.info(f"Snapshot ID: {snapshot.id}")
                logger.info(f"Snapshot Date: {snapshot.created_at}")
                logger.info("-" * 50)
                
                analysis_results = await analyze_competitor_snapshot(snapshot.id, session)
                
                # Print structured data summary
                logger.info("\nStructured Data Summary:")
                structured_data = analysis_results['structured_data']
                logger.info(f"Total Schema.org types found: {structured_data['summary']['total_schemas']}")
                logger.info("\nSchema Implementation Counts:")
                logger.info(f"JSON-LD: {structured_data['counts']['json_ld']}")
                logger.info(f"Microdata: {structured_data['counts']['microdata']}")
                logger.info(f"RDFa: {structured_data['counts']['rdfa']}")
                logger.info(f"OpenGraph: {structured_data['counts']['opengraph']}")
                
                if structured_data['schemas_found']:
                    logger.info("\nDetected Schema Types:")
                    for schema_type in structured_data['schemas_found']:
                        if schema_type in structured_data['by_type']:
                            instances = structured_data['by_type'][schema_type]
                            logger.info(f"\n{schema_type} ({len(instances)} instances):")
                            for idx, instance in enumerate(instances, 1):
                                logger.info(f"  Instance #{idx} ({instance['source']}):")
                                for prop, value in instance['properties'].items():
                                    # Truncate long values for readability
                                    if isinstance(value, str) and len(value) > 100:
                                        value = value[:100] + "..."
                                    elif isinstance(value, (list, dict)):
                                        value = f"{type(value).__name__} with {len(value)} items"
                                    logger.info(f"    {prop}: {value}")
                
                # Print content summary
                logger.info("\nContent Summary:")
                logger.info(f"FAQs found: {analysis_results['faqs']['count']}")
                logger.info(f"Images: {analysis_results['visual_elements']['images']['count']}")
                logger.info(f"Tables: {analysis_results['visual_elements']['tables']['count']}")
                logger.info(f"Internal links: {analysis_results['visual_elements']['links']['internal_count']}")
                logger.info(f"External links: {analysis_results['visual_elements']['links']['external_count']}")
                logger.info(f"CTAs found: {len(analysis_results['cta_positions'])}")
                
                # Print image details
                if analysis_results['visual_elements']['images']['count'] > 0:
                    logger.info("\nImage Details:")
                    images_with_alt = sum(1 for img in analysis_results['visual_elements']['images']['details'] if img['alt'])
                    logger.info(f"Images with alt text: {images_with_alt}/{analysis_results['visual_elements']['images']['count']}")
                
                # Print FAQ details if found
                if analysis_results['faqs']['count'] > 0:
                    logger.info("\nFAQ Details:")
                    for i, faq in enumerate(analysis_results['faqs']['faqs'], 1):
                        logger.info(f"\nFAQ #{i}:")
                        logger.info(f"Q: {faq['question']}")
                        logger.info(f"A: {faq['answer'][:200]}..." if len(faq['answer']) > 200 else f"A: {faq['answer']}")
                
                # # Print CTA details
                # if analysis_results['cta_positions']:
                #     logger.info("\nCTA Details:")
                #     for i, cta in enumerate(analysis_results['cta_positions'], 1):
                #         logger.info(f"\nCTA #{i}:")
                #         logger.info(f"Text: {cta['text']}")
                #         logger.info(f"Type: {cta['type']}")
                #         logger.info(f"Position: {cta['relative_position']}")
                
                # Print table details if found
                if analysis_results['visual_elements']['tables']['count'] > 0:
                    logger.info("\nTable Details:")
                    tables_with_headers = sum(1 for table in analysis_results['visual_elements']['tables']['details'] if table['has_header'])
                    logger.info(f"Tables with headers: {tables_with_headers}/{analysis_results['visual_elements']['tables']['count']}")
                    for i, table in enumerate(analysis_results['visual_elements']['tables']['details'], 1):
                        logger.info(f"\nTable #{i}:")
                        logger.info(f"Rows: {table['rows']}")
                        logger.info(f"Columns: {table['columns']}")
                        logger.info(f"Has Header: {table['has_header']}")
                
            except Exception as e:
                logger.error(f"Error analyzing competitor {competitor_page.url}: {str(e)}")
                continue
        
        logger.info("\n" + "=" * 50)
        logger.info(f"Analysis completed for {len(competitors)} competitors")
        logger.info("=" * 50)

if __name__ == "__main__":
    asyncio.run(main()) 