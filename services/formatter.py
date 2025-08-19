from datetime import datetime
from typing import Dict, List, Any
from models.data_models import QuestionAnswer


class ResultFormatter:
    @staticmethod
    def format_for_json(ticker: str, questions: List[str], answers: List[QuestionAnswer], metadata: Dict[str, Any] = None) -> Dict[str, Any]:
        """Format results as JSON structure."""
        return {
            "ticker": ticker,
            "analysis": {
                "questions": questions,
                "qa_pairs": [
                    {
                        "question": qa.question,
                        "answer": qa.answer,
                        "sources": qa.sources or []
                    }
                    for qa in answers
                ],
                "summary": ResultFormatter._generate_summary(ticker, answers),
                "timestamp": datetime.utcnow().isoformat()
            },
            "metadata": metadata or {}
        }
    
    @staticmethod
    def format_for_email(ticker: str, questions: List[str], answers: List[QuestionAnswer], metadata: Dict[str, Any] = None) -> Dict[str, str]:
        """Format results for email delivery."""
        
        # Create HTML content
        html_content = f"""
        <html>
        <head><title>Crypto Analysis Report - {ticker}</title></head>
        <body>
            <h1>Cryptocurrency Analysis Report: {ticker}</h1>
            <p><strong>Generated:</strong> {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S UTC')}</p>
            
            <h2>Analysis Summary</h2>
            <p>{ResultFormatter._generate_summary(ticker, answers)}</p>
            
            <h2>Detailed Q&A</h2>
        """
        
        for i, qa in enumerate(answers, 1):
            html_content += f"""
            <div style="margin-bottom: 30px; border-bottom: 1px solid #eee; padding-bottom: 20px;">
                <h3>Question {i}</h3>
                <p><strong>Q:</strong> {qa.question}</p>
                <p><strong>A:</strong> {qa.answer}</p>
                {f'<p><strong>Sources:</strong> {", ".join(qa.sources)}</p>' if qa.sources else ''}
            </div>
            """
        
        html_content += """
        </body>
        </html>
        """
        
        # Create plain text version
        text_content = f"""
Cryptocurrency Analysis Report: {ticker}
Generated: {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S UTC')}

ANALYSIS SUMMARY
{ResultFormatter._generate_summary(ticker, answers)}

DETAILED Q&A
"""
        
        for i, qa in enumerate(answers, 1):
            text_content += f"""
Question {i}: {qa.question}
Answer: {qa.answer}
{f'Sources: {", ".join(qa.sources)}' if qa.sources else ''}

"""
        
        return {
            "subject": f"Crypto Analysis Report - {ticker} - {datetime.utcnow().strftime('%Y-%m-%d')}",
            "html": html_content,
            "text": text_content
        }
    
    @staticmethod
    def format_for_slack(ticker: str, questions: List[str], answers: List[QuestionAnswer], metadata: Dict[str, Any] = None) -> Dict[str, Any]:
        """Format results for Slack delivery."""
        
        # Create main message block
        blocks = [
            {
                "type": "header",
                "text": {
                    "type": "plain_text",
                    "text": f"📈 Crypto Analysis: {ticker}"
                }
            },
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"*Summary:* {ResultFormatter._generate_summary(ticker, answers)}"
                }
            },
            {
                "type": "divider"
            }
        ]
        
        # Add Q&A sections
        for i, qa in enumerate(answers, 1):
            blocks.extend([
                {
                    "type": "section",
                    "text": {
                        "type": "mrkdwn",
                        "text": f"*Q{i}:* {qa.question}\n*A{i}:* {qa.answer[:500]}{'...' if len(qa.answer) > 500 else ''}"
                    }
                }
            ])
            
            if qa.sources:
                source_text = " | ".join([f"<{source}|Source {j+1}>" for j, source in enumerate(qa.sources[:3])])
                blocks.append({
                    "type": "context",
                    "elements": [
                        {
                            "type": "mrkdwn",
                            "text": f"Sources: {source_text}"
                        }
                    ]
                })
            
            if i < len(answers):
                blocks.append({"type": "divider"})
        
        # Add footer
        blocks.append({
            "type": "context",
            "elements": [
                {
                    "type": "mrkdwn",
                    "text": f"Generated on {datetime.utcnow().strftime('%Y-%m-%d at %H:%M UTC')}"
                }
            ]
        })
        
        return {
            "blocks": blocks,
            "text": f"Crypto Analysis Report for {ticker}"
        }
    
    @staticmethod
    def format_for_webhook(ticker: str, questions: List[str], answers: List[QuestionAnswer], metadata: Dict[str, Any] = None) -> Dict[str, Any]:
        """Format results for webhook delivery (same as JSON but with additional metadata)."""
        base_format = ResultFormatter.format_for_json(ticker, questions, answers, metadata)
        base_format["delivery_info"] = {
            "type": "webhook",
            "timestamp": datetime.utcnow().isoformat(),
            "version": "1.0"
        }
        return base_format
    
    @staticmethod
    def _generate_summary(ticker: str, answers: List[QuestionAnswer]) -> str:
        """Generate a brief summary of the analysis."""
        if not answers:
            return f"No analysis available for {ticker}."
        
        summary_parts = []
        
        # Try to extract key insights from answers
        for qa in answers:
            answer_preview = qa.answer[:100].strip()
            if answer_preview:
                summary_parts.append(answer_preview)
        
        if summary_parts:
            combined = " | ".join(summary_parts)
            if len(combined) > 300:
                combined = combined[:297] + "..."
            return f"Analysis of {ticker}: {combined}"
        else:
            return f"Completed analysis of {ticker} with {len(answers)} insights."


result_formatter = ResultFormatter()