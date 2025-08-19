import asyncio
import signal
import sys
from contextlib import asynccontextmanager

from core.temporal_client import temporal_client
from core.database import create_tables
from core.cache import cache
from core.logging import configure_logging

# Import workflow
from workflows.llm_workflow import CryptoNewsAnalysisWorkflow

# Import activities
from activities.validation import validate_ticker
from activities.chatgpt import generate_questions
from activities.perplexity import search_perplexity
from activities.formatting import format_results
from activities.delivery import deliver_results


class WorkerService:
    def __init__(self):
        self.worker = None
        self.running = False
        
    async def start(self):
        """Start the Temporal worker service."""
        configure_logging()
        
        print("🚀 Starting Crypto LLM Backend Worker...")
        
        try:
            # Initialize database
            print("📊 Initializing database...")
            create_tables()
            
            # Test cache connection
            print("🗄️ Testing cache connection...")
            await cache.set("health_check", {"status": "ok"}, 60)
            cached_health = await cache.get("health_check")
            if cached_health:
                print("✅ Cache connection successful")
            else:
                print("⚠️ Cache connection failed, continuing without cache")
            
            # Create Temporal worker
            print("⚡ Creating Temporal worker...")
            self.worker = await temporal_client.create_worker(
                workflows=[CryptoNewsAnalysisWorkflow],
                activities=[
                    validate_ticker,
                    generate_questions,
                    search_perplexity,
                    format_results,
                    deliver_results
                ]
            )
            
            print("🎯 Worker created successfully")
            print("📋 Registered workflows: CryptoNewsAnalysisWorkflow")
            print("🎪 Registered activities: validate_ticker, generate_questions, search_perplexity, format_results, deliver_results")
            print("🌐 Task queue: crypto-news-analysis")
            
            # Start worker
            print("🏃 Starting worker...")
            self.running = True
            await self.worker.run()
            
        except KeyboardInterrupt:
            print("🛑 Received interrupt signal")
        except Exception as e:
            print(f"❌ Worker failed to start: {str(e)}")
            raise
        finally:
            await self.shutdown()
    
    async def shutdown(self):
        """Gracefully shutdown the worker."""
        if self.running:
            print("🔄 Shutting down worker...")
            self.running = False
            
        # Close cache connection
        try:
            await cache.close()
            print("✅ Cache connection closed")
        except Exception as e:
            print(f"⚠️ Error closing cache: {str(e)}")
        
        print("👋 Worker shutdown complete")


async def main():
    """Main entry point for the worker service."""
    worker_service = WorkerService()
    
    # Set up signal handlers for graceful shutdown
    def signal_handler(signum, frame):
        print(f"🚨 Received signal {signum}")
        # Create a task to shutdown gracefully
        asyncio.create_task(worker_service.shutdown())
    
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    try:
        await worker_service.start()
    except Exception as e:
        print(f"💥 Fatal error: {str(e)}")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())