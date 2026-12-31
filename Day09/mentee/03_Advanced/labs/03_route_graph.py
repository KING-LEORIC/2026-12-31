# 분류 제안 함수의 콜러블 시그니처 명시용
# - Callable : 입력 문자열을 받아 임의의 제안 객체를 반환하는 함수 타입 정의
from collections.abc import Callable

# 실행 경로 이력을 덮어쓰지 않고 이어 붙이기 위한 리듀서 연산자
# - add : 기존 trace 리스트 뒤에 새 노드명을 누적 결합
from operator import add

# 상태 스키마·리듀서·허용 업무 리터럴 타입 선언용
# - Annotated : trace 필드에 add 리듀서를 결합하는 메타데이터 래퍼
# - Literal : 허용 가능한 업무명 4종을 정적·동적 검증 대상으로 제한
# - TypedDict : 상태 딕셔너리 키별 자료형 명세
from typing import Annotated, Literal, TypedDict

# LangGraph 상태 그래프 구성 및 시작·종료 경계 상수 참조용
# - END : 그래프 실행 종료 지점 상수
# - START : 그래프 실행 시작 지점 상수
# - StateGraph : 상태 스키마 기반 노드·조건부 간선 조립 빌더
from langgraph.graph import END, START, StateGraph

# 런타임 스키마 검증 및 비정상 제안 차단용
# - BaseModel : 분류기 제안 객체의 필드·타입을 실행 시점에 검사하는 기반 클래스
# - ConfigDict : 추가 필드 유입 차단(extra="forbid") 등 모델 정책 설정
# - ValidationError : 스키마 불일치 시 발생하는 검증 예외
from pydantic import BaseModel, ConfigDict, ValidationError

"""분류기 제안의 스키마·의미 이중 검증과 단일 허용 경로 조건부 라우팅 모듈"""

Task = Literal["report", "power", "help", "unsupported"]
Proposer = Callable[[str], object]


class RouteDecision(BaseModel):
    """분류기가 반환해야 하는 최소 업무 제안 스키마"""

    # task 외 임의 필드 주입에 따른 의도치 않은 인자 전달 차단용
    model_config = ConfigDict(extra="forbid")
    task: Task


class State(TypedDict):
    """요청 원문과 검증된 업무·사유·응답·실행 경로 상태 스키마"""

    query: str
    task: Task
    reason: str
    answer: str
    trace: Annotated[list[str], add]


def local_policy(text: str) -> Task:
    """정제된 문장의 핵심 키워드로 허용 가능한 단일 업무 판별"""
    # TODO 20261231-A-03-01 · 문장으로 허용할 업무 결정하기
    # 두 업무가 동시에 언급된 복합 요청은 오실행 방지를 위해 우선 거절
    # BEGIN 20261231-A-03-01
    has_report = "보고서" in text
    has_power = "전력" in text
    if has_report and has_power:
        return "unsupported"
    if has_report:
        return "report"
    if has_power:
        return "power"
    if "안내" in text or "기능" in text:
        return "help"
    return "unsupported"
    # END 20261231-A-03-01


def propose_by_rule(text: str) -> dict:
    """규칙 기반 업무 판별 결과를 분류기 표준 응답 형식으로 래핑"""
    return {"task": local_policy(text)}


def validate_proposal(raw: object, allowed: Task) -> tuple[Task, str]:
    """분류 제안의 스키마 유효성과 정책 허용 업무 일치 여부를 순차 검증"""
    # TODO 20261231-A-03-02 · 스키마로 분류 결과 검증하기
    # 허용 외 task·추가 필드·비딕셔너리 등 구조 오류를 실행 전 즉시 차단
    # BEGIN 20261231-A-03-02
    try:
        candidate = RouteDecision.model_validate(raw).task
    except ValidationError:
        return "unsupported", "schema_error"
    # END 20261231-A-03-02

    # TODO 20261231-A-03-03 · 허용된 이름과 사용자 요청의 일치 여부 검사
    # 형식은 유효해도 사용자 의도와 다른 업무가 실행되지 않도록 교차 검증
    # BEGIN 20261231-A-03-03
    if candidate != allowed:
        return "unsupported", "mismatch"
    if candidate == "unsupported":
        return "unsupported", "unclear"
    return candidate, "accepted"
    # END 20261231-A-03-03


def choose(state: State) -> Task:
    """검증을 마친 상태의 task 값을 다음 분기 경로 이름으로 반환"""
    return state["task"]


def make_handler(name: Task, message: str):
    """노드별 고유 등록명과 고정 응답 메시지를 클로저로 보관하는 핸들러 팩토리"""

    def handle(state: State) -> dict:
        """할당된 업무 응답을 반환하고 자신의 노드 이름을 trace에 누적"""
        # 호출마다 별도 클로저가 생성되므로 루프 종료 후에도 각 노드의 등록명 보존
        return {"answer": message, "trace": [name]}

    return handle


def build_graph(propose: Proposer = propose_by_rule):
    """분류 제안 함수를 주입받아 검증·분기 실행 그래프를 조립 및 컴파일"""

    def classify(state: State) -> dict:
        """정제 문장으로 제안·허용 업무를 대조하고 검증 결과만 상태에 기록"""
        # TODO 20261231-A-03-04 · 제안자와 검증 함수를 분류 노드에 연결하기
        # 원본 제안 저장을 배제해 검증되지 않은 값이 후속 노드로 전파되는 일 방지
        # BEGIN 20261231-A-03-04
        text = state["query"].strip()
        raw = propose(text)
        task, reason = validate_proposal(raw, local_policy(text))
        return {"task": task, "reason": reason, "trace": ["classify"]}
        # END 20261231-A-03-04

    messages: dict[Task, str] = {
        "report": "[모의] 보고서 조회",
        "power": "[모의] 전력 예측",
        "help": "보고서 조회와 전력 예측을 지원합니다.",
        "unsupported": "지원하는 업무를 한 번에 하나씩 요청하세요.",
    }
    builder = StateGraph(State)
    builder.add_node("classify", classify)
    builder.add_edge(START, "classify")
    # TODO 20261231-A-03-05 · 네 업무 노드 생성 및 종료 연결
    # 거절 안내(unsupported)를 포함한 허용 업무 4종 노드를 등록하고 종료 경로 연결
    # BEGIN 20261231-A-03-05
    for name, message in messages.items():
        builder.add_node(name, make_handler(name, message))
        builder.add_edge(name, END)
    # END 20261231-A-03-05
    # TODO 20261231-A-03-06 · 허용 목록으로 조건부 간선 구성
    # 고정 간선 없이 허용된 경로 매핑으로만 분기해 미승인 노드 진입 차단
    # BEGIN 20261231-A-03-06
    builder.add_conditional_edges("classify", choose, {name: name for name in messages})
    # END 20261231-A-03-06
    return builder.compile()


def check(graph, query: str, expected: Task, reason: str):
    """요청 실행 후 분류 결과·사유·정확한 단일 실행 경로·응답 공백 여부 검증"""
    result = graph.invoke(
        {"query": query, "task": "unsupported", "trace": [], "reason": "", "answer": ""}
    )
    print(repr(query), "→", result["task"], "|", result["reason"], "|", result["trace"])
    assert result["task"] == expected, query
    assert result["reason"] == reason, query
    # 복수 노드 중복 실행을 놓치지 않기 위해 포함 여부가 아닌 전체 리스트 일치 검사
    assert result["trace"] == ["classify", expected], query
    assert result["answer"].strip(), query


if __name__ == "__main__":
    graph = build_graph()
    for query, expected, reason in [
        ("보고서 조회", "report", "accepted"),
        ("전력 예측", "power", "accepted"),
        ("기능 안내", "help", "accepted"),
        ("보고서 조회와 전력 예측", "unsupported", "unclear"),
        ("오늘 날씨", "unsupported", "unclear"),
    ]:
        check(graph, query, expected, reason)

    print("제안자 교체 실험 · 구조 오류와 업무 불일치를 구분합니다.")
    for raw, reason in [
        ({"task": "weather"}, "schema_error"),
        ({"task": "power", "extra": 1}, "schema_error"),
        ({}, "schema_error"),
        ("power", "schema_error"),
        ({"task": "report"}, "mismatch"),
    ]:
        # 루프 지연 바인딩 방지를 위해 기본 인수로 각 테스트 케이스의 모의 응답 고정
        graph = build_graph(lambda text, fixture=raw: fixture)
        check(graph, "전력 예측", "unsupported", reason)
    print("공통 요청 5개와 비정상 제안 5개 검증 완료")

"""
설계 평가:
- Pydantic 스키마 검증(구조)과 local_policy 대조(의미)를 2단계로 분리해 오분류·임의 필드 주입 차단
- 제안자(propose) 의존성 주입과 핸들러 팩토리로 그래프 토폴로지 변경 없이 비정상 제안 재현·테스트 용이
"""
