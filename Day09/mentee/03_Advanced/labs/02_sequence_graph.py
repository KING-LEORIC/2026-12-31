# 상태 딕셔너리 필드와 자료형의 정적 타입 명세용
# - TypedDict : 업무·질문·정제문·오류·응답 5개 필드의 스키마 정의
from typing import TypedDict

# LangGraph 상태 그래프 조립 및 실행 경계 상수 참조용
# - END : 그래프 실행 종료 경계 상수
# - START : 그래프 실행 시작 경계 상수
# - StateGraph : 상태 기반 노드·엣지 구성 빌더
from langgraph.graph import END, START, StateGraph

"""요청 검증·정제·응답 함수를 분리 등록하고 그래프 토폴로지·재사용성을 검증하는 모듈"""


class State(TypedDict):
    """단일 요청의 입력과 검증·정제·응답 단계 결과를 보관하는 상태 스키마"""

    task: str
    query: str
    clean: str
    error: str
    answer: str


def validate(state: State) -> dict:
    """업무 허용 목록과 요청 문장 공백 여부를 검사해 오류 코드만 반환"""
    # TODO 20261231-A-02-01 · 업무와 요청 검증을 독립 Node로 분리
    # 허용 외 업무와 공백 요청을 순차 차단하고 error 키만 부분 반환
    # BEGIN 20261231-A-02-01
    if state["task"] not in ("report", "power"):
        return {"error": "unsupported_task"}
    if not state["query"].strip():
        return {"error": "empty_query"}
    return {"error": ""}
    # END 20261231-A-02-01


def normalize(state: State) -> dict:
    """검증 통과 요청에 한해 양끝 공백을 제거한 정제문을 반환"""
    # TODO 20261231-A-02-02 · 검증을 통과한 문장만 정리
    # 오류 존재 시 원문이 후속 단계로 넘어가지 않도록 clean을 빈 문자열로 초기화
    # BEGIN 20261231-A-02-02
    return {"clean": "" if state["error"] else state["query"].strip()}
    # END 20261231-A-02-02


def answer(state: State) -> dict:
    """검증 오류 유무에 따라 실패 안내 또는 업무 접수 문구 생성"""
    # TODO 20261231-A-02-03 · 업무별 응답 구성
    # 오류 사유를 우선 노출하고 정상 시에만 표준 접수 포맷 반환
    # BEGIN 20261231-A-02-03
    if state["error"]:
        return {"answer": "입력 오류: " + state["error"]}
    return {"answer": f"[{state['task']}] 접수: {state['clean']}"}
    # END 20261231-A-02-03


def build_graph():
    """독립 노드 함수 3개를 등록하고 직렬 간선으로 연결한 실행 그래프 생성"""
    builder = StateGraph(State)
    # TODO 20261231-A-02-04 · 독립 함수 세 개를 Graph에 등록
    # 호출 시점을 런타임에 맡기기 위해 함수 객체 자체를 등록
    # BEGIN 20261231-A-02-04
    builder.add_node("validate", validate)
    builder.add_node("normalize", normalize)
    builder.add_node("respond", answer)
    # END 20261231-A-02-04

    # TODO 20261231-A-02-05 · 고정 경로를 구성한 후 컴파일
    # START → validate → normalize → respond → END 직렬 경로 확정 후 컴파일 반환
    # BEGIN 20261231-A-02-05
    builder.add_edge(START, "validate")
    builder.add_edge("validate", "normalize")
    builder.add_edge("normalize", "respond")
    builder.add_edge("respond", END)
    return builder.compile()
    # END 20261231-A-02-05


def check_topology(graph) -> None:
    """컴파일된 그래프의 Mermaid 도식 출력 및 실제 간선 집합 일치 검증"""
    diagram = graph.get_graph()
    print(diagram.draw_mermaid())
    expected = {
        (START, "validate"),
        ("validate", "normalize"),
        ("normalize", "respond"),
        ("respond", END),
    }
    # TODO 20261231-A-02-06 · 그림과 실제 Edge 대조
    # 중복·누락 간선 차단을 위해 집합 동등성과 전체 간선 수 동시 검증
    # BEGIN 20261231-A-02-06
    actual = {(edge.source, edge.target) for edge in diagram.edges}
    assert actual == expected and len(diagram.edges) == len(expected), actual
    # END 20261231-A-02-06


def main() -> None:
    """토폴로지 검증 후 정상·실패 혼합 요청 4건으로 상태 격리와 수동 병합 일치 확인"""
    graph = build_graph()
    check_topology(graph)

    # 동일 그래프 재사용 시 직전 오류가 다음 요청에 잔류하는지 확인하는 테스트 시퀀스
    cases = [
        ("report", "  보고서 조회 ", "", "[report] 접수: 보고서 조회"),
        ("power", "  ", "empty_query", "입력 오류: empty_query"),
        ("weather", "오늘 날씨", "unsupported_task", "입력 오류: unsupported_task"),
        ("power", " 전력 예측", "", "[power] 접수: 전력 예측"),
    ]
    for task, text, error, expected_answer in cases:
        initial: State = {
            "task": task,
            "query": text,
            "clean": "",
            "answer": "",
            "error": "",
        }
        # 키별 교체 리듀서 기준 수동 병합 결과와 그래프 실행 결과 대조 검산
        manual = initial.copy()
        for node in (validate, normalize, answer):
            manual = {**manual, **node(manual)}
        output = graph.invoke(initial)
        assert output == manual
        print("입력", initial, "→ 최종", output)
        assert output == {
            "task": task,
            "query": text,
            "error": error,
            "clean": "" if error else text.strip(),
            "answer": expected_answer,
        }
    print("[PASS] Edge 4개와 독립 요청 4건의 처리 결과를 확인했습니다.")


if __name__ == "__main__":
    main()

"""
설계 평가:
- 비즈니스 로직(validate·normalize·answer)과 그래프 조립(build_graph)을 분리해 단위 검산과 재사용 용이
- draw_mermaid 및 Edge 집합 대조로 의도한 직렬 경로의 누락·중복 여부를 실행 전 정적 검증
"""
