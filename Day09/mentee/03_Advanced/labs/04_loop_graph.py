# 누적 이력(history)과 실행 경로(trace)를 기존 목록 뒤에 이어 붙이기 위한 리듀서
# - add : 두 리스트를 결합해 재시도 단계별 기록을 덮어쓰지 않고 보존
from operator import add

# 상태 스키마와 리듀서·리터럴 타입 선언용
# - Annotated : history·trace 필드에 add 리듀서를 결합하는 메타데이터 래퍼
# - Literal : 허용 업무명·상태·결과 값을 정해진 집합으로 제한
# - TypedDict : 상태 딕셔너리 키별 자료형 명세
from typing import Annotated, Literal, TypedDict

# 그래프 실행 단계 상한 초과 시 발생하는 런타임 예외 감지용
# - GraphRecursionError : recursion_limit 도달 시 강제 중단 여부를 판별하는 예외
from langgraph.errors import GraphRecursionError

# LangGraph 상태 그래프 구성 및 시작·종료 경계 상수 참조용
# - END : 그래프 실행 종료 경계 상수
# - START : 그래프 실행 시작 경계 상수
# - StateGraph : 상태 기반 노드·조건부 루프 조립 빌더
from langgraph.graph import END, START, StateGraph

"""업무별 재시도 상한(MAX_ATTEMPTS)과 그래프 단계 제한(recursion_limit) 대조 검증 모듈"""

MAX_ATTEMPTS = 2
STEP_LIMIT = 12
Task = Literal["power", "report"]
Outcome = Literal["ok", "temporary", "permanent"]
MockResponse = tuple[int, bool]


class State(TypedDict):
    """모의 응답 목록과 시도 횟수·최종 상태·누적 이력을 보관하는 상태 스키마"""

    task: Task
    outcomes: list[MockResponse]
    attempts: int
    status: Literal["pending", "ok", "temporary", "permanent"]
    history: Annotated[list[Outcome], add]
    trace: Annotated[list[str], add]
    answer: str


def classify_response(response: MockResponse) -> Outcome:
    """HTTP 상태 코드와 형식 검증 결과를 재시도 정책용 업무 상태로 변환"""
    # TODO 20261231-A-04-01 · 모의 응답을 업무 상태로 변환하기
    # 200이라도 형식 검증 실패 시 영구 오류로 분류해 불필요한 재호출 차단
    # BEGIN 20261231-A-04-01
    code, valid = response
    if code == 200 and valid:
        return "ok"
    if code == 503:
        return "temporary"
    return "permanent"
    # END 20261231-A-04-01


def execute(state: State) -> dict:
    """현재 시도 차수의 모의 응답을 판별하고 횟수·상태·누적 이력 갱신분 반환"""
    # TODO 20261231-A-04-02 · 시도별 모의 응답 읽기
    # 원본 목록 변경 방지 및 인덱스 초과 시 안전한 영구 오류 폴백 처리
    # BEGIN 20261231-A-04-02
    i = state["attempts"]
    responses = state["outcomes"]
    outcome: Outcome = (
        classify_response(responses[i]) if i < len(responses) else "permanent"
    )
    # END 20261231-A-04-02
    # TODO 20261231-A-04-03 · 마지막 결과와 누적 이력을 분리해 반환
    # 덮어쓰기 필드(attempts·status)와 리듀서 누적 필드(history·trace) 동시 갱신
    # BEGIN 20261231-A-04-03
    return {
        "attempts": i + 1,
        "status": outcome,
        "history": [outcome],
        "trace": ["execute"],
    }
    # END 20261231-A-04-03


def after_verify(state: State) -> Literal["retry", "finish"]:
    """업무 종류·오류 유형·최대 시도 횟수를 기준으로 재실행 또는 종료 분기 결정"""
    # TODO 20261231-A-04-04 · 업무별 반복 상한 적용하기
    # 그래프 단계 제한과 분리해 전력 업무 일시 오류만 상한 미만일 때 재시도 허용
    # BEGIN 20261231-A-04-04
    if (
        state["task"] == "power"
        and state["status"] == "temporary"
        and state["attempts"] < MAX_ATTEMPTS
    ):
        return "retry"
    return "finish"
    # END 20261231-A-04-04


def finish(state: State) -> dict:
    """최종 상태와 업무 유형에 맞춰 종료 원인을 구분하는 응답 문구 생성"""
    # TODO 20261231-A-04-05 · 종료 원인을 식별할 수 있는 응답 만들기
    # 보고서 재시도 금지와 전력 시도 상한 도달을 별도 문구로 분리 표기
    # BEGIN 20261231-A-04-05
    if state["status"] == "ok":
        answer = "성공"
    elif state["status"] == "permanent":
        answer = "영구 오류"
    elif state["task"] == "report":
        answer = "보고서 재시도 금지"
    else:
        answer = "시도 상한 도달"
    return {"answer": answer, "trace": ["finish"]}
    # END 20261231-A-04-05


def build_graph():
    """재시도 루프와 단일 종료 경로를 포함한 상태 그래프 조립 및 컴파일"""
    builder = StateGraph(State)
    builder.add_node("execute", execute)
    builder.add_node("finish", finish)
    # TODO 20261231-A-04-06 · 재실행 경로와 종료 경로 조립
    # 조건부 간선으로 execute 자기 루프 및 finish 종료 보장
    # BEGIN 20261231-A-04-06
    builder.add_edge(START, "execute")
    builder.add_conditional_edges(
        "execute", after_verify, {"retry": "execute", "finish": "finish"}
    )
    builder.add_edge("finish", END)
    return builder.compile()
    # END 20261231-A-04-06


def initial(task: Task, responses: list[MockResponse]) -> State:
    """요청 간 상태 오염 방지를 위해 복사된 입력과 초기 카운터로 새 상태 생성"""
    return {
        "task": task,
        "outcomes": responses.copy(),
        "attempts": 0,
        "status": "pending",
        "history": [],
        "trace": [],
        "answer": "",
    }


def check_result(result: State, expected: list[Outcome], answer: str):
    """시도 횟수 상한·결과 이력·최종 상태·실제 노드 실행 경로 일치 여부 검증"""
    count = result["attempts"]
    assert 1 <= count <= MAX_ATTEMPTS and count == len(expected), result
    assert result["history"] == expected, result
    assert result["status"] == expected[-1] and result["answer"] == answer, result
    # 카운터 값만 조작한 오류를 걸러내기 위해 trace 길이·순서까지 대조
    assert result["trace"] == ["execute"] * count + ["finish"], result


def show_runtime_limit(graph, state: State):
    """recursion_limit=1 설정으로 업무 상한과 별개의 런타임 중단 동작 확인"""
    # 업무 재시도 정책은 유지한 채 단계 제한만 축소해 예외 발생 경로 격리 검증
    try:
        graph.invoke(state, config={"recursion_limit": 1})
    except GraphRecursionError:
        return "단계 제한 감지"
    raise AssertionError(
        "여러 단계가 필요한 시나리오에서 GraphRecursionError가 발생해야 합니다."
    )


if __name__ == "__main__":
    graph = build_graph()
    ok = (200, True)
    busy = (503, False)
    invalid = (422, False)
    malformed = (200, False)
    cases = [
        ("power", [ok], ["ok"], "성공"),
        ("power", [busy, ok], ["temporary", "ok"], "성공"),
        ("power", [busy, busy, ok], ["temporary", "temporary"], "시도 상한 도달"),
        ("power", [invalid, ok], ["permanent"], "영구 오류"),
        ("report", [busy, ok], ["temporary"], "보고서 재시도 금지"),
        ("power", [malformed, ok], ["permanent"], "영구 오류"),
        ("power", [busy], ["temporary", "permanent"], "영구 오류"),
        ("report", [ok], ["ok"], "성공"),
    ]
    for task, responses, expected, answer in cases:
        result = graph.invoke(
            initial(task, responses), config={"recursion_limit": STEP_LIMIT}
        )
        print(
            task,
            responses,
            "→",
            result["answer"],
            "| 시도",
            result["attempts"],
            "|",
            result["history"],
            "|",
            result["trace"],
        )
        assert result["outcomes"] == responses
        check_result(result, expected, answer)

    # 동일 입력에서 recursion_limit만 바꿔 업무 상한과의 역할 차이 검증
    limit_result = show_runtime_limit(graph, initial("power", [busy, ok]))
    assert limit_result == "단계 제한 감지"
    print("recursion_limit=1 →", limit_result, "(의도된 GraphRecursionError)")
    result = graph.invoke(
        initial("power", [busy, ok]), config={"recursion_limit": STEP_LIMIT}
    )
    check_result(result, ["temporary", "ok"], "성공")
    print(
        f"recursion_limit={STEP_LIMIT} →", result["trace"], "| 시도", result["attempts"]
    )
    print("모의 시나리오 8개와 런타임 단계 제한 비교 완료")

"""
설계 평가:
- 업무 정책 상한(MAX_ATTEMPTS)과 그래프 런타임 방어선(recursion_limit)을 명확히 이원화
- 덮어쓰기 상태(attempts·status)와 누적 이력(history·trace)을 분리해 재시도 추적 및 오류 원인 식별성 확보
"""
