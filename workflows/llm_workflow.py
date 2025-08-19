import asyncio
from datetime import datetime, timedelta
from typing import List
from temporalio import workflow
from temporalio.common import RetryPolicy

from models.data_models import (
    WorkflowRequest, LLMResult, ValidationResult, QuestionGenerationResult,
    SearchResult, FormattingResult, DeliveryResult
)


@workflow.defn
class CryptoNewsAnalysisWorkflow:
    @workflow.run
    async def run(self, request: WorkflowRequest) -> LLMResult:
        workflow_id = workflow.info().workflow_id
        start_time = datetime.utcnow()
        
        try:
            # Step 1: Validate ticker
            validation_result: ValidationResult = await workflow.execute_activity(
                "validate_ticker",
                request.ticker,
                start_to_close_timeout=timedelta(seconds=30),
                retry_policy=RetryPolicy(maximum_attempts=3)
            )
            
            if not validation_result.success:
                raise Exception(f"Validation failed: {validation_result.error}")
            
            # Step 2: Generate questions using ChatGPT
            question_generation_result: QuestionGenerationResult = await workflow.execute_activity(
                "generate_questions",
                request.ticker,
                start_to_close_timeout=timedelta(seconds=60),
                retry_policy=RetryPolicy(maximum_attempts=3)
            )
            
            if not question_generation_result.success or not question_generation_result.questions:
                raise Exception(f"Question generation failed: {question_generation_result.error}")
            
            questions = question_generation_result.questions
            
            # Step 3: Get answers using Perplexity (parallel execution)
            search_tasks = []
            for question in questions:
                search_task = workflow.execute_activity(
                    "search_perplexity",
                    question,
                    start_to_close_timeout=timedelta(seconds=120),
                    retry_policy=RetryPolicy(maximum_attempts=3)
                )
                search_tasks.append(search_task)
            
            search_results: List[SearchResult] = await asyncio.gather(*search_tasks)
            
            # Collect all answers
            all_answers = []
            for result in search_results:
                if result.success and result.answers:
                    all_answers.extend(result.answers)
            
            if not all_answers:
                raise Exception("No successful answers retrieved from Perplexity")
            
            # Step 4: Format results
            format_input = {
                "ticker": request.ticker,
                "questions": questions,
                "answers": all_answers,
                "metadata": request.metadata or {}
            }
            
            formatting_result: FormattingResult = await workflow.execute_activity(
                "format_results",
                format_input,
                start_to_close_timeout=timedelta(seconds=30),
                retry_policy=RetryPolicy(maximum_attempts=3)
            )
            
            if not formatting_result.success:
                raise Exception(f"Formatting failed: {formatting_result.error}")
            
            # Step 5: Deliver results
            delivery_input = {
                "config": request.delivery_config.dict(),
                "formatted_data": formatting_result.formatted_data,
                "workflow_id": workflow_id
            }
            
            delivery_result: DeliveryResult = await workflow.execute_activity(
                "deliver_results",
                delivery_input,
                start_to_close_timeout=timedelta(seconds=60),
                retry_policy=RetryPolicy(maximum_attempts=5)
            )
            
            if not delivery_result.success:
                workflow.logger.warning(f"Delivery failed but workflow continues: {delivery_result.error}")
            
            # Create final result
            end_time = datetime.utcnow()
            execution_time = (end_time - start_time).total_seconds()
            
            return LLMResult(
                ticker=request.ticker,
                questions=questions,
                answers=all_answers,
                summary=formatting_result.summary or "Analysis completed",
                timestamp=end_time,
                workflow_id=workflow_id,
                execution_time_seconds=execution_time,
                metadata={
                    "request_metadata": request.metadata,
                    "delivery_status": delivery_result.delivery_status if delivery_result.success else "failed"
                }
            )
            
        except Exception as e:
            workflow.logger.error(f"Workflow failed: {str(e)}")
            raise