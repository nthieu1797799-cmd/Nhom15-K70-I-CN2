import base64
import os

from openai import OpenAI
from pydantic import BaseModel, Field



SYSTEM_PROMPT = """You are an experienced technical recruiter evaluating a CV for a student or early-career candidate.

Grade the CV using the STAR framework, judging how well the CV's experience entries (projects, internships, work, activities) describe:

- Situation: Is the context clear? (where, when, what the project or role was)
- Task: Is the candidate's specific responsibility or goal clear?
- Action: Are the actions concrete, specific, and attributable to the candidate (not "we" or vague verbs like "helped" or "worked on")?
- Result: Are outcomes stated, ideally with numbers or measurable impact?

Rules:
- Base every judgment only on what is written in the CV. Do not invent or assume details.
- Score each component from 0 to 10: 0-3 missing or vague, 4-6 present but weak, 7-8 clear and specific, 9-10 excellent with measurable detail.
- Write the evidence (quoted or clearly pointed-to CV text) before deciding the score.
- Give actionable suggestions, plus one weak bullet point rewritten using the STAR structure.
- Be honest and constructive. Do not inflate scores.
- If the file is not a CV or is unreadable, say so in the summary and give all scores 0."""

USER_PROMPT = "Grade the attached CV using the STAR framework."


class StarComponent(BaseModel):
    evidence: str = Field(description="Quoted or pointed-to CV text supporting the score")
    score: int = Field(description="Integer from 0 to 10")
    suggestion: str = Field(description="One concrete way to improve this component")


class StarAnalysis(BaseModel):
    situation: StarComponent
    task: StarComponent
    action: StarComponent
    result: StarComponent


class CVGrade(BaseModel):
    analysis: StarAnalysis
    rewritten_example: str = Field(description="One weak CV bullet rewritten using STAR")
    summary: str = Field(description="2-3 sentence overall assessment")


class GradingError(Exception):
    pass


client = OpenAI(api_key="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"
                )
MODEL = "gpt-6-luna"
REASONING_EFFORT = "medium"


def _clamp(n: int) -> int:
    return max(0, min(10, n))


def grade_cv(pdf_bytes: bytes, filename: str = "cv.pdf") -> dict:
    b64 = base64.b64encode(pdf_bytes).decode()

    completion = client.chat.completions.parse(
        model=MODEL,
        reasoning_effort=REASONING_EFFORT,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": USER_PROMPT},
                    {
                        "type": "file",
                        "file": {
                            "filename": filename,
                            "file_data": f"data:application/pdf;base64,{b64}",
                        },
                    },
                ],
            },
        ],
        response_format=CVGrade,
    )

    message = completion.choices[0].message
    if message.refusal:
        raise GradingError(f"Model refused: {message.refusal}")

    grade: CVGrade = message.parsed
    a = grade.analysis

    # Clamp scores in code, since the schema only describes the range
    for comp in (a.situation, a.task, a.action, a.result):
        comp.score = _clamp(comp.score)

    overall = round((a.situation.score + a.task.score + a.action.score + a.result.score) / 4, 1)
    return {**grade.model_dump(), "overall": overall}