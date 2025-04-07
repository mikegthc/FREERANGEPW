#!/usr/bin/env python
import sys
import asyncio
import logging
import argparse
from datetime import datetime
from typing import List, Dict, Any, Optional
from datetime import datetime, timezone

# Add the src directory to the path so we can import modules
import os
import sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../')))

from sqlalchemy import select, desc, func

from src.app.core.config import settings
from src.app.core.db.database import async_session
from src.app.models.seo import Brief, BriefKeyword, Keyword
import numpy as np
import tabulate

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger("debug_keyword_scoring")

async def debug_keyword_scoring(brief_id: int, limit: int = 10):
    """Debug keyword scoring by examining a sample of keywords."""
    logger.info(f"Debugging keyword scoring for brief {brief_id}")
    
    try:
        async with async_session() as session:
            # Get brief
            brief = await session.get(Brief, brief_id)
            if not brief:
                raise ValueError(f"Brief {brief_id} not found")
            
            # Get primary intent from brief
            primary_intent = []
            if brief.brief_metadata and 'primary_intent' in brief.brief_metadata:
                primary_intent = brief.brief_metadata['primary_intent']
            
            logger.info(f"Brief: {brief.id}")
            logger.info(f"Focus keyword: {brief.focus_keyword}")
            logger.info(f"Primary intent: {primary_intent}")
            
            # Get keywords with scores and their attributes
            stmt = (
                select(BriefKeyword, Keyword.keyword_text)
                .join(Keyword, BriefKeyword.keyword_id == Keyword.id)
                .where(BriefKeyword.brief_id == brief_id)
                .order_by(BriefKeyword.score.desc())
                .limit(limit)
            )
            result = await session.execute(stmt)
            top_keywords = result.all()
            
            # Get keywords with gap score = 1
            stmt = (
                select(BriefKeyword, Keyword.keyword_text)
                .join(Keyword, BriefKeyword.keyword_id == Keyword.id)
                .where(BriefKeyword.brief_id == brief_id)
                .limit(1000)
            )
            result = await session.execute(stmt)
            all_keywords = result.all()
            
            gap_keywords = []
            non_gap_keywords = []
            
            for keyword, keyword_text in all_keywords:
                gap_score = 0
                if keyword.competitor_usage and "competitor_usage" in keyword.competitor_usage and "domestic_usage" in keyword.competitor_usage:
                    # Gap exists if any competitor uses keyword but tracked page doesn't
                    gap = any(keyword.competitor_usage["competitor_usage"]) and keyword.competitor_usage["domestic_usage"] == 0
                    gap_score = 1 if gap else 0
                
                if gap_score == 1:
                    gap_keywords.append((keyword, keyword_text))
                    if len(gap_keywords) >= limit:
                        break
                else:
                    non_gap_keywords.append((keyword, keyword_text))
                    if len(non_gap_keywords) >= limit:
                        break
            
            weights = settings.KEYWORD_SCORING_WEIGHTS if hasattr(settings, 'KEYWORD_SCORING_WEIGHTS') else [0.4, 0.3, 0.2, 0.1]
            
            def debug_keyword_group(title, keywords):
                logger.info(f"\n=== {title} ===")
                table_data = []
                
                for brief_kw, keyword_text in keywords:
                    # Calculate component scores
                    intent_score = 0
                    if primary_intent and brief_kw.intent:
                        intent_score = 1 if any(intent in brief_kw.intent for intent in primary_intent) else 0
                    
                    volume_score = 0
                    if hasattr(brief_kw, 'volume') and brief_kw.volume:
                        volume_score = np.log10(brief_kw.volume + 1) / 6
                    
                    gap_score = 0
                    if brief_kw.competitor_usage and "competitor_usage" in brief_kw.competitor_usage and "domestic_usage" in brief_kw.competitor_usage:
                        gap = any(brief_kw.competitor_usage["competitor_usage"]) and brief_kw.competitor_usage["domestic_usage"] == 0
                        gap_score = 1 if gap else 0
                    
                    similarity_score = 0
                    if hasattr(brief_kw, 'cosine_similarity') and brief_kw.cosine_similarity is not None:
                        similarity_score = brief_kw.cosine_similarity
                    
                    # Calculate what score should be using correct weights
                    expected_score = np.dot(
                        [intent_score, volume_score, gap_score, similarity_score],
                        weights
                    )
                    
                    # Show component calculations and weights
                    intent_component = intent_score * weights[0]
                    volume_component = volume_score * weights[1]
                    gap_component = gap_score * weights[2]
                    similarity_component = similarity_score * weights[3]
                    
                    table_data.append([
                        keyword_text,
                        f"{brief_kw.score:.4f}" if brief_kw.score is not None else "None",
                        f"{expected_score:.4f}",
                        f"{intent_score} × {weights[0]} = {intent_component:.4f}",
                        f"{volume_score:.4f} × {weights[1]} = {volume_component:.4f}",
                        f"{gap_score} × {weights[2]} = {gap_component:.4f}",
                        f"{similarity_score:.4f} × {weights[3]} = {similarity_component:.4f}"
                    ])
                
                headers = ["Keyword", "Actual", "Expected", "Intent", "Volume", "Gap", "Similarity"]
                logger.info("\n" + tabulate.tabulate(table_data, headers=headers))
            
            # Debug top keywords
            debug_keyword_group("Top Scored Keywords", top_keywords)
            
            # Debug keywords with gap score = 1
            if gap_keywords:
                debug_keyword_group("Keywords with Gap Score = 1", gap_keywords)
            
            # Debug keywords with gap score = 0
            if non_gap_keywords:
                debug_keyword_group("Keywords with Gap Score = 0", non_gap_keywords)
            
    except Exception as e:
        logger.error(f"Error debugging keyword scoring: {str(e)}")
        raise

def parse_args():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(description='Debug keyword scoring')
    parser.add_argument('--brief-id', type=int, required=True, help='ID of the brief to analyze')
    parser.add_argument('--limit', type=int, default=10, help='Number of keywords to display')
    return parser.parse_args()

async def main():
    """Run the main script."""
    args = parse_args()
    await debug_keyword_scoring(args.brief_id, args.limit)

if __name__ == '__main__':
    asyncio.run(main()) 