from temporalio import activity
from models.data_models import SearchResult
from services.clients.perplexity_client import perplexity_client


@activity.defn
async def search_perplexity(question: str) -> SearchResult:
    """
    Search for an answer to a question using Perplexity AI.
    
    Args:
        question: The question to search for
        
    Returns:
        SearchResult with the answer and sources
    """
    try:
        activity.logger.info(f"Searching Perplexity for question: {question[:50]}...")
        
        answer = await perplexity_client.search_question(question)
        
        if not answer.answer:
            return SearchResult(
                success=False,
                error="No answer received from Perplexity",
                answers=None
            )
        
        activity.logger.info(f"Successfully got answer from Perplexity for question: {question[:50]}...")
        
        return SearchResult(
            success=True,
            answers=[answer],
            metadata={
                "question": question,
                "sources_count": len(answer.sources) if answer.sources else 0
            }
        )
        
    except Exception as e:
        activity.logger.error(f"Failed to search Perplexity for question '{question[:50]}...': {str(e)}")
        return SearchResult(
            success=False,
            error=f"Perplexity search failed: {str(e)}",
            answers=None
        )