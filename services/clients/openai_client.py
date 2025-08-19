import asyncio
import hashlib
from typing import List, Optional
from openai import AsyncOpenAI
from temporalio import activity

from core.config import settings
from core.cache import CacheManager


class OpenAIClient:
    def __init__(self):
        self.client = AsyncOpenAI(api_key=settings.openai_api_key)
    
    async def generate_questions(self, ticker: str) -> List[str]:
        """
        Generate 3 relevant questions about a cryptocurrency ticker for analysis.
        
        Args:
            ticker: The cryptocurrency ticker symbol (BTC, ETH, APT)
            
        Returns:
            List of 3 questions for analysis
        """
        
        # Check cache first
        questions_hash = hashlib.sha256(f"questions_{ticker}".encode()).hexdigest()[:16]
        cached_result = await CacheManager.get_chatgpt_cache(ticker, questions_hash)
        
        if cached_result:
            activity.logger.info(f"Using cached questions for {ticker}")
            return cached_result['questions']
        
        # Define ticker-specific context
        ticker_context = {
            "BTC": "Bitcoin, the first and largest cryptocurrency by market cap",
            "ETH": "Ethereum, the leading smart contract platform",
            "APT": "Aptos, a new Layer 1 blockchain focused on scalability and safety"
        }
        
        context = ticker_context.get(ticker, f"{ticker} cryptocurrency")
        
        system_prompt = f"""You are a cryptocurrency analyst. Generate exactly 3 specific, analytical questions about {context} that would be useful for current market analysis and news research.

The questions should cover:
1. Recent market performance and price movements
2. Technical developments, partnerships, or ecosystem updates
3. Market sentiment, adoption trends, or regulatory developments

Make the questions specific, current, and suitable for research via news sources and market data."""

        user_prompt = f"Generate 3 analytical questions about {ticker} for current market analysis."
        
        try:
            response = await self.client.chat.completions.create(
                model="gpt-4",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=0.7,
                max_tokens=300
            )
            
            content = response.choices[0].message.content.strip()
            
            # Parse questions from response
            questions = self._parse_questions(content)
            
            if len(questions) != 3:
                raise ValueError(f"Expected 3 questions, got {len(questions)}")
            
            # Cache the result
            cache_data = {"questions": questions}
            await CacheManager.set_chatgpt_cache(ticker, questions_hash, cache_data)
            
            return questions
            
        except Exception as e:
            activity.logger.error(f"OpenAI API error: {str(e)}")
            raise
    
    def _parse_questions(self, content: str) -> List[str]:
        """Parse questions from GPT response."""
        lines = [line.strip() for line in content.split('\n') if line.strip()]
        questions = []
        
        for line in lines:
            # Remove numbering and clean up
            cleaned = line
            if line.startswith(('1.', '2.', '3.', '1)', '2)', '3)', '-')):
                cleaned = line[2:].strip()
            elif line.startswith(('• ', '* ')):
                cleaned = line[2:].strip()
            
            if cleaned and cleaned.endswith('?'):
                questions.append(cleaned)
            elif cleaned and not cleaned.endswith('?'):
                questions.append(cleaned + '?')
        
        return questions[:3]  # Ensure we only return 3 questions


openai_client = OpenAIClient()