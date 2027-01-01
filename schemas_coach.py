"""コーチ採点用の Pydantic スキーマ。"""

from __future__ import annotations
from pydantic import model_validator
from typing import Literal

from pydantic import BaseModel, Field

class ProfileResponse(BaseModel):
    profile_id: str

class Profile(BaseModel):
    profile_id: str | None = None
    industry_name: str = Field(min_length=1)
    job_title: str = Field(min_length=1)
    mode: Literal["motivation", "episode"] = "motivation"
    motivation_text: str = ""
    episode_text: str = ""

    @property
    def es_text(self) -> str:
        """選んだモードの ES 本文を返す。"""
        if self.mode == "episode":
            return self.episode_text
        return self.motivation_text   

    @model_validator(mode="before")
    @classmethod
    def accept_legacy_company_name(cls, data):
        """以前の保存データは company_name に入っているので、業界名として読む。"""
        if isinstance(data, dict) and not str(data.get("industry_name") or "").strip():
            legacy = str(data.get("company_name") or "").strip()
            if legacy:
                data = {**data, "industry_name": legacy}
        return data

    @model_validator(mode="after")
    def check_selected_text(self):
        """選んだモードの本文が空なら拒否する。"""
        if not self.es_text.split():
            raise ValueError("選んだモードのESを入力してください")
        return self    


class AnswerScore(BaseModel):
    """本質問1問分の、子項目・親項目・講評。"""
    sub_item_scores: dict[str, int]
    parent_scores: dict[str, float]
    sub_item_advice: dict[str, str] = Field(default_factory=dict)
    # 1問分の親項目の合計。満点は25点
    overall: float = Field(..., ge=0, le=25)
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
    status: str
    profile_id: str
    task_id: str

class QuestionResult(AnswerScore):
    """結果画面に出す、本質問1問分の採点。"""
    question: str
    has_followup: bool = False

class CompleteSessionResponse(BaseModel):
    summary: dict
    tasks: list[TaskResponse]
    parent_values: list[dict] = Field(default_factory=list)
    question_ids: list[str] = Field(default_factory=list)
    results: list[QuestionResult] = Field(default_factory=list)

class ClaimItem(BaseModel):
    text: str
    episode_id: str

class DecomposeOutput(BaseModel):
    claims: list[ClaimItem]

class ScoreRubricLLMOutput(BaseModel):
    """LLM が返す子項目の点と助言。親の点はコードが計算する。"""
    sub_item_scores: dict[str, int]
    sub_item_advice: dict[str, str] = Field(default_factory=dict)
    evidence: list[str] = Field(default_factory=list)
    micro_feedback: str = ""

class OverallReviewOutput(BaseModel):
    review: str
    tasks: list[str]

class VerifyJudgeOutput(BaseModel):
    unsupported_claim: bool
    contradiction: bool
