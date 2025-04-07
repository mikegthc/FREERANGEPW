"""
Example demonstrating the TaskGraph implementation for managing complex task dependencies.

This example shows how to use the TaskGraph class to define and execute tasks
with dependencies, ensuring that tasks are executed in the correct order and
only when their dependencies have completed successfully.
"""

import asyncio
import time
from typing import Dict, List, Any

from loguru import logger
from redis.asyncio import Redis

from src.app.core.redis_pool import get_redis_client_from_config
from src.app.core.utils.task_graph import TaskGraph, TaskNode


# Example task functions
async def fetch_serp_results(brief_id: str, keyword: str) -> Dict[str, Any]:
    """
    Simulate fetching SERP results for a keyword.
    
    Args:
        brief_id: Brief ID
        keyword: Keyword to search for
        
    Returns:
        Dictionary of SERP results
    """
    logger.info(f"Fetching SERP results for keyword: {keyword}")
    # Simulate API call
    await asyncio.sleep(1)
    return {
        "keyword": keyword,
        "results": [
            {"url": "https://example.com/page1", "title": "Example Page 1"},
            {"url": "https://example.com/page2", "title": "Example Page 2"},
            {"url": "https://competitor.com/page1", "title": "Competitor Page 1"},
        ]
    }


async def analyze_competitors(brief_id: str, serp_results: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    Simulate analyzing competitors from SERP results.
    
    Args:
        brief_id: Brief ID
        serp_results: SERP results from fetch_serp_results
        
    Returns:
        List of competitor analyses
    """
    logger.info(f"Analyzing competitors for keyword: {serp_results['keyword']}")
    # Simulate analysis
    await asyncio.sleep(2)
    
    competitors = []
    for result in serp_results["results"]:
        if "competitor.com" in result["url"]:
            competitors.append({
                "url": result["url"],
                "title": result["title"],
                "analysis": "This competitor has good content but poor technical SEO."
            })
    
    return competitors


async def extract_keywords(brief_id: str, content: str) -> List[str]:
    """
    Simulate extracting keywords from content.
    
    Args:
        brief_id: Brief ID
        content: Content to extract keywords from
        
    Returns:
        List of extracted keywords
    """
    logger.info(f"Extracting keywords from content for brief: {brief_id}")
    # Simulate extraction
    await asyncio.sleep(1.5)
    return ["keyword1", "keyword2", "keyword3"]


async def analyze_content(brief_id: str, content: str, keywords: List[str]) -> Dict[str, Any]:
    """
    Simulate analyzing content with extracted keywords.
    
    Args:
        brief_id: Brief ID
        content: Content to analyze
        keywords: Keywords extracted from extract_keywords
        
    Returns:
        Content analysis results
    """
    logger.info(f"Analyzing content for brief: {brief_id}")
    # Simulate analysis
    await asyncio.sleep(2)
    return {
        "readability_score": 85,
        "keyword_density": {k: 0.05 for k in keywords},
        "recommendations": [
            "Add more headings",
            "Increase keyword density for 'keyword1'",
            "Add more internal links"
        ]
    }


async def generate_brief_report(
    brief_id: str,
    competitor_analysis: List[Dict[str, Any]],
    content_analysis: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Simulate generating a final brief report.
    
    Args:
        brief_id: Brief ID
        competitor_analysis: Competitor analysis from analyze_competitors
        content_analysis: Content analysis from analyze_content
        
    Returns:
        Final brief report
    """
    logger.info(f"Generating final report for brief: {brief_id}")
    # Simulate report generation
    await asyncio.sleep(1)
    return {
        "brief_id": brief_id,
        "timestamp": time.time(),
        "competitor_insights": {
            "count": len(competitor_analysis),
            "summary": "Competitors have good content but poor technical SEO."
        },
        "content_insights": {
            "readability": content_analysis["readability_score"],
            "keyword_optimization": "Good, but could be improved for some keywords."
        },
        "recommendations": content_analysis["recommendations"] + [
            "Implement schema markup like competitors",
            "Improve meta descriptions"
        ]
    }


async def run_task_graph_example():
    """Run the task graph example."""
    # Get Redis client
    redis = await get_redis_client_from_config()
    
    try:
        # Create a task graph
        brief_id = f"example-{int(time.time())}"
        content = "This is example content for brief analysis."
        graph = TaskGraph(brief_id)
        
        # Add tasks
        graph.add_task("serp_search", fetch_serp_results, brief_id, "example keyword")
        graph.add_task("keyword_extraction", extract_keywords, brief_id, content)
        
        # Execute the first set of tasks to get their results
        logger.info(f"Starting task graph execution for brief: {brief_id}")
        start_time = time.time()
        
        # Execute the first set of tasks
        first_results = {}
        
        # Execute serp_search task
        serp_task = TaskNode("serp_search", fetch_serp_results, brief_id, "example keyword")
        serp_results = await serp_task.execute()
        first_results["serp_search"] = serp_results
        
        # Execute keyword_extraction task
        keyword_task = TaskNode("keyword_extraction", extract_keywords, brief_id, content)
        keywords = await keyword_task.execute()
        first_results["keyword_extraction"] = keywords
        
        # Now add the dependent tasks with the actual results
        graph = TaskGraph(brief_id)  # Create a new graph for the second phase
        graph.add_task("competitor_analysis", analyze_competitors, brief_id, serp_results)
        graph.add_task("content_analysis", analyze_content, brief_id, content, keywords)
        
        # Execute the second set of tasks
        second_results = {}
        
        # Execute competitor_analysis task
        competitor_task = TaskNode("competitor_analysis", analyze_competitors, brief_id, serp_results)
        competitor_results = await competitor_task.execute()
        second_results["competitor_analysis"] = competitor_results
        
        # Execute content_analysis task
        content_task = TaskNode("content_analysis", analyze_content, brief_id, content, keywords)
        content_results = await content_task.execute()
        second_results["content_analysis"] = content_results
        
        # Finally, execute the final_report task with the actual results
        final_task = TaskNode("final_report", generate_brief_report, brief_id, competitor_results, content_results)
        final_result = await final_task.execute()
        
        # Combine all results
        results = {
            **first_results,
            **second_results,
            "final_report": final_result
        }
        
        end_time = time.time()
        logger.info(f"Task graph execution completed in {end_time - start_time:.2f} seconds")
        
        # Get the final report
        final_report = results.get("final_report")
        if final_report:
            logger.info(f"Final report: {final_report}")
        
        # Get graph status from Redis
        status = await graph.get_status(redis)
        logger.info(f"Graph status from Redis: {status['graph']}")
        
        return final_report
        
    finally:
        # Close Redis connection
        await redis.close()


# Example usage
async def main():
    """Main function to run the example."""
    try:
        report = await run_task_graph_example()
        print(f"Task graph example completed successfully!")
        print(f"Report recommendations: {report['recommendations']}")
    except Exception as e:
        logger.error(f"Task graph example failed: {str(e)}")


if __name__ == "__main__":
    asyncio.run(main())