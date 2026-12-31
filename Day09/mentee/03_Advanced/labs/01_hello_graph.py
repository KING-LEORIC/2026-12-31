# 실행 중인 Python 인터프리터 버전 및 실행 경로 조회용
import sys

# 설치된 패키지 버전과 실제 로드 경로 확인용
# - distribution : 패키지 메타데이터 객체 반환 및 설치 위치 추적
from importlib.metadata import distribution

# 상태 딕셔너리 구조의 정적 타입 명시용
# - TypedDict : 키별 자료형을 정의해 편집기 자동완성 및 타입 검사 지원
from typing import TypedDict

# LangGraph 상태 기반 워크플로우 구성용
# - END : 그래프 실행 종료 지점을 나타내는 가상 경계 상수
# - START : 그래프 실행 시작 지점을 나타내는 가상 경계 상수
# - StateGraph : 상태 스키마를 기준으로 노드와 엣지를 조립하는 빌더 클래스
from langgraph.graph import END, START, StateGraph

"""Python·LangGraph 환경 검증 및 START → echo → END 최소 그래프 실행 흐름 확인 모듈"""

QUERY = "안녕하세요"


class State(TypedDict):
    """그래프 노드 간 전달되는 입력 원문과 응답 결과 상태 스키마"""

    query: str
    answer: str


def echo(state: State) -> dict:
    """외부 의존성 없이 입력 원문을 그대로 응답 필드에 복사하는 최소 검증 노드"""
    # 원본 query 유지 책임은 그래프에 두고 변경 대상인 answer 키만 부분 반환
    return {"answer": state["query"]}


def main() -> None:
    """실행 환경 경로 출력 후 최소 상태 그래프 조립·실행·결과 일치 검증 수행"""
    # pip show langgraph의 Location과 실제 임포트 경로 일치 여부 대조용
    package = distribution("langgraph")
    print("Python", sys.version.split()[0], sys.executable)
    print("LangGraph", package.version, package.locate_file(""))

    # 함수 호출 결과 대신 함수 객체 자체를 등록해 실행 시점까지 지연 호출 보장
    builder = StateGraph(State)
    builder.add_node("echo", echo)

    # 시작·종료 경계와 등록된 노드 문자열 이름을 연결해 단일 실행 경로 정의
    builder.add_edge(START, "echo")
    builder.add_edge("echo", END)

    # 실행 가능한 그래프 컴파일 후 초기 상태를 주입해 단일 요청 처리
    graph = builder.compile()
    initial: State = {"query": QUERY, "answer": ""}
    result = graph.invoke(initial)

    print("입력", initial)
    print("출력", result)
    # 입력 원문 보존과 응답 반영 여부 동시 검증
    assert result == {"query": QUERY, "answer": QUERY}, "입력과 응답을 비교하세요."
    print("[PASS] START → echo → END")


if __name__ == "__main__":
    main()

"""
설계 평가:
- 네트워크·LLM·GPU 의존성을 배제해 환경 설정과 상태 그래프 연결성만 독립 검증 가능
- 부분 상태 딕셔너리 반환과 단방향 엣지 구성으로 LangGraph 기본 동작 원리를 명확히 분리
"""
