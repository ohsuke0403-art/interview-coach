from __future__ import annotations
from fastapi import APIRouter, BackgroundTasks, HTTPException

from schemas_coach import ProfileResponse, SessionResponse, SubmitAnswerRequest, CompleteSessionResponse, TaskResponse, Profile
from time import perf_counter, sleep
import json
import threading
import uuid
from pathlib import Path
from graph.session import (
    close_session,
    question_results,
    score_ready_units,
    scored_answers,
    scoring_failed_ids,
    scoring_unfinished,
    start_session,
    submit_answer,
)

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

router = APIRouter(prefix="/coach")
# 同じセッションへの書き込みが重ならないようにする
_SESSION_LOCKS: dict[str, threading.Lock] = {}
_LOCKS_GUARD = threading.Lock()
_SCORE_WAIT_SECONDS = 180


def _session_lock(session_id: str) -> threading.Lock:
    """セッションごとの鍵を返す。"""
    with _LOCKS_GUARD:
        lock = _SESSION_LOCKS.get(session_id)
        if lock is None:
            lock = threading.Lock()
            _SESSION_LOCKS[session_id] = lock
        return lock


def _session_path(session_id: str) -> Path:
    return DATA_DIR / "sessions" / f"{session_id}.json"


def _write_session(session_id: str, session: dict) -> None:
    """セッションを JSON で保存する。"""
    path = _session_path(session_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(session, ensure_ascii=False), encoding="utf-8")


def _score_session_in_background(session_id: str) -> None:
    """回答の保存後に、採点できる本質問を採点する。"""
    lock = _session_lock(session_id)
    with lock:
        try:
            session = load_session(session_id)
        except HTTPException:
            return
        t0 = perf_counter()
        score_ready_units(session)
        elapsed = int((perf_counter() - t0) * 1000)
        for row in scored_answers(session):
            if "latency_ms" not in row:
                row["latency_ms"] = elapsed
        if isinstance(session.get("profile"), Profile):
            session["profile"] = session["profile"].model_dump()
        _write_session(session_id, session)


def _wait_until_scored(session_id: str) -> dict:
    """4問の採点が終わるまで待ち、終わったセッションを返す。"""
    deadline = perf_counter() + _SCORE_WAIT_SECONDS
    while True:
        with _session_lock(session_id):
            session = load_session(session_id)
            failed = scoring_failed_ids(session)
            if failed:
                errors = [
                    row.get("scoring_error") or row["question_id"]
                    for row in session["answers"]
                    if row.get("scoring_status") == "failed"
                ]
                raise HTTPException(
                    status_code=502,
                    detail="採点に失敗しました: " + " / ".join(errors),
                )
            if not scoring_unfinished(session) and len(scored_answers(session)) == 4:
                return session
            # 裏の採点がまだ始まっていないときも、ここで採点する
            if scoring_unfinished(session):
                t0 = perf_counter()
                score_ready_units(session)
                elapsed = int((perf_counter() - t0) * 1000)
                for row in scored_answers(session):
                    if "latency_ms" not in row:
                        row["latency_ms"] = elapsed
                if isinstance(session.get("profile"), Profile):
                    session["profile"] = session["profile"].model_dump()
                _write_session(session_id, session)
                failed = scoring_failed_ids(session)
                if failed:
                    raise HTTPException(status_code=502, detail="採点に失敗しました")
                if not scoring_unfinished(session) and len(scored_answers(session)) == 4:
                    return session
        if perf_counter() >= deadline:
            raise HTTPException(status_code=504, detail="採点が終わるまで待てませんでした")
        sleep(0.2)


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
    session = start_session(profile)
    session["profile"] = profile.model_dump()
    first = session["questions"][0]
    _write_session(session_id, session)
    return SessionResponse(
        session_id=session_id,
        question_id=first["question_id"],
        question=first["text"],
    )

def load_session(session_id: str) -> dict:
    try:
        path = _session_path(session_id)
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="session_idが存在しません")


@router.post("/sessions/{session_id}/answers", response_model=SessionResponse)
def submit_answer_router(
    session_id: str,
    body: SubmitAnswerRequest,
    background_tasks: BackgroundTasks,
) -> SessionResponse:
    with _session_lock(session_id):
        session = load_session(session_id)
        # 待ちきれずに同じ回答がもう一度届いたときは、保存済みとして今の質問を返す
        resent = any(row["question_id"] == body.question_id for row in session["answers"])
        if not resent:
            if session["index"] >= len(session["questions"]):
                raise HTTPException(status_code=409, detail="この面接はすでに終わっています")
            current = session["questions"][session["index"]]
            if body.question_id != current["question_id"]:
                raise HTTPException(status_code=422, detail="question_IDが一致しません")
            try:
                session["profile"] = Profile.model_validate(session["profile"])
                submit_answer(session, body.answer)
            except ValueError as e:
                raise HTTPException(status_code=422, detail=str(e)) from e

            session["profile"] = session["profile"].model_dump()
            _write_session(session_id, session)
        done = session["index"] >= len(session["questions"])
        shown = session["questions"][-1] if done else session["questions"][session["index"]]

    # 採点は応答のあとで進める。画面には点数を返さない
    background_tasks.add_task(_score_session_in_background, session_id)
    return SessionResponse(
        session_id=session_id,
        question_id=shown["question_id"],
        question=shown["text"],
        answer=body.answer,
        scores=None,
        done=done,
    )

@router.post("/sessions/{session_id}/complete", response_model=CompleteSessionResponse)
def complete_session(session_id: str) -> CompleteSessionResponse:
    session = load_session(session_id)
    # 最後の質問まで答えていなければ完了にしない
    if session["index"] < len(session["questions"]):
        raise HTTPException(status_code=409, detail="セッションが完了していません")
    session = _wait_until_scored(session_id)
    profile_id = session["profile"]["profile_id"]
    summary, tasks = close_session(session)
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
    question_ids = [answer["question_id"] for answer in scored_answers(session)]
    with _session_lock(session_id):
        session["summary"] = summary
        _write_session(session_id, session)
    return CompleteSessionResponse(
        summary=summary,
        tasks=task_list,
        parent_values=summary.get("parent_values", []),
        question_ids=question_ids,
        results=question_results(session),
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
        tasks.append(TaskResponse(title=task["title"], status=task["status"], profile_id=profile_id, task_id=task_id))
    return tasks

@router.patch("/tasks/{task_id}", response_model=TaskResponse)
def update_task(task_id: str) -> TaskResponse:
    task = load_task(task_id)
    if task["status"] != "pending":
        raise HTTPException(status_code=422, detail="タスクの状態が不正です")
    task["status"] = "done"
    task_path = DATA_DIR / "tasks" / f"{task_id}.json"
    task_path.write_text(json.dumps(task, ensure_ascii=False), encoding="utf-8")
    return TaskResponse(title=task["title"], status=task["status"], profile_id=task["profile_id"], task_id=task_id)
