"""Cloud storage signing: checked against the worked examples in Amazon's S3 Signature Version 4 documentation
("Examples: Signature Calculations" — GET Object with a Range header, and the presigned URL example)."""

from datetime import datetime, timezone

from app import cloud

KEY_ID = "AKIAIOSFODNN7EXAMPLE"
SECRET = "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"
WHEN = datetime(2013, 5, 24, tzinfo=timezone.utc)


def test_a_request_is_signed_like_amazons_example():
    headers = cloud.sign_headers("GET", "examplebucket.s3.amazonaws.com", "/test.txt", "us-east-1", KEY_ID, SECRET,
                                 cloud.EMPTY_HASH, WHEN, {"Range": "bytes=0-9"})
    assert headers["authorization"] == (
        "AWS4-HMAC-SHA256 Credential=AKIAIOSFODNN7EXAMPLE/20130524/us-east-1/s3/aws4_request, "
        "SignedHeaders=host;range;x-amz-content-sha256;x-amz-date, "
        "Signature=f0e8bdb87c964420e857bd35b5d6ed310bd44f0170aba48dd91039c6036bdb41"
    )


def test_a_link_is_signed_like_amazons_example():
    url = cloud.presign("examplebucket.s3.amazonaws.com", "/test.txt", "us-east-1", KEY_ID, SECRET, WHEN, 86400)
    assert url.startswith("https://examplebucket.s3.amazonaws.com/test.txt?X-Amz-Algorithm=AWS4-HMAC-SHA256")
    assert url.endswith("&X-Amz-Signature=aeeed9bbccd4d02ee5c0109b86d86835f995330da4c265957d157751f604d404")


def test_the_region_comes_from_the_address():
    assert cloud.region_for("https://s3.us-west-004.backblazeb2.com") == "us-west-004"
    assert cloud.region_for("https://s3.eu-central-003.backblazeb2.com") == "eu-central-003"
    assert cloud.region_for("https://0123abcd.r2.cloudflarestorage.com") == "auto"
    assert cloud.region_for("https://s3.wasabisys.com", "us-east-1") == "us-east-1"
    assert cloud.clean_endpoint(" s3.us-west-004.backblazeb2.com/ ") == "https://s3.us-west-004.backblazeb2.com"
