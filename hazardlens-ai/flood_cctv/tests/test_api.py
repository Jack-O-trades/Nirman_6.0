"""FastAPI endpoint contract and input-validation tests."""

import sys
from pathlib import Path
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import app

client = TestClient(app)


def test_health_endpoint():
    res = client.get("/flood-cctv/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["service"] == "flood_cctv"
    assert "gpu" in body


def test_models_and_camera_config_endpoints():
    m_res = client.get("/flood-cctv/models")
    assert m_res.status_code == 200
    assert "dinov2_backbone" in m_res.json()

    c_res = client.get("/flood-cctv/cameras/camera_001/configuration")
    assert c_res.status_code == 200
    assert c_res.json()["camera_id"] == "camera_001"


def test_rejects_standalone_image_upload():
    res = client.post(
        "/flood-cctv/analyze/video",
        files={"video": ("flood.jpg", b"fake-jpeg-bytes", "image/jpeg")},
        data={"camera_id": "camera_001"},
    )
    assert res.status_code == 400
    assert "Only CCTV video uploads are accepted" in res.json()["detail"]


def test_results_path_traversal_blocked():
    res = client.get("/flood-cctv/results/..%2F..%2Fsecret")
    assert res.status_code in (400, 404)
