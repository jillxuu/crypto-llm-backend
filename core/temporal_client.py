import asyncio
from temporalio.client import Client
from temporalio.worker import Worker
from temporalio.common import RetryPolicy
from datetime import timedelta

from .config import settings


class TemporalClient:
    def __init__(self):
        self.client = None
        
    async def connect(self):
        self.client = await Client.connect(
            settings.temporal_host,
            namespace=settings.temporal_namespace
        )
        
    async def get_client(self):
        if not self.client:
            await self.connect()
        return self.client
    
    async def start_workflow(self, workflow_class, workflow_id: str, args, **kwargs):
        client = await self.get_client()
        return await client.start_workflow(
            workflow_class.run,
            args,
            id=workflow_id,
            task_queue=settings.temporal_task_queue,
            execution_timeout=timedelta(seconds=settings.workflow_timeout),
            retry_policy=RetryPolicy(
                initial_interval=timedelta(seconds=1),
                maximum_interval=timedelta(seconds=60),
                maximum_attempts=3
            ),
            **kwargs
        )
    
    async def get_workflow_handle(self, workflow_id: str):
        client = await self.get_client()
        return client.get_workflow_handle(workflow_id)
    
    async def create_worker(self, workflows, activities):
        client = await self.get_client()
        return Worker(
            client,
            task_queue=settings.temporal_task_queue,
            workflows=workflows,
            activities=activities,
        )


temporal_client = TemporalClient()