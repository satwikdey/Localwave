from fastapi.testclient import TestClient
from main import app
import unittest.mock as mock

client = TestClient(app)


def test_read_main():
    print("Testing GET / ...")
    response = client.get("/")
    assert response.status_code == 200
    assert "Offline Music Studio" in response.text
    assert "Your music library" in response.text
    print("  Success!")


def test_tracks_api():
    print("Testing GET /api/tracks ...")
    response = client.get("/api/tracks")
    payload = response.json()
    assert response.status_code == 200
    assert "tracks" in payload
    assert "sources" in payload
    assert "catalogEntries" in payload
    assert isinstance(payload["tracks"], list)
    print(f"  Success! Found {len(payload['tracks'])} tracks.")


def test_organize_dry_run():
    print("Testing POST /api/library/organize dry run ...")
    response = client.post("/api/library/organize", json={"dry_run": True})
    payload = response.json()
    assert response.status_code == 200
    assert payload["dryRun"] is True
    assert "planned" in payload
    print(f"  Success! Planned {payload['planned']} moves.")


def test_analyze_dummy():
    print("Testing POST /analyze (mocked) ...")

    with mock.patch("yt_dlp.YoutubeDL") as mock_ydl:
        instance = mock_ydl.return_value.__enter__.return_value
        instance.extract_info.return_value = {
            "title": "Test Video Title",
            "uploader": "Test Uploader",
            "duration": 120,
            "view_count": 999,
            "thumbnail": "http://example.com/thumb.jpg",
            "webpage_url": "http://youtube.com/watch?v=test",
            "description": "This is a test description.",
        }

        response = client.post("/analyze", data={"url": "https://www.youtube.com/watch?v=test"})

        assert response.status_code == 200
        assert "Test Video Title" in response.text
        assert "Test Uploader" in response.text
        print("  Success!")


def test_download_dummy_html():
    print("Testing POST /download (mocked HTML form) ...")

    with mock.patch("yt_dlp.YoutubeDL") as mock_ydl:
        instance = mock_ydl.return_value.__enter__.return_value
        instance.extract_info.return_value = {
            "title": "Downloaded Song",
            "ext": "mp3",
        }

        response = client.post("/download", data={"url": "https://www.youtube.com/watch?v=test_dl"})

        assert response.status_code == 200
        assert "Successfully downloaded: Downloaded Song" in response.text
        print("  Success!")


def test_download_dummy_json():
    print("Testing POST /api/youtube/download (mocked JSON) ...")

    with mock.patch("yt_dlp.YoutubeDL") as mock_ydl:
        instance = mock_ydl.return_value.__enter__.return_value
        instance.extract_info.return_value = {
            "title": "Downloaded Song",
            "ext": "mp3",
        }

        response = client.post(
            "/api/youtube/download",
            json={"url": "https://www.youtube.com/watch?v=test_dl"},
        )

        assert response.status_code == 200
        assert response.json()["message"] == "Successfully downloaded: Downloaded Song"
        print("  Success!")


if __name__ == "__main__":
    try:
        test_read_main()
        test_tracks_api()
        test_organize_dry_run()
        test_analyze_dummy()
        test_download_dummy_html()
        test_download_dummy_json()
        print("\nAll tests passed successfully!")
    except AssertionError as exc:
        print(f"\nTest failed: {exc}")
        raise SystemExit(1)
    except Exception as exc:
        print(f"\nAn error occurred: {exc}")
        raise SystemExit(1)
