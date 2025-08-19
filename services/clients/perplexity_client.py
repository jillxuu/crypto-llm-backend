import aiohttp
import asyncio
from typing import List, Optional
from temporalio import activity

from core.config import settings
from core.cache import CacheManager
from models.data_models import QuestionAnswer


class PerplexityClient:
    def __init__(self):
        self.api_key = settings.perplexity_api_key
        self.base_url = "https://api.perplexity.ai"
        
    async def search_question(self, question: str) -> QuestionAnswer:
        """
        Search for an answer to a question using Perplexity AI.
        
        Args:
            question: The question to search for
            
        Returns:
            QuestionAnswer with the question, answer, and sources
        """
        
        # Check cache first
        cached_result = await CacheManager.get_perplexity_cache(question)
        if cached_result:
            activity.logger.info(f"Using cached answer for question: {question[:50]}...")
            return QuestionAnswer(
                question=question,
                answer=cached_result['answer'],
                sources=cached_result.get('sources', [])
            )
        
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        
        payload = {
            "model": "llama-3.1-sonar-small-128k-online",
            "messages": [
                {
                    "role": "system",
                    "content": "You are a helpful assistant that provides accurate, up-to-date information about cryptocurrency markets, technology, and news. Please provide concise but comprehensive answers with relevant sources."
                },
                {
                    "role": "user", 
                    "content": question
                }
            ],
            "max_tokens": 1000,
            "temperature": 0.2,
            "top_p": 0.9,
            "return_citations": True,
            "search_domain_filter": ["coindesk.com", "cointelegraph.com", "decrypt.co", "theblock.co", "coinmarketcap.com"],
            "return_images": False,
            "return_related_questions": False,
            "search_recency_filter": "month",
            "top_k": 0,
            "stream": False,
            "presence_penalty": 0,
            "frequency_penalty": 1
        }
        
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=120)) as session:
                async with session.post(
                    f"{self.base_url}/chat/completions",
                    headers=headers,
                    json=payload
                ) as response:
                    
                    if response.status != 200:
                        error_text = await response.text()
                        raise Exception(f"Perplexity API error {response.status}: {error_text}")
                    
                    data = await response.json()
                    
                    if not data.get("choices") or not data["choices"][0].get("message"):
                        raise Exception("Invalid response format from Perplexity API")
                    
                    answer_content = data["choices"][0]["message"]["content"]
                    
                    # Extract sources from citations if available
                    sources = self._extract_sources(data)
                    
                    result = QuestionAnswer(
                        question=question,
                        answer=answer_content,
                        sources=sources
                    )
                    
                    # Cache the result
                    cache_data = {
                        "answer": answer_content,
                        "sources": sources
                    }
                    await CacheManager.set_perplexity_cache(question, cache_data)
                    
                    return result
                    
        except Exception as e:
            activity.logger.error(f"Perplexity API error for question '{question[:50]}...': {str(e)}")
            raise
    
    def _extract_sources(self, response_data: dict) -> List[str]:
        """Extract source URLs from Perplexity response."""
        sources = []
        
        # Check for citations in the response
        if "citations" in response_data:
            for citation in response_data["citations"]:
                if isinstance(citation, str):
                    sources.append(citation)
                elif isinstance(citation, dict) and "url" in citation:
                    sources.append(citation["url"])
        
        # Also check in the message content for any URLs
        message_content = response_data.get("choices", [{}])[0].get("message", {}).get("content", "")
        if message_content:
            import re
            url_pattern = r'http[s]?://(?:[a-zA-Z]|[0-9]|[$-_@.&+]|[!*\\(\\),]|(?:%[0-9a-fA-F][0-9a-fA-F]))+'
            found_urls = re.findall(url_pattern, message_content)
            sources.extend(found_urls)
        
        # Remove duplicates while preserving order
        unique_sources = []
        for source in sources:
            if source not in unique_sources:
                unique_sources.append(source)
        
        return unique_sources[:5]  # Limit to 5 sources


perplexity_client = PerplexityClient()