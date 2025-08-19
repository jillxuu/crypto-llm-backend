import re
from temporalio import activity
from models.data_models import ValidationResult


SUPPORTED_TICKERS = {"BTC", "ETH", "APT"}


@activity.defn
async def validate_ticker(ticker: str) -> ValidationResult:
    """
    Validates the input ticker symbol.
    
    Args:
        ticker: The cryptocurrency ticker symbol to validate
        
    Returns:
        ValidationResult with success status and validated ticker
    """
    try:
        if not ticker:
            return ValidationResult(
                success=False,
                error="Ticker is required",
                ticker=None
            )
        
        # Normalize ticker
        normalized_ticker = ticker.strip().upper()
        
        # Validate format
        if not re.match(r'^[A-Z]{2,5}$', normalized_ticker):
            return ValidationResult(
                success=False,
                error=f"Invalid ticker format: {ticker}. Must be 2-5 uppercase letters.",
                ticker=normalized_ticker
            )
        
        # Check if ticker is supported
        if normalized_ticker not in SUPPORTED_TICKERS:
            return ValidationResult(
                success=False,
                error=f"Unsupported ticker: {normalized_ticker}. Supported tickers: {', '.join(SUPPORTED_TICKERS)}",
                ticker=normalized_ticker
            )
        
        activity.logger.info(f"Successfully validated ticker: {normalized_ticker}")
        
        return ValidationResult(
            success=True,
            ticker=normalized_ticker,
            metadata={"original_ticker": ticker}
        )
        
    except Exception as e:
        activity.logger.error(f"Validation error: {str(e)}")
        return ValidationResult(
            success=False,
            error=f"Validation failed: {str(e)}",
            ticker=ticker
        )