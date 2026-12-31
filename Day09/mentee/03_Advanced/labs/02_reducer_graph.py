# 리스트 리듀서로 기존 trace 뒤에 새 항목을 누적 연결하기 위한 연산자
# - add : 두 리스트를 이어 붙여 이전 기록을 보존하는 병합 함수
from operator import add

# 상태 스키마와 리듀서 메타데이터의 정적 타입 명세용
# - Annotated : 필드에 병합 리듀서(add)를 함께 선언하는 타입 래퍼
# - TypedDict : 상태 딕셔너리 키별 자료형 정의용
from typing import Annotated, TypedDict

# LangGraph 상태 그래프 구성 및 경계 노드 참조용
# - END : 그래프 실행 종료 경계 상수
# - START : 그래프 실행 시작 경계 상수
# - StateGraph : 상태 스키마 기반 노드·엣지 조립 빌더
from langgraph.graph import END, START, StateGraph

"""trace 교체·중복 누적 결함 재현과 stream(updates/values) 기반 원인 추적 모듈"""


class ReplaceState(TypedDict):
    """리듀서 없이 리스트를 통째로 덮어쓰는 대조군 상태 스키마"""

    count: int
    trace: list[str]


class State(TypedDict):
    """정수는 교체하고 trace는 add 리듀서로 누적하는 정상 상태 스키마"""

    count: int
    trace: Annotated[list[str], add]


def node_a(state: dict) -> dict:
    """초기 카운트를 증가시키고 현재 노드 이름만 반환하는 선행 노드"""
    # 동일 입력 재실험 조건 보장을 위해 기존 state 수정 대신 변경분만 반환
    return {"count": state["count"] + 1, "trace": ["A"]}


def duplicated_b(state: dict) -> dict:
    """기존 trace를 다시 포함해 반환함으로써 중복 누적 결함을 재현하는 노드"""
    # add 리듀서가 기존 ["A"] 앞에 다시 붙어 ["A", "A", "B"]가 되는 문제 확인용
    return {"count": state["count"] + 1, "trace": state["trace"] + ["B"]}


def node_b(state: dict) -> dict:
    """새 기록만 반환해 정상적인 누적 병합을 수행하는 후행 노드"""
    # 중복 제거 필터 사용 시 정상 재시도 이력까지 유실되므로 반환값 자체를 교정
    return {"count": state["count"] + 1, "trace": ["B"]}


def build_graph(schema, second_node):
    """스키마와 B 노드 구현체만 교체해 동일 토폴로지에서 비교 실험하는 빌더"""
    # 노드 등록명을 "B"로 통일해 이벤트 키 구조는 유지하고 반환값 차이만 격리
    builder = StateGraph(schema)
    builder.add_node("A", node_a)
    builder.add_node("B", second_node)
    builder.add_edge(START, "A")
    builder.add_edge("A", "B")
    builder.add_edge("B", END)
    return builder.compile()


def inspect_run(graph, initial: State) -> tuple[list, list]:
    """단일 실행에서 노드별 반환값(updates)과 병합 후 상태(values)를 동시 수집"""
    # 두 번 나눠 실행할 때 발생할 수 있는 결과 불일치를 방지하기 위해 동시 스트리밍 사용
    updates, values = [], []
    for mode, payload in graph.stream(initial, stream_mode=["updates", "values"]):
        if mode == "updates":
            updates.append(payload)
        elif mode == "values":
            values.append(payload)
    return updates, values


def main() -> None:
    """교체·결함 재현·수정 후 세 그래프의 실행 결과와 요청 간 독립성 검증"""
    initial: State = {"count": 0, "trace": []}
    replaced = build_graph(ReplaceState, node_b)
    broken = build_graph(State, duplicated_b)
    fixed = build_graph(State, node_b)
    baseline = replaced.invoke(initial)
    broken_updates, broken_values = inspect_run(broken, initial)
    fixed_updates, fixed_values = inspect_run(fixed, initial)
    print("교체 결과", baseline)
    for name, changes, states in [
        ("결함 재현", broken_updates, broken_values),
        ("수정 후", fixed_updates, fixed_values),
    ]:
        print(name, "updates", changes)
        print(name, "values", states)

    assert baseline == {"count": 2, "trace": ["B"]}
    # 노드 반환값과 최종 누적 상태를 함께 대조해 입력 문제와 병합 결함 구분
    assert broken_updates[-1]["B"]["trace"] == ["A", "B"]
    assert fixed_updates[-1]["B"]["trace"] == ["B"]
    assert broken_values[-1] == {"count": 2, "trace": ["A", "A", "B"]}
    assert fixed_values[-1] == {"count": 2, "trace": ["A", "B"]}

    # 출발 상태에 기존 기록이 있어도 정상 누적 및 후속 요청 격리 여부 검증
    seeded = fixed.invoke({"count": 5, "trace": ["A"]})
    fresh = fixed.invoke(initial)
    assert seeded == {"count": 7, "trace": ["A", "A", "B"]}
    assert fresh == {"count": 2, "trace": ["A", "B"]}
    assert initial == {"count": 0, "trace": []}
    print("[PASS] 결함 재현, 정상 누적, 기존 기록 유지, 요청 간 독립성")


if __name__ == "__main__":
    main()

"""
설계 평가:
- ReplaceState·결함 노드·정상 노드를 동일 토폴로지에 주입해 리듀서 동작 차이를 명확히 대조
- stream_mode 다중 지정으로 단일 실행 내 updates와 values를 동시 관찰해 디버깅 재현성 확보
"""
