from tube.clients.llm import CompanyDraft, InsightDraft
from tube.schemas import Company, Insight, OtherTopic, Quote, Risk, TranscriptLine

from .quote_finder import QuoteFinder
from .schemas import CheckedInsight


class InsightChecker:
    """Keeps from the LLM's answer only what a quote in the transcript supports: no source, no claim."""

    def check(self, insight_draft: InsightDraft, transcript: list[TranscriptLine]) -> CheckedInsight:
        """Look up every quote and drop what is left without one.

        :param insight_draft: the LLM's answer.
        :param transcript: caption lines of the same video.
        :returns: the checked result and the rejected quotes.
        """
        quote_finder = QuoteFinder(transcript)
        found: dict[str, Quote | None] = {}
        rejected_quotes: list[str] = []
        quotes = self._list_quotes(insight_draft)
        for text in quotes:
            found[text] = quote_finder.find(text)
            if found[text] is None:
                rejected_quotes.append(text)

        companies = [self._check_company(company_draft, found) for company_draft in insight_draft.companies]
        insight = Insight(
            companies=[company for company in companies if company.quotes],
            other_topics=[
                OtherTopic(quote=quote, topic=other_topic_draft.topic, summary=other_topic_draft.summary)
                for other_topic_draft in insight_draft.other_topics
                if (quote := found[other_topic_draft.quote])
            ],
            summary=insight_draft.summary,
            watch_score_reason=insight_draft.watch_score_reason,
            watch_score=insight_draft.watch_score,
        )
        return CheckedInsight(insight=insight, quotes_total=len(quotes), rejected_quotes=rejected_quotes)

    @staticmethod
    def _list_quotes(insight_draft: InsightDraft) -> list[str]:
        quotes: list[str] = []
        for company_draft in insight_draft.companies:
            quotes += company_draft.quotes
            quotes += [risk_draft.quote for risk_draft in company_draft.risks]
        return quotes + [other_topic_draft.quote for other_topic_draft in insight_draft.other_topics]

    @staticmethod
    def _check_company(company_draft: CompanyDraft, found: dict[str, Quote | None]) -> Company:
        return Company(
            **company_draft.model_dump(exclude={"quotes", "risks"}),
            quotes=[quote for text in company_draft.quotes if (quote := found[text])],
            risks=[
                Risk(quote=quote, text=risk_draft.text)
                for risk_draft in company_draft.risks
                if (quote := found[risk_draft.quote])
            ],
        )
