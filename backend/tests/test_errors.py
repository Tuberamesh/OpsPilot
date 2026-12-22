from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.errors import register_exception_handlers


def test_unexpected_error_is_returned_as_structured_response() -> None:
    application = FastAPI()

    @application.get("/failure")
    def fail() -> None:
        raise RuntimeError("internal detail")

    register_exception_handlers(application)
    client = TestClient(application, raise_server_exceptions=False)

    response = client.get("/failure")

    assert response.status_code == 500
    assert response.json() == {
        "error": {
            "code": "internal_server_error",
            "message": "An unexpected error occurred",
        }
    }


def test_validation_error_does_not_echo_invalid_input() -> None:
    application = FastAPI()

    @application.get("/validation")
    def validate(count: int) -> int:
        return count

    register_exception_handlers(application)
    client = TestClient(application, raise_server_exceptions=False)

    response = client.get("/validation?count=do-not-echo-this")

    assert response.status_code == 422
    assert "do-not-echo-this" not in response.text
    assert response.json()["error"]["code"] == "validation_error"
    assert response.json()["error"]["details"][0]["loc"] == ["query", "count"]
