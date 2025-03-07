"""
Worker task for analyzing page snapshots.
"""
from datetime import datetime, UTC
from typing import Dict, Any, Optional

from arq import Worker
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from loguru import logger

from src.app.core.worker.db import get_db_session
from src.app.models.seo import PageSnapshot
from src.app.core.worker.utils import get_deterministic_job_id
from src.app.core.content_analyzer import ContentAnalyzer

async def analyze_page_snapshot(ctx: Worker, snapshot_id: int) -> str:
    """Analyze a page snapshot's content."""
    logger.info(f"Starting content analysis [snapshot_id={snapshot_id}]")
    
    try:
        async with get_db_session() as session:
            try:
                # Get snapshot
                snapshot = await session.get(PageSnapshot, snapshot_id)
                if not snapshot:
                    logger.error(f"Snapshot {snapshot_id} not found")
                    return f"Error: Snapshot {snapshot_id} not found"
                
                now = datetime.now(UTC)
                
                try:
                    # Create analyzer instance
                    analyzer = ContentAnalyzer(snapshot.raw_html, snapshot.url)
                    
                    # Run analyses
                    structured_data = analyzer.analyze_structured_data()
                    visual_elements = analyzer.analyze_visual_elements()
                    cta_positions = analyzer.find_cta_positions()
                    faq_analysis = analyzer.analyze_faqs()
                    
                    # Calculate word count and text/HTML ratio
                    text_content = analyzer.soup.get_text(strip=True)
                    word_count = len(text_content.split())
                    text_html_ratio = len(text_content) / len(snapshot.raw_html) if snapshot.raw_html else None
                    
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
                        'videos': len(analyzer.soup.find_all(['video', 'iframe[src*="youtube"]', 'iframe[src*="vimeo"]'])),
                        'iframes': len(analyzer.soup.find_all('iframe')),
                        'forms': len(analyzer.soup.find_all('form'))
                    }
                    
                    # Store analysis results in snapshot.content_analysis
                    snapshot.content_analysis = {
                        'structured_data': {
                            'schemas_found': structured_data.get('schemas_found', []),
                            'schema_types': structured_data.get('schema_types', []),
                            'has_organization': structured_data.get('has_organization', False),
                            'has_breadcrumbs': structured_data.get('has_breadcrumbs', False),
                            'has_faq': structured_data.get('has_faq', False),
                            'has_product': structured_data.get('has_product', False),
                            'has_article': structured_data.get('has_article', False),
                            'has_local_business': structured_data.get('has_local_business', False)
                        },
                        'visual_elements': {
                            'images': {
                                'count': visual_elements.get('images', {}).get('count', 0),
                                'with_alt': visual_elements.get('images', {}).get('with_alt', 0),
                                'without_alt': visual_elements.get('images', {}).get('without_alt', 0),
                                'largest_image': visual_elements.get('images', {}).get('largest_image', {}),
                                'image_urls': visual_elements.get('images', {}).get('image_urls', [])[:20]  # Limit to 20 images
                            },
                            'videos': {
                                'count': visual_elements.get('videos', {}).get('count', 0),
                                'sources': visual_elements.get('videos', {}).get('sources', [])
                            },
                            'links': {
                                'internal_count': visual_elements.get('links', {}).get('internal_count', 0),
                                'external_count': visual_elements.get('links', {}).get('external_count', 0),
                                'internal_links': visual_elements.get('links', {}).get('internal_links', []),
                                'external_links': visual_elements.get('links', {}).get('external_links', [])
                            },
                            'ctas': {
                                'count': len(cta_positions),
                                'items': cta_positions,
                                'by_section': {}  # Group CTAs by section if needed
                            }
                        },
                        'seo_metrics': {
                            'text_html_ratio': text_html_ratio,
                            'word_count': word_count,
                            'heading_structure': heading_counts,
                            'keyword_density': {},  # To be filled by keyword analysis
                            'meta_tags': meta_tags
                        },
                        'performance_metrics': {
                            'load_time': None,  # Would need real browser data
                            'page_size': len(snapshot.raw_html),
                            'resource_counts': resource_counts
                        }
                    }
                    
                    snapshot.analyzed_at = now
                    snapshot.status = "analyzed"
                    
                    try:
                        await session.commit()
                        logger.info(f"Successfully analyzed snapshot {snapshot_id}")
                        
                        # Log some key metrics
                        logger.info(f"Content Analysis Summary for {snapshot.url}:")
                        logger.info(f"- Word Count: {word_count}")
                        logger.info(f"- Images: {visual_elements['images']['count']} ({visual_elements['images']['with_alt']} with alt text)")
                        logger.info(f"- Links: {visual_elements['links']['internal_count']} internal, {visual_elements['links']['external_count']} external")
                        logger.info(f"- FAQs: {faq_analysis['count']}")
                        logger.info(f"- CTAs: {len(cta_positions)}")
                        logger.info(f"- Schema.org types: {', '.join(structured_data['schemas_found'])}")
                        
                        # Queue AI insights generation for the tracked page
                        try:
                            redis = ctx['redis']
                            queue_name = 'arq:queue'  # Use consistent queue name
                            
                            # Generate a deterministic job ID for AI insights
                            ai_insights_job_id = get_deterministic_job_id("tracked_page_ai_insights", snapshot.tracked_page_id)
                            
                            # Queue AI insights generation task
                            ai_insights_job = await redis.enqueue_job(
                                'generate_tracked_page_ai_insights',
                                snapshot.tracked_page_id,
                                False,  # Not using mock data
                                _queue_name=queue_name,
                                _job_id=ai_insights_job_id
                            )
                            
                            if ai_insights_job:
                                logger.info(f"Queued AI insights generation for tracked page {snapshot.tracked_page_id}")
                            else:
                                logger.info(f"AI insights generation already queued for tracked page {snapshot.tracked_page_id}")
                        except Exception as queue_error:
                            logger.error(f"Failed to queue AI insights generation task: {str(queue_error)}")
                            # Continue processing even if queueing fails
                        
                        return f"Successfully analyzed snapshot {snapshot_id}"
                    except Exception as commit_error:
                        logger.error(f"Failed to commit analysis results: {str(commit_error)}")
                        await session.rollback()
                        return f"Failed to commit analysis results: {str(commit_error)}"
                    
                except Exception as analysis_error:
                    logger.error(f"Failed to analyze snapshot {snapshot_id}: {str(analysis_error)}")
                    try:
                        snapshot.status = "analysis_failed"
                        snapshot.error_message = f"Analysis failed: {str(analysis_error)}"
                        await session.commit()
                    except Exception as commit_error:
                        logger.error(f"Failed to update snapshot status: {str(commit_error)}")
                        await session.rollback()
                    return f"Failed to analyze snapshot: {str(analysis_error)}"
                    
            except Exception as session_error:
                logger.error(f"Error in analyze_page_snapshot session: {str(session_error)}")
                await session.rollback()
                return f"Error in analyze_page_snapshot: {str(session_error)}"
                
    except Exception as outer_error:
        logger.error(f"Critical error in analyze_page_snapshot: {str(outer_error)}")
        return f"Critical error in analyze_page_snapshot: {str(outer_error)}" 