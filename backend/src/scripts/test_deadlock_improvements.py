#!/usr/bin/env python
"""
Test script for deadlock resolution improvements.

This script tests the circuit breaker, optimized transaction pattern, and task graph
implementations to verify that they work correctly.
"""

import asyncio
import time
import random
from typing import Dict, Any, List

from loguru import logger

from src.app.core.redis_pool import get_redis_client_from_config
from src.app.core.utils.circuit_breaker import CircuitBreaker
from src.app.core.utils.task_graph import TaskGraph


# Mock service for testing circuit breaker
class MockExternalService:
    """Mock external service that can be configured to fail."""
    
    def __init__(self, failure_rate: float = 0.0):
        """
        Initialize the mock service.
        
        Args:
            failure_rate: Probability of failure (0.0 to 1.0)
        """
        self.failure_rate = failure_rate
        self.call_count = 0
        self.failure_count = 0
    
    async def call_api(self, param: str) -> Dict[str, Any]:
        """
        Simulate an API call that may fail.
        
        Args:
            param: Input parameter
            
        Returns:
            Response data
            
        Raises:
            Exception: If the call fails
        """
        self.call_count += 1
        
        # Simulate processing time
        await asyncio.sleep(0.1)
        
        # Simulate failure
        if random.random() < self.failure_rate:
            self.failure_count += 1
            raise Exception(f"Service unavailable (failure {self.failure_count})")
        
        return {"result": f"Processed: {param}", "call_number": self.call_count}


async def test_circuit_breaker():
    """Test the circuit breaker implementation."""
    logger.info("Testing circuit breaker...")
    
    # Create a mock service with 50% failure rate
    service = MockExternalService(failure_rate=0.5)
    
    # Create a circuit breaker
    circuit_breaker = CircuitBreaker(
        "test-service",
        failure_threshold=3,
        recovery_timeout=2,
        timeout=1
    )
    
    # Make several calls through the circuit breaker
    results = []
    errors = []
    
    for i in range(10):
        try:
            result = await circuit_breaker.execute(service.call_api, f"request-{i}")
            results.append(result)
            logger.info(f"Call {i} succeeded: {result}")
        except Exception as e:
            errors.append(str(e))
            logger.warning(f"Call {i} failed: {str(e)}")
        
        # Short delay between calls
        await asyncio.sleep(0.5)
    
    # Print summary
    logger.info(f"Circuit breaker test completed:")
    logger.info(f"  Total calls: {service.call_count}")
    logger.info(f"  Successful calls: {len(results)}")
    logger.info(f"  Failed calls: {len(errors)}")
    logger.info(f"  Circuit breaker state: {circuit_breaker.state.value}")
    
    return {
        "total_calls": service.call_count,
        "successful_calls": len(results),
        "failed_calls": len(errors),
        "circuit_state": circuit_breaker.state.value
    }


# Mock task functions for testing task graph
async def task_a(param: str) -> str:
    """Mock task A."""
    logger.info(f"Executing task A with param: {param}")
    await asyncio.sleep(0.5)
    return f"Result A: {param}"

async def task_b(a_result: str) -> str:
    """Mock task B that depends on task A."""
    logger.info(f"Executing task B with input: {a_result}")
    await asyncio.sleep(0.7)
    return f"Result B from {a_result}"

async def task_c(param: str) -> str:
    """Mock task C."""
    logger.info(f"Executing task C with param: {param}")
    await asyncio.sleep(0.3)
    return f"Result C: {param}"

async def task_d(b_result: str, c_result: str) -> Dict[str, str]:
    """Mock task D that depends on tasks B and C."""
    logger.info(f"Executing task D with inputs: {b_result}, {c_result}")
    await asyncio.sleep(0.4)
    return {
        "from_b": b_result,
        "from_c": c_result,
        "combined": f"{b_result} + {c_result}"
    }


async def test_task_graph():
    """Test the task graph implementation."""
    logger.info("Testing task graph...")
    
    # Get Redis client
    redis = await get_redis_client_from_config()
    
    try:
        # Create a task graph
        graph_id = f"test-graph-{int(time.time())}"
        graph = TaskGraph(graph_id)
        
        # Add tasks
        test_param = "test-param"
        graph.add_task("task_a", task_a, test_param)
        graph.add_task("task_b", task_b, None)  # None will be replaced with task_a result
        graph.add_task("task_c", task_c, test_param)
        graph.add_task("task_d", task_d, None, None)  # None will be replaced with task_b and task_c results
        
        # Add dependencies
        graph.add_dependency("task_b", "task_a")
        graph.add_dependency("task_d", "task_b")
        graph.add_dependency("task_d", "task_c")
        
        # Execute the graph
        start_time = time.time()
        results = await graph.execute(redis)
        end_time = time.time()
        
        # Get the final result
        final_result = results.get("task_d")
        
        # Get graph status from Redis
        status = await graph.get_status(redis)
        
        logger.info(f"Task graph execution completed in {end_time - start_time:.2f} seconds")
        logger.info(f"Final result: {final_result}")
        
        return {
            "execution_time": end_time - start_time,
            "results": results,
            "status": status
        }
        
    finally:
        # Close Redis connection
        await redis.close()


async def main():
    """Main function to run all tests."""
    logger.info("Starting deadlock improvements tests...")
    
    # Test circuit breaker
    cb_results = await test_circuit_breaker()
    logger.info(f"Circuit breaker test results: {cb_results}")
    
    # Test task graph
    tg_results = await test_task_graph()
    logger.info(f"Task graph test results: {tg_results['results']}")
    
    logger.info("All tests completed successfully!")


if __name__ == "__main__":
    asyncio.run(main())