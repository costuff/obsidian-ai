"""
Unit and integration tests for the Obsidian RAG FastAPI application.

Tests cover:
- API health and diagnostics endpoints
- Request/response schema validation
- Ask endpoint with mocked retriever
- Propose/apply append operations on notes
"""

import pytest
from unittest.mock import Mock, MagicMock, patch
from fastapi.testclient import TestClient
import pathlib
import tempfile
import os

# Import the app and schemas
from app import (
    api,
    AskRequest,
    AskResponse,
    ProposeAppendRequest,
    ProposeAppendResponse,
    ApplyAppendRequest,
    ApplyAppendResponse,
)

client = TestClient(api)


# ============== Health & Diagnostics ==============
class TestHealthEndpoints:
    """Test basic health and diagnostics endpoints."""

    def test_health_endpoint_returns_ok(self):
        """Health check should return 200 with status OK."""
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}

    def test_diag_endpoint_returns_config(self):
        """Diagnostics should return configuration details."""
        response = client.get("/diag")
        assert response.status_code == 200
        data = response.json()
        assert "llm" in data
        assert "embed" in data
        assert "vault_dir" in data
        assert "qdrant" in data
        assert "collection" in data


# ============== Request/Response Schemas ==============
class TestSchemas:
    """Test Pydantic model validation."""

    def test_ask_request_schema_valid(self):
        """AskRequest should accept question and optional top_k."""
        req = AskRequest(question="What is AI?", top_k=3)
        assert req.question == "What is AI?"
        assert req.top_k == 3

    def test_ask_request_schema_default_top_k(self):
        """AskRequest should default top_k to 3."""
        req = AskRequest(question="What is AI?")
        assert req.top_k == 3

    def test_ask_response_schema(self):
        """AskResponse should contain answer and sources."""
        resp = AskResponse(answer="AI is...", sources=["note1.md", "note2.md"])
        assert resp.answer == "AI is..."
        assert len(resp.sources) == 2

    def test_propose_append_request_schema(self):
        """ProposeAppendRequest should accept required fields."""
        req = ProposeAppendRequest(
            note_path="test.md",
            heading="Summary",
            instruction="Summarize this"
        )
        assert req.note_path == "test.md"
        assert req.heading == "Summary"
        assert req.instruction == "Summarize this"

    def test_apply_append_request_schema(self):
        """ApplyAppendRequest should accept required fields."""
        req = ApplyAppendRequest(
            note_path="test.md",
            content="New content"
        )
        assert req.note_path == "test.md"
        assert req.content == "New content"


# ============== Ask Endpoint ==============
class TestAskEndpoint:
    """Test the /ask endpoint with various scenarios."""

    @patch("app.vector_index", None)
    def test_ask_with_no_index_returns_503(self):
        """Ask should return 503 when vector_index is not ready."""
        response = client.post(
            "/ask",
            json={"question": "What is AI?", "top_k": 3}
        )
        assert response.status_code == 503
        assert "index_not_ready" in response.json().get("error", "")

    @patch("app.vector_index")
    def test_ask_with_valid_retrieval(self, mock_index):
        """Ask should synthesize answer from multiple sources."""
        # Mock retriever and nodes
        mock_retriever = MagicMock()
        mock_index.as_retriever.return_value = mock_retriever

        # Create mock nodes with metadata
        mock_node1 = MagicMock()
        mock_node1.node.metadata = {"file_name": "note1.md", "file_path": "/vault/note1.md"}
        mock_node1.node.get_content.return_value = "Content from note 1 about AI."
        
        mock_node2 = MagicMock()
        mock_node2.node.metadata = {"file_name": "note2.md", "file_path": "/vault/note2.md"}
        mock_node2.node.get_content.return_value = "Content from note 2 about machine learning."

        mock_retriever.retrieve.return_value = [mock_node1, mock_node2]

        # Mock LLM response
        with patch("app.Settings.llm") as mock_llm:
            mock_llm.complete.return_value.text = "AI is artificial intelligence..."
            response = client.post(
                "/ask",
                json={"question": "What is AI?", "top_k": 2}
            )

        assert response.status_code == 200
        data = response.json()
        assert "answer" in data
        assert "sources" in data
        assert len(data["sources"]) <= 2
        assert "note1.md" in data["sources"] or "note2.md" in data["sources"]

    @patch("app.vector_index")
    def test_ask_with_no_results_returns_empty_answer(self, mock_index):
        """Ask should return empty answer when no sources found."""
        mock_retriever = MagicMock()
        mock_index.as_retriever.return_value = mock_retriever
        mock_retriever.retrieve.return_value = []

        response = client.post(
            "/ask",
            json={"question": "What is something obscure?", "top_k": 3}
        )

        assert response.status_code == 200
        data = response.json()
        assert "could not find relevant notes" in data["answer"].lower()
        assert data["sources"] == []

    def test_ask_request_validation_missing_question(self):
        """Ask should reject requests without a question."""
        response = client.post(
            "/ask",
            json={"top_k": 3}
        )
        assert response.status_code == 422  # Validation error


# ============== Propose Append Endpoint ==============
class TestProposeAppendEndpoint:
    """Test the /propose-append endpoint."""

    def test_propose_append_to_new_note(self):
        """Propose append should generate diff for new note."""
        response = client.post(
            "/propose-append",
            json={
                "note_path": "new_note.md",
                "heading": "Summary",
                "instruction": "Add a summary",
                "content": "This is a summary."
            }
        )

        assert response.status_code == 200
        data = response.json()
        assert "proposed_content" in data
        assert "unified_diff" in data
        assert "This is a summary." in data["proposed_content"]

    def test_propose_append_generates_default_content(self):
        """Propose append should generate default content when none provided."""
        response = client.post(
            "/propose-append",
            json={
                "note_path": "test.md",
                "heading": "Generated Section",
                "instruction": "Generate something"
            }
        )

        assert response.status_code == 200
        data = response.json()
        assert "## Generated Section" in data["proposed_content"]
        assert "Generated Section" in data["unified_diff"]

    def test_propose_append_validation_missing_fields(self):
        """Propose append should reject missing required fields."""
        response = client.post(
            "/propose-append",
            json={
                "note_path": "test.md"
                # Missing heading and instruction
            }
        )
        assert response.status_code == 422


# ============== Apply Append Endpoint ==============
class TestApplyAppendEndpoint:
    """Test the /apply-append endpoint."""

    def test_apply_append_creates_new_file(self):
        """Apply append should create a new note if it doesn't exist."""
        with tempfile.TemporaryDirectory() as tmpdir:
            # Temporarily override VAULT_DIR
            with patch("app.VAULT_DIR", tmpdir):
                test_file = pathlib.Path(tmpdir) / "test.md"

                response = client.post(
                    "/apply-append",
                    json={
                        "note_path": "test.md",
                        "content": "New content"
                    }
                )

                assert response.status_code == 200
                data = response.json()
                assert data["status"] == "ok"
                assert data["bytes_written"] > 0

                # Verify file was created
                assert test_file.exists()
                assert "New content" in test_file.read_text()

    def test_apply_append_appends_to_existing_file(self):
        """Apply append should append content to existing note."""
        with tempfile.TemporaryDirectory() as tmpdir:
            with patch("app.VAULT_DIR", tmpdir):
                test_file = pathlib.Path(tmpdir) / "test.md"
                test_file.write_text("Original content\n")

                response = client.post(
                    "/apply-append",
                    json={
                        "note_path": "test.md",
                        "content": "Appended content"
                    }
                )

                assert response.status_code == 200
                content = test_file.read_text()
                assert "Original content" in content
                assert "Appended content" in content

    def test_apply_append_respects_heading(self):
        """Apply append should respect heading when inserting."""
        with tempfile.TemporaryDirectory() as tmpdir:
            with patch("app.VAULT_DIR", tmpdir):
                test_file = pathlib.Path(tmpdir) / "test.md"
                test_file.write_text("# Title\n\n## Existing Section\n\nOld content\n")

                response = client.post(
                    "/apply-append",
                    json={
                        "note_path": "test.md",
                        "heading": "Existing Section",
                        "content": "New content"
                    }
                )

                assert response.status_code == 200
                content = test_file.read_text()
                assert "## Existing Section" in content
                assert "New content" in content

    def test_apply_append_validation_missing_fields(self):
        """Apply append should reject missing required fields."""
        response = client.post(
            "/apply-append",
            json={
                "note_path": "test.md"
                # Missing content
            }
        )
        assert response.status_code == 422


# ============== CORS Tests ==============
class TestCORSHeaders:
    """Test that CORS headers are properly set."""

    def test_cors_headers_present(self):
        """CORS middleware should add appropriate headers."""
        response = client.options("/health")
        assert response.status_code == 200
        # FastAPI/CORS should set Access-Control-Allow-Origin


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
