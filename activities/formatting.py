from typing import Dict, Any, List
from temporalio import activity
from models.data_models import FormattingResult, QuestionAnswer
from services.formatter import result_formatter


@activity.defn
async def format_results(format_input: Dict[str, Any]) -> FormattingResult:
    """
    Format the analysis results for delivery.
    
    Args:
        format_input: Dictionary containing ticker, questions, answers, and metadata
        
    Returns:
        FormattingResult with formatted data and summary
    """
    try:
        ticker = format_input.get("ticker")
        questions = format_input.get("questions", [])
        answers_data = format_input.get("answers", [])
        metadata = format_input.get("metadata", {})
        
        if not ticker or not questions or not answers_data:
            return FormattingResult(
                success=False,
                error="Missing required formatting input: ticker, questions, or answers"
            )
        
        # Convert answer data to QuestionAnswer objects if needed
        if answers_data and isinstance(answers_data[0], dict):
            answers = [
                QuestionAnswer(
                    question=ans.get("question", ""),
                    answer=ans.get("answer", ""),
                    sources=ans.get("sources", [])
                )
                for ans in answers_data
            ]
        else:
            answers = answers_data
        
        activity.logger.info(f"Formatting results for {ticker} with {len(questions)} questions and {len(answers)} answers")
        
        # Format for different delivery types
        formatted_data = {
            "json": result_formatter.format_for_json(ticker, questions, answers, metadata),
            "email": result_formatter.format_for_email(ticker, questions, answers, metadata),
            "slack": result_formatter.format_for_slack(ticker, questions, answers, metadata),
            "webhook": result_formatter.format_for_webhook(ticker, questions, answers, metadata)
        }
        
        # Generate summary
        summary = result_formatter._generate_summary(ticker, answers)
        
        activity.logger.info(f"Successfully formatted results for {ticker}")
        
        return FormattingResult(
            success=True,
            formatted_data=formatted_data,
            summary=summary,
            metadata={
                "ticker": ticker,
                "questions_count": len(questions),
                "answers_count": len(answers)
            }
        )
        
    except Exception as e:
        activity.logger.error(f"Failed to format results: {str(e)}")
        return FormattingResult(
            success=False,
            error=f"Formatting failed: {str(e)}",
            formatted_data=None,
            summary=None
        )