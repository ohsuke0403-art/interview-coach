"""コーチ採点用の Pydantic スキーマ。"""

from __future__ import annotations
from pydantic import model_validator
from typing import Literal

from pydantic import BaseModel, Field

class Episode(BaseModel):
    id: str = "ep_main"
    es_text: str = Field(min_length=1)

class ProfileResponse(BaseModel):
    profile_id: str

class Profile(BaseModel):
    profile_id: str | None = None
    company_name: str = Field(min_length=1)
    job_title: str = Field(min_length=1)
    mode: Literal["motivation", "episode"] = "motivation"
    motivation_text: str = ""
    episode_text: str = ""
    weekly_minutes: int = 180
    interview_date: str | None = None

    @property
    def es_text(self) -> str:
        """選んだモードの ES 本文を返す。"""
        if self.mode == "episode":
            return self.episode_text
        return self.motivation_text   

    @model_validator(mode="after")
    def check_selected_text(self):
        """選んだモードの本文が空なら拒否する。"""
        if not self.es_text.split():
            raise ValueError("選んだモードのESを入力してください")
        return self    


class AxisScores(BaseModel):
    structure: int = Field(..., ge=0, le=5)
    specific: int = Field(..., ge=0, le=5)
    logic: int = Field(..., ge=0, le=5)
    job_fit: int = Field(..., ge=0, le=5)
    credibility: int = Field(..., ge=0, le=5)
    delivery: int = Field(..., ge=0, le=5)


class AnswerScore(BaseModel):
    scores: AxisScores
    overall: int = Field(..., ge=0, le=100)
    evidence: list[str] = Field(default_factory=list)
    risk_flags: list[str] = Field(default_factory=list)
    micro_feedback: str = ""


class SessionResponse(BaseModel):
    session_id: str
    question_id: str
    question: str
    answer: str | None = None
    scores: AnswerScore | None = None
    done: bool = False

class SubmitAnswerRequest(BaseModel):
    question_id: str
    answer: str

class TaskResponse(BaseModel):
    title: str
    estimated_minutes: int
    due_date: str
    status: str
    profile_id: str
    task_id: str

class CompleteSessionResponse(BaseModel):
    summary: dict
    tasks: list[TaskResponse]
    axis_values: list[dict]
    question_ids: list[str] = Field(default_factory=list)

class ClaimItem(BaseModel):
    text: str
    episode_id: str

class DecomposeOutput(BaseModel):
    claims: list[ClaimItem]

class ScoreRubricLLMOutput(BaseModel):
    structure: int = Field(..., ge=0, le=5)
    specific: int = Field(..., ge=0, le=5)
    logic: int = Field(..., ge=0, le=5)
    job_fit: int = Field(..., ge=0, le=5)
    credibility: int = Field(..., ge=0, le=5)
    delivery: int = Field(..., ge=0, le=5)
    evidence: list[str] = Field(default_factory=list)
    micro_feedback: str 

class VerifyJudgeOutput(BaseModel):
    unsupported_claim: bool
    contradiction: bool