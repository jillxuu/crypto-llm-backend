from temporalio import activity
from models.data_models import QuestionGenerationResult
from services.clients.openai_client import openai_client


@activity.defn
async def generate_questions(ticker: str) -> QuestionGenerationResult:
    """
    Generate 3 analytical questions about a cryptocurrency using ChatGPT.
    
    Args:
        ticker: The cryptocurrency ticker symbol
        
    Returns:
        QuestionGenerationResult with list of questions
    """
    try:
        activity.logger.info(f"Generating questions for ticker: {ticker}")
        
        questions = await openai_client.generate_questions(ticker)
        
        if not questions or len(questions) != 3:
            return QuestionGenerationResult(
                success=False,
                error=f"Expected 3 questions, got {len(questions) if questions else 0}",
                questions=questions
            )
        
        activity.logger.info(f"Successfully generated {len(questions)} questions for {ticker}")
        
        return QuestionGenerationResult(
            success=True,
            questions=questions,
            metadata={
                "ticker": ticker,
                "question_count": len(questions)
            }
        )
        
    except Exception as e:
        activity.logger.error(f"Failed to generate questions for {ticker}: {str(e)}")
        return QuestionGenerationResult(
            success=False,
            error=f"Question generation failed: {str(e)}",
            questions=None
        )