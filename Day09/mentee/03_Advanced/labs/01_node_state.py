# 상태 딕셔너리 필드와 자료형의 정적 타입 명세용
# - TypedDict : 업무·입력·정제문·오류·응답 5개 필드의 스키마 계약 정의
from typing import TypedDict

"""사용자 요청 검증·정제·응답 생성을 불변 부분 갱신 방식으로 분리 처리하는 모듈"""


class State(TypedDict):
    """요청 원문과 검증·정제·최종 응답 결과를 분리 보관하는 상태 스키마"""

    # TODO 20261231-A-01-01 · 검증 가능한 State 설계
    # BEGIN 20261231-A-01-01
    task: str
    query: str
    clean: str
    error: str
    answer: str
    # END 20261231-A-01-01


def validate(task: object, query: object) -> str:
    """업무 허용 목록과 요청 문장 유효성을 순차 검사해 오류 코드 반환"""
    # TODO 20261231-A-01-02 · 업무 허용 목록 검사
    # 비문자열(리스트 등) 유입 시 in 연산 TypeError 방지를 위해 isinstance 선검사 수행
    # BEGIN 20261231-A-01-02
    if not isinstance(task, str) or task not in {"report", "power"}:
        return "unsupported_task"
    # END 20261231-A-01-02

    # TODO 20261231-A-01-03 · 문자열 자료형과 빈 요청 검사
    # None 등 strip() 호출 불가 객체의 AttributeError 방지를 위한 타입 가드
    # 공백만 존재하는 무의미한 요청 차단을 위해 트림 후 빈 값 판별
    # BEGIN 20261231-A-01-03
    if not isinstance(query, str):
        return "invalid_type"
    if not query.strip():
        return "empty_query"
    return ""
    # END 20261231-A-01-03


def normalize(state: State) -> dict:
    """상태 검증 결과에 따라 오류 코드와 정제 문장만 새 딕셔너리로 반환"""
    # TODO 20261231-A-01-04 · 검증 결과에 따라 정제 값 갱신
    # 검증 실패 시 잘못된 원문이 후속 처리로 전파되지 않도록 clean 초기화
    # BEGIN 20261231-A-01-04
    error = validate(state["task"], state["query"])
    clean = "" if error else state["query"].strip()
    return {"error": error, "clean": clean}
    # END 20261231-A-01-04


def answer(state: State) -> dict:
    """검증 오류 유무에 따라 실패 안내 또는 업무 접수 응답 생성"""
    # TODO 20261231-A-01-05 · 결과에 맞는 응답 구성
    # 오류 코드 존재 시 정상 접수 포맷 대신 오류 사유를 명시적으로 반환
    # BEGIN 20261231-A-01-05
    if state["error"]:
        return {"answer": "입력 오류: " + state["error"]}
    return {"answer": f"[{state['task']}] 접수: {state['clean']}"}
    # END 20261231-A-01-05


def run(task: str, query: str, expected_error: str) -> None:
    """부분 갱신 적용 전후의 원본 보존 여부와 단계별 상태 전이 결과 검증"""
    original: State = {
        "task": task,
        "query": query,
        "clean": "",
        "error": "",
        "answer": "",
    }
    # 갱신 단계에서 원본 딕셔너리 변이 여부를 검출하기 위한 스냅샷 확보
    before = original.copy()

    # TODO 20261231-A-01-06 · 부분 갱신 적용과 원문 보존
    # 원본 훼손 방지를 위해 딕셔너리 언패킹으로 단계별 새 상태 객체 생성
    # BEGIN 20261231-A-01-06
    update = normalize(original)
    prepared = {**original, **update}
    reply = answer(prepared)
    final = {**prepared, **reply}
    # END 20261231-A-01-06

    print("입력", before, "→ 갱신", update, reply, "→ 최종", final)
    expected_clean = "" if expected_error else query.strip()
    expected_answer = (
        "입력 오류: " + expected_error
        if expected_error
        else f"[{task}] 접수: {expected_clean}"
    )
    # 원본 불변성 및 부분 갱신·최종 병합 정합성 동시 검증
    assert original == before
    assert update == {"clean": expected_clean, "error": expected_error}
    assert prepared == {**before, **update}
    assert reply == {"answer": expected_answer}
    assert final == {**before, **update, **reply}


if __name__ == "__main__":
    # TypedDict 필드 구성과 str 자료형 계약 유지 여부 확인
    assert State.__annotations__ == dict.fromkeys(
        ("task", "query", "clean", "error", "answer"), str
    )
    run("report", "  보고서 조회 ", "")
    run("power", " 전력 예측 ", "")
    run("power", "   ", "empty_query")
    run("weather", "오늘 날씨", "unsupported_task")
    # 문자열 정상 경로만으로 드러나지 않는 타입 예외 방어 동작 검증
    assert validate("report", None) == "invalid_type"
    assert validate([], "전력 예측") == "unsupported_task"
    print("[PASS] 정상 요청, 빈 문장, 미지원 업무, 잘못된 자료형")

"""
설계 평가:
- 검증(validate)·정제(normalize)·응답(answer) 책임을 분리해 단위 테스트와 LangGraph 노드 이식이 용이
- 비문자열·공백 입력 방어와 {**원본, **변경값} 불변 갱신으로 부작용 없는 상태 전이 보장
"""
