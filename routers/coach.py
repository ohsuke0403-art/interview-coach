from __future__ import annotations
from fastapi import APIRouter, HTTPException

from schemas_coach import ProfileResponse, SessionResponse, SubmitAnswerRequest, CompleteSessionResponse, TaskResponse, Profile
from time import perf_counter
import json
import uuid
from pathlib import Path
from graph.session import start_session, submit_answer, close_session
from datetime import datetime
DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

router = APIRouter(prefix="/coach")

@router.put("/profile", response_model=ProfileResponse)
def upsert_profile(body: Profile) -> ProfileResponse:
    profile_id = str(uuid.uuid4())
    profile_dir = DATA_DIR / "profiles"
    profile_dir.mkdir(parents=True, exist_ok=True)
    profile_path = profile_dir / f"{profile_id}.json"
    # Pydantic モデルの body を dict に変換してから profile_id を追加し、JSON で保存する
    profile_data = body.model_dump()
    profile_data["profile_id"] = profile_id
    profile_path.write_text(json.dumps(profile_data, ensure_ascii=False), encoding="utf-8")

    return ProfileResponse(profile_id=profile_id)

def load_profile(profile_id: str) -> dict:
    try:
        path = DATA_DIR / "profiles" / f"{profile_id}.json"
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="profile_idが存在しません")


@router.post("/sessions", response_model=SessionResponse)
def create_session(body: ProfileResponse) -> SessionResponse:
    profile = Profile.model_validate(load_profile(body.profile_id))
    session_id = str(uuid.uuid4())
    session_dir = DATA_DIR / "sessions"
    session_dir.mkdir(parents=True, exist_ok=True)
    session_path = session_dir / f"{session_id}.json"
    session = start_session(profile)
    session["profile"] = profile.model_dump()
    first = session["questions"][0]
    session_path.write_text(json.dumps(session, ensure_ascii=False), encoding="utf-8")
    return SessionResponse(
        session_id=session_id,
        question_id=first["question_id"],
        question=first["text"],
    )

def load_session(session_id: str) -> dict:
    try:
        path = DATA_DIR / "sessions" / f"{session_id}.json"
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="session_idが存在しません")

@router.post("/sessions/{session_id}/answers", response_model=SessionResponse)
def submit_answer_router(session_id: str, body: SubmitAnswerRequest) -> SessionResponse:
    session = load_session(session_id)
    current = session["questions"][session["index"]]
    if body.question_id != current["question_id"]:
        raise HTTPException(status_code=422, detail="question_IDが一致しません")
    try:
        session["profile"] = Profile.model_validate(session["profile"])
        t0 = perf_counter()
        result = submit_answer(session, body.answer)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e

    session["answers"][-1]["prompt_version"] = "score_rubric_vA"
    session["answers"][-1]["model_id"] = result.get("model_id", "mock")
    session["answers"][-1]["latency_ms"] = int((perf_counter() - t0) * 1000)
    session["answers"][-1]["loop_count"] = result.get("loop_count", 0)
    session["answers"][-1]["input_tokens"] = None
    session["answers"][-1]["output_tokens"] = None
    session["answers"][-1]["gold_scores"] = None
    session["answers"][-1]["gold_notes"] = None
    # 11月に子項目の人手ラベルを入れる欄。10月は空のまま。6軸採点は上の scores に残す。
    session["answers"][-1]["sub_item_scores"] = None
    session["profile"] = session["profile"].model_dump()
    session_path = DATA_DIR / "sessions" / f"{session_id}.json"
    session_path.write_text(json.dumps(session, ensure_ascii=False), encoding="utf-8")
    done = session["index"] >= len(session["questions"])
    if done:
        next_id = current["question_id"]
        next_text = current["text"]
    else:
        nxt = session["questions"][session["index"]]
        next_id = nxt["question_id"]
        next_text = nxt["text"]
    return SessionResponse(
        session_id=session_id,
        question_id=next_id,
        question=next_text,
        answer=body.answer,
        scores=result["draft_score"],
        done=done,
    )

@router.post("/sessions/{session_id}/complete", response_model=CompleteSessionResponse)
def complete_session(session_id: str) -> CompleteSessionResponse:
    session = load_session(session_id)
    if session["index"] < len(session["questions"]) - 1:
        raise HTTPException(status_code=409, detail="セッションが完了していません")
    profile_id = session["profile"]["profile_id"]
    session["profile"] = Profile.model_validate(session["profile"])
    summary, tasks = close_session(session, Profile.model_validate(session["profile"]), datetime.now().date())
    task_list = []
    for task in tasks:
        task_id = str(uuid.uuid4())
        task["task_id"] = task_id
        task["status"] = "pending"
        task["profile_id"] = profile_id
        task_list.append(task)
        task_dir = DATA_DIR / "tasks"
        task_dir.mkdir(parents=True, exist_ok=True)
        task_path = task_dir / f"{task_id}.json"
        task_path.write_text(json.dumps(task, ensure_ascii=False), encoding="utf-8")

    profile = load_profile(profile_id)
    profile["tasks"] = task_list
 
    profile_path = DATA_DIR / "profiles" / f"{profile_id}.json"
    profile_path.write_text(json.dumps(profile, ensure_ascii=False), encoding="utf-8")
    question_ids = [answer["question_id"] for answer in session["answers"]]
    return CompleteSessionResponse(
        summary=summary,
        tasks=task_list,
        axis_values=summary.get("axis_values", []),
        question_ids=question_ids,
    )

def load_task(task_id: str) -> dict:
    try:
        path = DATA_DIR / "tasks" / f"{task_id}.json"
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="task_idが存在しません")

@router.get("/profiles/{profile_id}/tasks" , response_model=list[TaskResponse])
def get_tasks(profile_id: str) -> list[TaskResponse]:
    profile = load_profile(profile_id)
    tasks = []
    for n in range(len(profile["tasks"])):
        task_id = profile["tasks"][n]["task_id"]
        task = load_task(task_id)
        tasks.append(TaskResponse(title=task["title"], estimated_minutes=task["estimated_minutes"], due_date=task["due_date"], status=task["status"], profile_id=profile_id, task_id=task_id))
    return tasks

@router.patch("/tasks/{task_id}", response_model=TaskResponse)
def update_task(task_id: str) -> TaskResponse:
    task = load_task(task_id)
    if task["status"] != "pending":
        raise HTTPException(status_code=422, detail="タスクの状態が不正です")
    task["status"] = "done"
    task_path = DATA_DIR / "tasks" / f"{task_id}.json"
    task_path.write_text(json.dumps(task, ensure_ascii=False), encoding="utf-8")
    return TaskResponse(title=task["title"], estimated_minutes=task["estimated_minutes"], due_date=task["due_date"], status=task["status"], profile_id=task["profile_id"], task_id=task_id)

