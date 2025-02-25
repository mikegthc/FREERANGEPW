import asyncio
from arq.connections import RedisSettings, create_pool

async def test():
    redis = await create_pool(RedisSettings())
    print("Connected to Redis")
    
    # Check all keys
    keys = await redis.keys('*')
    print(f"Keys in Redis: {len(keys)}")
    
    # Check worker queues
    queues = await redis.keys('arq:queue:*')
    print(f"Worker queues: {queues}")
    
    # Check default queue type
    key_type = await redis.type('default')
    print(f"Default queue type: {key_type}")
    
    # Check if worker is registered
    workers = await redis.keys('arq:worker:*')
    print(f"Workers: {workers}")
    
    # Check job status
    job_keys = await redis.keys('arq:job:*')
    print(f"Job keys: {len(job_keys)}")
    
    # Try to enqueue a test job
    try:
        job = await redis.enqueue_job('test_job', _job_id='test_job_id')
        if job:
            print(f"✅ Successfully enqueued test job with ID: {job.job_id}")
        else:
            print("❌ Failed to enqueue test job - received None")
    except Exception as e:
        print(f"❌ Error enqueueing job: {str(e)}")
    
    # Clean up
    await redis.delete('arq:job:test_job_id')
    await redis.aclose()

if __name__ == "__main__":
    asyncio.run(test())
